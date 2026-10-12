#!/usr/bin/env python3
"""Smoke test: run the audit against the real bundle into a temp dir."""

import json
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
APP = os.path.join(REPO, "RimWorldMac-nosteam.app")
AUDIT = os.path.join(REPO, "tools", "audit", "audit.py")


def load(outdir, name):
    with open(os.path.join(outdir, name), encoding="utf-8") as fh:
        return json.load(fh)


def main() -> int:
    assert os.path.isdir(APP), f"bundle missing: {APP}"
    outdir = tempfile.mkdtemp(prefix="rw-audit-test-")
    for extra in ([sys.executable, AUDIT, APP, "-o", outdir],):
        p = subprocess.run(extra, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=1200)
        if p.returncode != 0:
            print(f"audit failed:\n{p.stderr.decode()}", file=sys.stderr)
            return 1
    # Idempotency: run twice, outputs must be identical.
    snap1 = {f: open(os.path.join(outdir, f), "rb").read()
             for f in os.listdir(outdir)}
    p = subprocess.run([sys.executable, AUDIT, APP, "-o", outdir],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=1200)
    assert p.returncode == 0, p.stderr.decode()
    for f, data in snap1.items():
        assert open(os.path.join(outdir, f), "rb").read() == data, \
            f"not idempotent: {f}"

    native = load(outdir, "native-inventory.json")
    by_path = {b["path"]: b for b in native["binaries"]}
    exe = [b for b in native["binaries"]
           if b["path"].endswith("MacOS/RimWorld by Ludeon Studios")]
    assert exe, "main executable missing from native inventory"
    assert exe[0]["architectures"] == ["arm64", "x86_64"], exe[0]
    assert exe[0]["label"] == "measured"

    up = [b for k, b in by_path.items() if k.endswith("UnityPlayer.dylib")]
    assert up, "UnityPlayer.dylib missing"
    plats = {d.get("platform_name") for d in up[0]["build"].values()}
    assert plats == {"macOS"}, up[0]["build"]

    managed = load(outdir, "managed-inventory.json")
    acs = [a for a in managed["assemblies"]
           if a["path"].endswith("Assembly-CSharp.dll")]
    assert acs and acs[0]["is_clr"], "Assembly-CSharp is not CLR?!"
    assert acs[0]["assembly_name"] == "Assembly-CSharp", acs[0]

    base = load(outdir, "mac-baseline.json")
    assert base["unity_version"] == "2022.3.35f1", base["unity_version"]
    assert base["label"] == "measured"

    content = load(outdir, "content-inventory.json")
    assert "PlayerData" in content["roots"]
    assert "Core" in content["roots"]

    hashes = load(outdir, "hashes.json")
    assert len(hashes["files"]) > 1000, len(hashes["files"])

    print(f"SMOKE OK: {len(native['binaries'])} Mach-O, "
          f"{len(managed['assemblies'])} dlls, "
          f"{len(content['roots'])} roots, "
          f"{len(hashes['files'])} hashed -> {outdir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
