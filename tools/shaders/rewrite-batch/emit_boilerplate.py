#!/usr/bin/env python3
"""emit_boilerplate.py — state JSON -> ShaderLab skeleton with correct render state.

Automates the mechanical part of each rewrite: tags/LOD/blend/depth/cull/pass
name/instancing pragma are emitted from extract_state.py output; the author
fills in ONLY the HLSL bodies (vertex/fragment) from the MSL reference.

Blend enum (Unity GfxBlendMode): 0 Zero, 1 One, 5 SrcAlpha, 10 OneMinusSrcAlpha.
ZTest enum (GfxCompareFunction): 0 Disabled, 4 LEqual, 8 Always.
Cull enum (GfxCullMode): 0 Off, 2 Back. zWrite: 0 Off, 1 On.

Usage:
  python3 emit_boilerplate.py <state-dir>/<pid>.json --shader-name NAME [--out FILE]
Prints to stdout when --out is omitted.
"""
import argparse, json, sys

BLEND = {0: "Zero", 1: "One", 5: "SrcAlpha", 10: "OneMinusSrcAlpha"}
ZTEST = {0: "Off", 4: "LEqual", 8: "Always"}
CULL = {0: "Off", 2: "Back"}

def ej(v, table, what):
    if v is None:
        return None
    v = int(v)
    if v not in table:
        raise SystemExit("unsupported %s value %r (extend %s table)" % (what, v, what))
    return table[v]

def blendline(b):
    s, d, sa, da = (int(x) for x in b)
    base = "Blend %s %s" % (ej(s, BLEND, "blend"), ej(d, BLEND, "blend"))
    if (s, d) != (sa, da):
        base += ", %s %s" % (ej(sa, BLEND, "blend"), ej(da, BLEND, "blend"))
    return base

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("state")
    ap.add_argument("--shader-name", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    rec = json.load(open(args.state))
    L = []
    A = L.append
    A('// AUTO-GENERATED render-state skeleton from retail pid %(pid)d (%(name)s).' % rec)
    A('// Fill in VERT_BODY / FRAG_BODY from the MSL reference, then import-check.')
    A('Shader "%s"' % args.shader_name)
    A('{')
    A('    Properties { _MainTex ("Texture", 2D) = "white" {} } // TODO: props from state')
    for si, ss in enumerate(rec["subs"]):
        A('    SubShader // TODO: author: verify subshader %d vs MSL pass count' % si)
        A('    {')
        tags = (ss.get("tags") or {}).get("tags", [])
        if tags:
            A('        Tags { %s }' % " ".join('"%s" = "%s"' % tuple(t) for t in tags))
        A('        LOD %d' % (ss.get("lod") or 0))
        for p in ss["passes"]:
            if p["type"] != 0 or not p["platforms"]:
                A('        // SKIP: type-%(type)s/empty-platforms pass (GrabPass or procedural stub) — hand-author' % p)
                continue
            A('        Pass')
            A('        {')
            if p["passName"]:
                A('            Name "%s"' % p["passName"])
            A('            ' + blendline(p["blend"]))
            zt = ej(p["zTest"], ZTEST, "ztest")
            A('            ZTest %s' % zt)
            A('            ZWrite %s' % ("On" if int(p["zWrite"]) else "Off"))
            A('            Cull %s' % ej(p["cull"], CULL, "cull"))
            A('            CGPROGRAM')
            A('            #pragma vertex vert')
            A('            #pragma fragment frag')
            if p["inst"]:
                A('            #pragma multi_compile INSTANCING_ON // retail ships INSTANCING_ON variant')
            A('            #include "UnityCG.cginc"')
            A('            // TODO VERT_BODY / FRAG_BODY from MSL')
            A('            ENDCG')
            A('        }')
        A('    }')
    A('}')
    out = "\n".join(L) + "\n"
    if args.out:
        open(args.out, "w").write(out)
    else:
        sys.stdout.write(out)

if __name__ == "__main__":
    main()
