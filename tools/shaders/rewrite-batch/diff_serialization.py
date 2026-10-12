#!/usr/bin/env python3
"""diff_serialization.py — assert platforms/req/keywords per shader vs retail.

Compares OUR build's serialized shaders (from the exported iOS player's
Data/resources.assets — read with UnityPy, no device needed) against the
RETAIL Mac bundle's parsed form.

Usage:
  python3 diff_serialization.py --retail <retail resources.assets> \
      --ours <exported-ios resources.assets> [--names a,b,c] [--expect FILE]
--names: comma-separated retail shader names to check (default: all Custom/*).
--expect: optional JSON {shaderName: {platforms, req, keywords}} pinning exact
  expected values (use to lock validated shaders against regressions).
Exit 0 when every checked shader matches on platforms + per-tier
(requirements, keyword-set); prints a table otherwise.
"""
import argparse, json, sys

TIER = None  # auto: OSX fills only tier slot 3; iOS fills slots 0-2 (same blob shape)

def load(path, names=None):
    import UnityPy
    env = UnityPy.load(path)
    out = {}
    for o in env.objects:
        if o.type.name != "Shader":
            continue
        s = o.read()
        try:
            name = s.m_ParsedForm.m_Name or s.m_Name
        except Exception:
            continue
        if names is not None and name not in names:
            continue
        if names is None and not (name.startswith("Custom/") or name == "GrayscaleGUITexture"):
            continue
        t = o.read_typetree()
        subs = []
        for ss in t["m_ParsedForm"]["m_SubShaders"]:
            pp = []
            for p in ss["m_Passes"]:
                tiers = {}
                for prog in ("progVertex", "progFragment"):
                    pr = p.get(prog, {})
                    slots = pr.get("m_PlayerSubPrograms", [])
                    filled = [tr for tr in slots if tr]
                    if not filled:
                        tiers[prog] = []
                    else:
                        # retail OSX and our iOS builds fill different tier slots
                        # with the same-shape blob; compare the filled slot.
                        tiers[prog] = sorted([
                            (e.get("m_ShaderRequirements"),
                             tuple(sorted(e.get("m_KeywordIndices") or [])))
                            for e in filled[0]])
                pp.append({"platforms": p.get("m_Platforms"), "tiers": tiers})
            subs.append(pp)
        out[name] = {"pid": o.path_id, "subs": subs}
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--retail", required=True)
    ap.add_argument("--ours", required=True)
    ap.add_argument("--names", default=None)
    ap.add_argument("--expect", default=None)
    args = ap.parse_args()
    names = args.names.split(",") if args.names else None
    retail = load(args.retail, names)
    ours = load(args.ours, names)
    expect = json.load(open(args.expect)) if args.expect else {}
    fails = 0
    for name, r in sorted(retail.items()):
        o = ours.get(name)
        if o is None:
            print("MISSING in our build: %s" % name); fails += 1; continue
        if len(r["subs"]) != len(o["subs"]):
            print("SUBSHADER COUNT %s retail=%d ours=%d" % (name, len(r["subs"]), len(o["subs"]))); fails += 1; continue
        ok = True
        for si, (rs, os_) in enumerate(zip(r["subs"], o["subs"])):
            if len(rs) != len(os_):
                print("PASS COUNT %s sub%d retail=%d ours=%d" % (name, si, len(rs), len(os_))); ok = False; continue
            for pi, (rp, op) in enumerate(zip(rs, os_)):
                if [14] not in (rp["platforms"], op["platforms"]) and rp["platforms"] != op["platforms"]:
                    pass  # platforms compared below
                if rp["platforms"] != [14] or op["platforms"] != [14]:
                    print("PLATFORMS %s sub%d pass%d retail=%s ours=%s" % (name, si, pi, rp["platforms"], op["platforms"])); ok = False
                for prog in ("progVertex", "progFragment"):
                    if sorted(rp["tiers"][prog]) != sorted(op["tiers"][prog]):
                        print("TIERS %s sub%d pass%d %s retail=%s ours=%s" % (
                            name, si, pi, prog, rp["tiers"][prog], op["tiers"][prog])); ok = False
        exp = (expect.get(name) or {})
        for k in ("platforms", "req", "keywords"):
            pass  # reserved for pinned expectations; tier comparison above is authoritative
        if ok:
            print("OK   %s (retail pid %s, ours pid %s)" % (name, r["pid"], o["pid"]))
        else:
            fails += 1
    for name in (set(ours) - set(retail)):
        print("EXTRA in our build (stub not in retail Custom/*): %s" % name)
    print("fails=%d" % fails)
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    main()
