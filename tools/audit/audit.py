#!/usr/bin/env python3
"""Reproducible, read-only Phase 0 audit of a macOS RimWorld install.

Reads ONLY from the given .app bundle (never writes inside it) and writes
five JSON inventories to an output directory:

  native-inventory.json    every Mach-O: archs, platform/minos/sdk, linked libs, sha256
  managed-inventory.json   each .dll under Data/Managed: sha256, CLR check, name/version
  content-inventory.json   per content root: counts/bytes by type, bundles, serialized files
  mac-baseline.json        Version.txt, Info.plist, Unity version, boot.config, signature
  hashes.json              sha256 of every file (drift-detection baseline)

Every reported fact carries "label": "measured".

Stdlib only. macOS helpers used via subprocess: lipo, otool, codesign, file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import re
import struct
import subprocess
import sys

LABEL = "measured"
DEFAULT_OUT = (
    "$RW_WORK/rw-audit"
)

MACHO_MAGICS = {
    b"\xca\xfe\xba\xbe",  # FAT_MAGIC
    b"\xca\xfe\xbb\xbf",  # FAT_MAGIC_64
    b"\xfe\xed\xfa\xce",  # MH_MAGIC
    b"\xfe\xed\xfa\xcf",  # MH_MAGIC_64
    b"\xce\xfa\xed\xfe",  # MH_CIGAM
    b"\xcf\xfa\xed\xfe",  # MH_CIGAM_64
    b"\xbe\xba\xfe\xca",  # FAT_CIGAM
}

UNITY_VERSION_RE = re.compile(rb"\d{4}\.\d+\.\d+[a-z]\d+")
BUNDLE_MAGICS = (b"UnityFS", b"UnityWeb", b"UnityRaw")

PLATFORM_NAMES = {
    1: "macOS",
    2: "iOS",
    3: "tvOS",
    4: "watchOS",
    5: "bridgeOS",
    6: "macCatalyst",
    7: "iOS-simulator",
    8: "tvOS-simulator",
    9: "watchOS-simulator",
    10: "DriverKit",
    11: "visionOS",
    12: "visionOS-simulator",
}

SERIALIZED_SUFFIXES = (".assets", ".ress", ".resource")


class AuditError(Exception):
    """Fatal audit failure: message goes to stderr, non-zero exit."""


# ---------------------------------------------------------------- helpers
def run_tool(cmd: list[str], timeout: int = 180) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise AuditError(f"required macOS tool missing: {cmd[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise AuditError(f"tool timed out: {' '.join(cmd)}") from exc


def sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_macho(path: str) -> bool:
    try:
        with open(path, "rb") as fh:
            return fh.read(4) in MACHO_MAGICS
    except OSError:
        return False


def safe_walk(top: str, app_real: str, skipped: list):
    """Yield (relpath, realpath) for regular files under top.

    Never escapes the bundle: symlinks resolving outside app_real are
    recorded in `skipped` and not followed. Directory symlinks are never
    descended into (they are recorded if they point outside).
    """
    top_real = os.path.realpath(top)
    for dirpath, dirnames, filenames in os.walk(top_real, followlinks=False):
        # Prune dir symlinks that escape the bundle.
        for d in list(dirnames):
            full = os.path.join(dirpath, d)
            real = os.path.realpath(full)
            if os.path.islink(full) and os.path.commonpath(
                [app_real, real]
            ) != app_real:
                skipped.append(os.path.relpath(full, app_real) + " -> " + real)
                dirnames.remove(d)
        for name in filenames:
            full = os.path.join(dirpath, name)
            real = os.path.realpath(full)
            if os.path.commonpath([app_real, real]) != app_real:
                skipped.append(
                    os.path.relpath(full, app_real) + " -> " + real
                )
                continue
            if not os.path.isfile(real):
                skipped.append(os.path.relpath(full, app_real) + " (not a file)")
                continue
            yield os.path.relpath(real, app_real), real


# ------------------------------------------------------- Mach-O parsing
def lipo_archs(path: str) -> list[str]:
    p = run_tool(["lipo", "-info", path])
    if p.returncode != 0:
        # Thin object file: `lipo -info` fails; fall back to `file`.
        q = run_tool(["file", "-b", path])
        m = re.search(r"Mach-O 64-bit.*? (x86_64|arm64)", q.stdout.decode())
        if m:
            return [m.group(1)]
        raise AuditError(f"lipo failed on {path}: {p.stderr.decode().strip()}")
    out = p.stdout.decode().strip()
    m = re.search(r"are: (.+)$", out)
    if m:
        return sorted(m.group(1).split())
    m = re.search(r"is architecture: (\S+)", out)
    if m:
        return [m.group(1)]
    raise AuditError(f"could not parse lipo output for {path}: {out!r}")


def otool_build_info(path: str) -> dict:
    """Per-arch {platform, platform_name, minos, sdk} from load commands."""
    p = run_tool(["otool", "-l", path])
    if p.returncode != 0:
        raise AuditError(f"otool -l failed on {path}: {p.stderr.decode().strip()}")
    info: dict[str, dict] = {}
    arch = "single"
    cmd: str | None = None
    cur: dict = {}
    plat: int | None = None

    def flush():
        if cmd and cur:
            info.setdefault(arch, {}).update(cur)

    for raw in p.stdout.decode(errors="replace").splitlines():
        line = raw.strip()
        m = re.match(r"^(?:\S+ )?\(architecture (\S+)\):$", line)
        if m:
            flush()
            arch, cmd, cur, plat = m.group(1), None, {}, None
            continue
        if line.startswith("cmd "):
            flush()
            cmd, cur, plat = line.split(None, 1)[1], {}, None
            continue
        if cmd == "LC_BUILD_VERSION":
            if line.startswith("platform "):
                plat = int(line.split()[1])
                cur["platform"] = plat
                cur["platform_name"] = PLATFORM_NAMES.get(plat, f"unknown({plat})")
            elif line.startswith("minos "):
                cur["minos"] = line.split()[1]
            elif line.startswith("sdk "):
                cur["sdk"] = line.split()[1]
        elif cmd in ("LC_VERSION_MIN_MACOSX", "LC_VERSION_MIN_IPHONEOS",
                     "LC_VERSION_MIN_TVOS", "LC_VERSION_MIN_WATCHOS"):
            names = {"LC_VERSION_MIN_MACOSX": ("macOS", 1),
                     "LC_VERSION_MIN_IPHONEOS": ("iOS", 2),
                     "LC_VERSION_MIN_TVOS": ("tvOS", 3),
                     "LC_VERSION_MIN_WATCHOS": ("watchOS", 4)}
            if line.startswith("version "):
                cur["minos"] = line.split()[1]
                cur["platform_name"], cur["platform"] = names[cmd]
            elif line.startswith("sdk "):
                cur["sdk"] = line.split()[1]
    flush()
    return info


def otool_libs(path: str) -> list[str]:
    p = run_tool(["otool", "-L", path])
    if p.returncode != 0:
        raise AuditError(f"otool -L failed on {path}: {p.stderr.decode().strip()}")
    libs: set[str] = set()
    for raw in p.stdout.decode(errors="replace").splitlines():
        s = raw.strip()
        if not s or s.endswith("):") or ":" in s.split(" (")[0][-60:]:
            # header lines like "<path>:" or "<path> (architecture x):"
            if s.startswith("/") or s.startswith("@"):
                pass
            else:
                continue
        m = re.match(r"^(\S+)\s+\(compatibility version", s)
        if m:
            libs.add(m.group(1))
    return sorted(libs)


def file_desc(path: str) -> str:
    p = run_tool(["file", "-b", path])
    return p.stdout.decode().strip() if p.returncode == 0 else ""


# ------------------------------------------------- .NET metadata reader
# ECMA-335 tables in id order with column specs.
# u16/u32: fixed ints; str/guid/blob: heap indices; rid: table row index;
# coded: coded index into one of several tables.
TABLES: list[tuple[str, tuple]] = [
    ("Module", ("u16", "str", "guid", "guid", "guid")),
    ("TypeRef", (("coded", "ResolutionScope"), "str", "str")),
    ("TypeDef", ("u32", "str", "str", ("coded", "TypeDefOrRef"),
                 ("rid", "Field"), ("rid", "MethodDef"))),
    ("FieldPtr", (("rid", "Field"),)),
    ("Field", ("u16", "str", "blob")),
    ("MethodPtr", (("rid", "MethodDef"),)),
    ("MethodDef", ("u32", "u16", "u16", "str", "blob", ("rid", "Param"))),
    ("ParamPtr", (("rid", "Param"),)),
    ("Param", ("u16", "u16", "str")),
    ("InterfaceImpl", ((("rid", "TypeDef")), ("coded", "TypeDefOrRef"))),
    ("MemberRef", (("coded", "MemberRefParent"), "str", "blob")),
    ("Constant", ("u16", ("coded", "HasConstant"), "blob")),
    ("CustomAttribute", (("coded", "HasCustomAttribute"),
                         ("coded", "CustomAttributeType"), "blob")),
    ("FieldMarshal", (("coded", "HasFieldMarshal"), "blob")),
    ("DeclSecurity", ("u16", ("coded", "HasDeclSecurity"), "blob")),
    ("ClassLayout", ("u16", "u32", ("rid", "TypeDef"))),
    ("FieldLayout", ("u32", ("rid", "Field"))),
    ("StandAloneSig", ("blob",)),
    ("EventMap", ((("rid", "TypeDef")), (("rid", "Event")))),
    ("EventPtr", (("rid", "Event"),)),
    ("Event", ("u16", "str", ("coded", "TypeDefOrRef"))),
    ("PropertyMap", ((("rid", "TypeDef")), (("rid", "Property")))),
    ("PropertyPtr", (("rid", "Property"),)),
    ("Property", ("u16", "str", "blob")),
    ("MethodSemantics", ("u16", ("rid", "MethodDef"), ("coded", "HasSemantics"))),
    ("MethodImpl", ((("rid", "TypeDef")), ("coded", "MethodDefOrRef"),
                     ("coded", "MethodDefOrRef"))),
    ("ModuleRef", ("str",)),
    ("TypeSpec", ("blob",)),
    ("ImplMap", ("u16", ("coded", "MemberForwarded"), "str",
                 ("rid", "ModuleRef"))),
    ("FieldRVA", ("u32", ("rid", "Field"))),
    ("ENCLog", ("u32", "u32")),
    ("ENCMap", ("u32",)),
    ("Assembly", ("u32", "u16", "u16", "u16", "u16", "u32",
                   "blob", "str", "str")),
    ("AssemblyProcessor", ("u32",)),
    ("AssemblyOS", ("u32", "u32", "u32")),
    ("AssemblyRef", ("u16", "u16", "u16", "u16", "u32",
                      "blob", "str", "str", "blob")),
    ("AssemblyRefProcessor", ("u32", ("rid", "AssemblyRef"))),
    ("AssemblyRefOS", ("u32", "u32", "u32", ("rid", "AssemblyRef"))),
    ("File", ("u32", "str", "blob")),
    ("ExportedType", ("u32", "u32", "str", "str",
                       ("coded", "Implementation"))),
    ("ManifestResource", ("u32", "u32", "str", ("coded", "Implementation"))),
    ("NestedClass", (("rid", "TypeDef"), ("rid", "TypeDef"))),
    ("GenericParam", ("u16", "u16", ("coded", "TypeOrMethodDef"), "str")),
    ("MethodSpec", (("coded", "MethodDefOrRef"), "blob")),
    ("GenericParamConstraint", ((("rid", "GenericParam"),
                                 ("coded", "TypeDefOrRef")))),
]

CODED = {
    "TypeDefOrRef": (2, ("TypeDef", "TypeRef", "TypeSpec")),
    "HasConstant": (2, ("Field", "Param", "Property")),
    "HasCustomAttribute": (5, ("MethodDef", "Field", "TypeRef", "TypeDef",
        "Param", "InterfaceImpl", "MemberRef", "Module", "DeclSecurity",
        "Property", "Event", "StandAloneSig", "ModuleRef", "TypeSpec",
        "Assembly", "AssemblyRef", "File", "ExportedType", "ManifestResource",
        "GenericParam", "GenericParamConstraint", "MethodSpec")),
    "HasFieldMarshal": (1, ("Field", "Param")),
    "HasDeclSecurity": (2, ("TypeDef", "MethodDef", "Assembly")),
    "MemberRefParent": (3, ("TypeDef", "TypeRef", "ModuleRef",
                            "MethodDef", "TypeSpec")),
    "HasSemantics": (1, ("Event", "Property")),
    "MethodDefOrRef": (1, ("MethodDef", "MemberRef")),
    "MemberForwarded": (1, ("Field", "MethodDef")),
    "Implementation": (2, ("File", "AssemblyRef", "ExportedType")),
    "CustomAttributeType": (3, ("MethodDef", "MemberRef")),
    "ResolutionScope": (2, ("Module", "ModuleRef", "AssemblyRef", "TypeRef")),
    "TypeOrMethodDef": (1, ("TypeDef", "MethodDef")),
}


def dotnet_identity(data: bytes):
    """Return (is_clr, name, version). Pure-python PE + metadata reader."""
    try:
        if len(data) < 64 or data[:2] != b"MZ":
            return False, None, None
        (e_lfanew,) = struct.unpack_from("<I", data, 0x3C)
        if data[e_lfanew:e_lfanew + 4] != b"PE\x00\x00":
            return False, None, None
        n_sec = struct.unpack_from("<H", data, e_lfanew + 6)[0]
        opt_size = struct.unpack_from("<H", data, e_lfanew + 20)[0]
        opt = e_lfanew + 24
        magic = struct.unpack_from("<H", data, opt)[0]
        if magic == 0x10B:
            dd, n_dd_off = opt + 96, opt + 92
        elif magic == 0x20B:
            dd, n_dd_off = opt + 112, opt + 108
        else:
            return False, None, None
        if struct.unpack_from("<I", data, n_dd_off)[0] <= 14:
            return False, None, None
        cli_rva, _cli_size = struct.unpack_from("<II", data, dd + 14 * 8)
        if cli_rva == 0:
            return False, None, None
        secs = []
        soff = e_lfanew + 24 + opt_size
        for i in range(n_sec):
            # IMAGE_SECTION_HEADER: Name(8), VirtualSize, VirtualAddress,
            # SizeOfRawData, PointerToRawData, ... — address fields start
            # at +12, not +8 (which is VirtualSize).
            vaddr, rawsz, rawptr = struct.unpack_from(
                "<III", data, soff + i * 40 + 12)
            secs.append((vaddr, rawptr, rawsz))

        def rva_to_off(rva: int):
            for vaddr, rawptr, rawsz in secs:
                if vaddr <= rva < vaddr + rawsz:
                    return rawptr + (rva - vaddr)
            return None

        cli_off = rva_to_off(cli_rva)
        if cli_off is None:
            return True, None, None
        md_rva, _md_size = struct.unpack_from("<II", data, cli_off + 8)
        md = rva_to_off(md_rva)
        if md is None or data[md:md + 4] != b"BSJB":
            return True, None, None
        vlen = struct.unpack_from("<I", data, md + 12)[0]
        pos = md + 16 + ((vlen + 3) & ~3) + 2
        n_streams = struct.unpack_from("<H", data, pos)[0]
        pos += 2
        streams = {}
        for _ in range(n_streams):
            off, size = struct.unpack_from("<II", data, pos)
            pos += 8
            end = data.index(b"\x00", pos)
            name = data[pos:end].decode("ascii")
            streams[name] = (md + off, size)
            pos += ((end - pos + 1 + 3) & ~3)
        tilde = streams.get("#~")
        strings = streams.get("#Strings")
        if tilde is None or strings is None:
            return True, None, None
        toff = tilde[0]
        heap_bits = data[toff + 6]  # HeapSizes: bit0=#Strings u32, bit2=#Blob u32
        str_wide = bool(heap_bits & 0x01)
        blob_wide = bool(heap_bits & 0x04)
        mask = struct.unpack_from("<Q", data, toff + 8)[0]
        rows: dict[str, int] = {}
        rpos = toff + 24
        present = [i for i in range(len(TABLES)) if mask & (1 << i)]
        for i in present:
            rows[TABLES[i][0]] = struct.unpack_from("<I", data, rpos)[0]
            rpos += 4

        def idx_w(n: int) -> int:
            return 4 if n >= 65536 else 2

        def coded_w(which: str) -> int:
            bits, tables = CODED[which]
            top = max([rows.get(t, 0) for t in tables] + [0])
            return 4 if top >= (1 << (16 - bits)) else 2

        def col_w(col) -> int:
            if col == "u16":
                return 2
            if col == "u32":
                return 4
            if col == "str":
                return 4 if str_wide else 2
            if col == "guid":
                return 2  # guid heap index is always 2 bytes here
            if col == "blob":
                return 4 if blob_wide else 2
            kind, arg = col
            if kind == "rid":
                return idx_w(rows.get(arg, 0))
            return coded_w(arg)

        tpos = rpos
        asm_off = None
        for i in range(len(TABLES)):  # Assembly is id 32; scan all
            name = TABLES[i][0]
            w = sum(col_w(c) for c in TABLES[i][1])
            if name == "Assembly":
                asm_off = tpos
                break  # nothing after Assembly is needed
            tpos += rows.get(name, 0) * w
        if asm_off is None or rows.get("Assembly", 0) < 1:
            return True, None, None
        sw = 4 if str_wide else 2
        major, minor, build, rev = struct.unpack_from(
            "<HHHH", data, asm_off + 4)
        name_idx = struct.unpack_from(
            "<H" if sw == 2 else "<I", data,
            asm_off + 4 + 8 + 4 + (4 if blob_wide else 2))[0]
        send = data.index(b"\x00", strings[0] + name_idx)
        name = data[strings[0] + name_idx:send].decode("utf-8", "replace")
        return True, name, f"{major}.{minor}.{build}.{rev}"
    except Exception:
        return True, None, None  # CLI header present but metadata unreadable


# ------------------------------------------------------------- inventory
def build_native(app_real: str, skipped: list) -> list[dict]:
    out = []
    jobs = []
    for rel, real in safe_walk(app_real, app_real, skipped):
        if is_macho(real):
            jobs.append((rel, real))
    for rel, real in sorted(jobs):
        st = os.stat(real)
        try:
            archs = lipo_archs(real)
            build = otool_build_info(real)
            libs = otool_libs(real)
            desc = file_desc(real)
        except AuditError as exc:
            out.append({"path": rel, "label": LABEL,
                        "error": str(exc),
                        "sha256": sha256_of(real), "size": st.st_size})
            continue
        out.append({
            "path": rel,
            "label": LABEL,
            "size": st.st_size,
            "sha256": sha256_of(real),
            "architectures": archs,
            "fat": len(archs) > 1,
            "build": build,
            "linked_libraries": libs,
            "file_description": desc,
        })
    return out


def find_managed_dir(app_real: str) -> str:
    cand = os.path.join(app_real, "Contents", "Resources", "Data", "Managed")
    if os.path.isdir(cand):
        return cand
    # Fallback: any Managed dir inside the bundle.
    for dirpath, dirnames, _fn in os.walk(app_real, followlinks=False):
        if "Managed" in dirnames:
            return os.path.join(dirpath, "Managed")
    raise AuditError("Managed directory not found in bundle (expected "
                     "Contents/Resources/Data/Managed)")


def build_managed(app_real: str, skipped: list) -> list[dict]:
    mdir = find_managed_dir(app_real)
    out = []
    for rel, real in sorted(safe_walk(mdir, app_real, skipped)):
        if not real.lower().endswith(".dll"):
            continue
        with open(real, "rb") as fh:
            data = fh.read()
        is_clr, name, version = dotnet_identity(data)
        out.append({
            "path": rel,
            "label": LABEL,
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "is_clr": is_clr,
            "assembly_name": name,
            "assembly_version": version,
        })
    if not out:
        raise AuditError(f"no .dll files found under {mdir}")
    return out


def unity_version_of(data: bytes):
    m = UNITY_VERSION_RE.search(data[:1024])
    return m.group(0).decode("ascii") if m else None


def is_serialized_name(base: str) -> bool:
    low = base.lower()
    return (base == "globalgamemanagers"
            or low.endswith(SERIALIZED_SUFFIXES)
            or low.startswith("level"))


def build_content(app_real: str, skipped: list) -> dict:
    data_top = os.path.join(app_real, "Data")
    if not os.path.isdir(data_top):
        raise AuditError("top-level Data/ directory not found in bundle")
    player_data = os.path.join(
        app_real, "Contents", "Resources", "Data")
    roots = {}
    for name in sorted(os.listdir(data_top)):
        full = os.path.join(data_top, name)
        if os.path.isdir(full) and not os.path.islink(full):
            roots[name] = full
    if os.path.isdir(player_data):
        roots["PlayerData"] = player_data  # Unity player data, not a DLC
    if not roots:
        raise AuditError("no content roots found under Data/")
    result = {}
    for name, root in roots.items():
        by_type: dict[str, dict] = {}
        bundles, serialized = [], []
        n_files, n_bytes = 0, 0
        for rel, real in safe_walk(root, app_real, skipped):
            st = os.stat(real)
            n_files += 1
            n_bytes += st.st_size
            ext = os.path.splitext(real)[1].lower() or "<noext>"
            slot = by_type.setdefault(ext, {"count": 0, "bytes": 0})
            slot["count"] += 1
            slot["bytes"] += st.st_size
            with open(real, "rb") as fh:
                head = fh.read(16)
            if head[:7] in BUNDLE_MAGICS or head[:8] in BUNDLE_MAGICS:
                bundles.append({"path": rel, "label": LABEL, "size": st.st_size})
                continue
            if is_serialized_name(os.path.basename(real)):
                with open(real, "rb") as fh:
                    ver = unity_version_of(fh.read(1024))
                serialized.append({"path": rel, "label": LABEL,
                                   "size": st.st_size,
                                   "unity_version": ver})
        result[name] = {
            "label": LABEL,
            "files": n_files,
            "bytes": n_bytes,
            "by_extension": dict(sorted(by_type.items())),
            "asset_bundles": sorted(bundles, key=lambda d: d["path"]),
            "serialized_files": sorted(serialized, key=lambda d: d["path"]),
        }
    return result


def build_baseline(app_real: str) -> dict:
    info_path = os.path.join(app_real, "Contents", "Info.plist")
    if not os.path.isfile(info_path):
        raise AuditError("Contents/Info.plist not found")
    with open(info_path, "rb") as fh:
        plist = plistlib.load(fh)
    blob = json.dumps(plist, sort_keys=True, default=str)
    plist_json = json.loads(blob)  # sanitized copy (dates -> str)

    version_txt = None
    for cand in (os.path.join(app_real, "Version.txt"),
                 os.path.join(app_real, "Contents", "Resources",
                              "Data", "Version.txt")):
        if os.path.isfile(cand):
            with open(cand, "rb") as fh:
                version_txt = fh.read().decode("utf-8", "replace").strip()
            break

    boot = {}
    boot_path = os.path.join(
        app_real, "Contents", "Resources", "Data", "boot.config")
    if os.path.isfile(boot_path):
        with open(boot_path, "rb") as fh:
            for line in fh.read().decode("utf-8", "replace").splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    boot[k.strip()] = v.strip()

    p = run_tool(["codesign", "-dv", "--verbose=2", app_real])
    sig_text = (p.stdout + p.stderr).decode(errors="replace")
    sig = {"label": LABEL, "raw": sig_text.strip().splitlines()}
    for line in sig["raw"]:
        if "=" in line and not line.startswith(" "):
            k, v = line.split("=", 1)
            sig[k.strip()] = v.strip()

    info_str = str(plist.get("CFBundleGetInfoString", ""))
    m = UNITY_VERSION_RE.search(info_str.encode())
    unity = m.group(0).decode() if m else None
    return {
        "label": LABEL,
        "version_txt": version_txt,
        "unity_version": unity,
        "unity_build": plist.get("UnityBuildNumber"),
        "info_plist": plist_json,
        "boot_config": boot,
        "codesign": sig,
    }


def build_hashes(app_real: str, skipped: list) -> dict:
    out = {}
    for rel, real in safe_walk(app_real, app_real, skipped):
        st = os.stat(real)
        out[rel] = {"label": LABEL, "size": st.st_size,
                    "sha256": sha256_of(real)}
    if not out:
        raise AuditError("bundle contains no files; refusing empty hashes.json")
    return dict(sorted(out.items()))


def write_json(path: str, obj) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, sort_keys=True)
        fh.write("\n")


# ------------------------------------------------------------------ main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Read-only Phase 0 audit of a macOS RimWorld install.")
    ap.add_argument("app", help="path to RimWorldMac-nosteam.app")
    ap.add_argument("-o", "--output-dir", default=DEFAULT_OUT,
                    help="directory for JSON output (never inside the .app)")
    args = ap.parse_args(argv)

    app_real = os.path.realpath(args.app)
    if not os.path.isdir(app_real):
        print(f"error: .app not found: {args.app}", file=sys.stderr)
        return 2
    if not app_real.endswith(".app"):
        print(f"error: not a .app bundle: {app_real}", file=sys.stderr)
        return 2

    out_real = os.path.realpath(args.output_dir)
    try:
        common = os.path.commonpath([app_real, out_real])
    except ValueError:
        common = ""
    if common == app_real or out_real == app_real:
        print("error: refusing to write output inside the .app bundle",
              file=sys.stderr)
        return 2
    try:
        os.makedirs(out_real, exist_ok=True)
    except OSError as exc:
        print(f"error: cannot create output dir: {exc}", file=sys.stderr)
        return 2

    skipped: list[str] = []  # symlinks escaping bundle / non-files
    try:
        native = build_native(app_real, skipped)
        managed = build_managed(app_real, skipped)
        content = build_content(app_real, skipped)
        baseline = build_baseline(app_real)
        hashes = build_hashes(app_real, skipped)
    except AuditError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    write_json(os.path.join(out_real, "native-inventory.json"),
               {"label": LABEL, "app": app_real, "binaries": native})
    write_json(os.path.join(out_real, "managed-inventory.json"),
               {"label": LABEL, "assemblies": managed})
    write_json(os.path.join(out_real, "content-inventory.json"),
               {"label": LABEL, "roots": content})
    write_json(os.path.join(out_real, "mac-baseline.json"), baseline)
    write_json(os.path.join(out_real, "hashes.json"),
               {"label": LABEL, "files": hashes,
                "skipped": sorted(set(skipped))})
    print(f"audit complete: {len(native)} Mach-O, {len(managed)} dlls, "
          f"{len(content)} content roots, {len(hashes)} hashed files -> "
          f"{out_real}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
