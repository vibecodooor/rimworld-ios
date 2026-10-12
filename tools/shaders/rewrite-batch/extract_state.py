#!/usr/bin/env python3
"""extract_state.py — parsed-form -> per-shader state JSON for rewrite authoring.

Reads the RETAIL game bundle (read-only) and dumps, for every Custom/* shader
(plus GrayscaleGUITexture), the exact state a ShaderLab rewrite must mirror:
subshader LOD + tags, per-pass blend factors, ZTest/ZWrite/cull, pass name,
platforms/program mask/instancing flag, and compiled tier slots
(keywords + m_ShaderRequirements).

Usage:
  python3 extract_state.py [--bundle PATH] [--out DIR]
Defaults match this repo (RimWorldMac-nosteam.app, writes all_custom.json +
<pid>.json files into --out).

Requires: UnityPy (pip install UnityPy).
"""
import argparse, json, os, sys

RETAIL = "<repo>/RimWorldMac-nosteam.app/Contents/Resources/Data/resources.assets"

def typ(o):
    return o.type.name

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", default=RETAIL)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "state"))
    args = ap.parse_args()
    import UnityPy
    env = UnityPy.load(args.bundle)
    os.makedirs(args.out, exist_ok=True)
    index = []
    for o in env.objects:
        if typ(o) != "Shader":
            continue
        s = o.read()
        try:
            name = s.m_ParsedForm.m_Name or s.m_Name
        except Exception:
            continue
        if not (name.startswith("Custom/") or name == "GrayscaleGUITexture"):
            continue
        t = o.read_typetree()
        subs = []
        for ss in t["m_ParsedForm"]["m_SubShaders"]:
            passes = []
            for p in ss["m_Passes"]:
                st = p.get("m_State", {})
                def num(x):
                    return x.get("val") if isinstance(x, dict) else x
                rb = st.get("rtBlend0", {})
                progs = {}
                for prog in ("progVertex", "progFragment"):
                    pr = p.get(prog, {})
                    tiers = []
                    for tr in pr.get("m_PlayerSubPrograms", []):
                        tiers.append([
                            {"kw": e.get("m_KeywordIndices"), "req": e.get("m_ShaderRequirements")}
                            for e in (tr or [])])
                    progs[prog] = {"tiers": tiers}
                passes.append({
                    "passName": p.get("m_Name"), "type": p.get("m_Type"),
                    "platforms": p.get("m_Platforms"), "progMask": p.get("m_ProgramMask"),
                    "inst": p.get("m_HasInstancingVariant"),
                    "blend": [num(rb.get("srcBlend")), num(rb.get("destBlend")),
                              num(rb.get("srcBlendAlpha")), num(rb.get("destBlendAlpha"))],
                    "zTest": num(st.get("zTest")), "zWrite": num(st.get("zWrite")),
                    "cull": num(st.get("culling")),
                    **progs})
            subs.append({"lod": ss.get("m_LOD"), "tags": ss.get("m_Tags"), "passes": passes})
        try:
            props = [{"n": pp.m_Name, "t": pp.m_Type} for pp in s.m_ParsedForm.m_Props]
        except Exception:
            props = []
        rec = {"pid": o.path_id, "name": name, "props": props, "subs": subs}
        index.append({"pid": o.path_id, "name": name})
        with open(os.path.join(args.out, "%d.json" % o.path_id), "w") as f:
            json.dump(rec, f, indent=1, default=str)
    with open(os.path.join(args.out, "index.json"), "w") as f:
        json.dump(sorted(index, key=lambda r: r["name"]), f, indent=1)
    print("wrote %d shaders to %s" % (len(index), args.out))

if __name__ == "__main__":
    main()
