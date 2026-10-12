#!/usr/bin/env python3
"""tools/shaders/transplant_probe.py — PATH 1 (transplant) experiment driver.

Rebuilds the two probe shaders (probe/Assets/Shaders/RWBlit.shader,
RWMote.shader) for StandaloneOSX + iOS with the 2022.3.35f1 editor and dumps
the serialized Shader objects for comparison against the retail Mac shaders.

NOT part of the game build: read-only analysis helper. The Unity project it
drives lives in the temp dir ($RW_WORK/rw-shaders/probe/), never in repo.

Usage (Unity Hub must be running so the editor license resolves):
  python3 tools/shaders/transplant_probe.py --build     # editor batch build
  python3 tools/shaders/transplant_probe.py --compare   # parse both bundles
  python3 tools/shaders/transplant_probe.py --msl-diff  # MSL text comparison

--compare/--msl-diff use the rw-assets venv (UnityPy) if present, else the
system python3 (compare needs UnityPy; msl-diff is stdlib-only).
"""
import argparse, os, re, struct, subprocess, sys

UNITY = "/Applications/Unity/Hub/Editor/2022.3.35f1/Unity.app/Contents/MacOS/Unity"
TMP = "$RW_WORK/rw-shaders"
PROBE = os.path.join(TMP, "probe")
VENV_PY = "$RW_WORK/rw-assets/venv/bin/python"

COMPARE_SRC = r"""
import UnityPy, sys
def show(path):
    env = UnityPy.load(path)
    for o in env.objects:
        if o.type.name != "Shader":
            continue
        s = o.read(); pf = s.m_ParsedForm; t = o.read_typetree()
        print("==", pf.m_Name or s.m_Name, "pid", o.path_id,
              "keywords=", t['m_ParsedForm'].get('m_KeywordNames'))
        for ss in t['m_ParsedForm']['m_SubShaders']:
            for pi, p in enumerate(ss['m_Passes']):
                print(f" pass[{pi}] platforms={p.get('m_Platforms')} mask={p.get('m_ProgramMask')} inst={p.get('m_HasInstancingVariant')}")
                for prog in ('progVertex', 'progFragment'):
                    for ti, tl in enumerate(p.get(prog, {}).get('m_PlayerSubPrograms', [])):
                        for sp in (tl or []):
                            print(f"  {prog} tier{ti}: blobIdx={sp.get('m_BlobIndex')} kwIdx={sp.get('m_KeywordIndices')} req={sp.get('m_ShaderRequirements')} gpuType={sp.get('m_GpuProgramType')}")
for a in sys.argv[1:]:
    print("#" * 20, a)
    show(a)
"""

MSL_SPLIT = re.compile(rb'(?=#include <metal_stdlib>)')


def do_build():
    log = os.path.join(TMP, "probe-build-manual.log")
    cmd = [UNITY, "-batchmode", "-nographics", "-quit",
           "-projectPath", PROBE,
           "-executeMethod", "ForceVariants.BuildAll",
           "-logFile", log]
    print("running:", " ".join(cmd))
    subprocess.run(cmd, check=False)
    for line in open(log, errors="replace"):
        if "FORCE-VARIANTS" in line or "PROBE-BUILD" in line:
            print(line.rstrip())


def do_compare():
    bundles = [f"{PROBE}/Bundles/osx/probe-rwblit.bundle",
               f"{PROBE}/Bundles/ios/probe-rwblit.bundle",
               f"{PROBE}/Bundles/osx/probe-rwmote.bundle",
               f"{PROBE}/Bundles/ios/probe-rwmote.bundle"]
    py = VENV_PY if os.path.exists(VENV_PY) else sys.executable
    subprocess.run([py, "-c", COMPARE_SRC] + bundles, check=False)


def split_msl(blob):
    return [m.split(b'\x00')[0]
            for m in MSL_SPLIT.split(blob) if m.strip(b'\x00 ')]


def do_msl_diff():
    try:
        from UnityPy.helpers import CompressionHelper
        import UnityPy
    except ImportError:
        sys.path.insert(0, os.path.dirname(VENV_PY) + "/../lib/python3.14/site-packages")
        from UnityPy.helpers import CompressionHelper
        import UnityPy
    texts = {}
    for tag in ("osx", "ios"):
        env = UnityPy.load(f"{PROBE}/Bundles/{tag}/probe-rwmote.bundle")
        for o in env.objects:
            if o.type.name != "Shader":
                continue
            s = o.read()
            cl, dl, off = (s.compressedLengths[0][0],
                           s.decompressedLengths[0][0], s.offsets[0][0])
            chunk = bytes(s.compressedBlob)[off:off + cl]
            d = CompressionHelper.decompress_lz4(chunk, dl) if cl != dl else chunk
            texts[tag] = split_msl(d)
    a, b = texts["osx"], texts["ios"]
    print(f"segments osx/ios: {len(a)}/{len(b)}")
    for i, (x, y) in enumerate(zip(a, b)):
        print(f"segment {i}: {len(x)} vs {len(y)} bytes, identical={x == y}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--msl-diff", action="store_true")
    ns = ap.parse_args()
    if ns.build:
        do_build()
    if ns.compare:
        do_compare()
    if ns.msl_diff:
        do_msl_diff()
    if not (ns.build or ns.compare or ns.msl_diff):
        ap.print_help()
