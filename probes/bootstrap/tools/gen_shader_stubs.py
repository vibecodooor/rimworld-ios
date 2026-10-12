#!/usr/bin/env python3
"""Generate trivial stand-in shaders under Assets/Resources/Materials/<path>.shader for every shaderPath
named in Data/Core Defs + every ShaderDatabase.LoadShader("...") literal (list: shaderpaths.txt, one path per line).
Placeholder only: lets Resources.Load("Materials/<path>", typeof(Shader)) return a non-null Shader. NOT the real shaders."""
import os, sys
paths, proj = sys.argv[1], sys.argv[2]
TPL = '''Shader "RWBootstrapStub/%s"
{
    Properties { _MainTex ("Texture", 2D) = "white" {} _MaskTex ("Mask", 2D) = "white" {} _Color ("Color", Color) = (1,1,1,1) _ColorTwo ("ColorTwo", Color) = (1,1,1,1) }
    SubShader
    {
        Tags { "Queue"="Transparent" "RenderType"="Transparent" }
        Blend SrcAlpha OneMinusSrcAlpha
        ZWrite Off
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            sampler2D _MainTex; float4 _MainTex_ST; fixed4 _Color;
            struct v2f { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; };
            v2f vert(appdata_base v) { v2f o; o.pos = UnityObjectToClipPos(v.vertex); o.uv = TRANSFORM_TEX(v.texcoord, _MainTex); return o; }
            fixed4 frag(v2f i) : SV_Target { return tex2D(_MainTex, i.uv) * _Color; }
            ENDCG
        }
    }
}
'''
for p in open(paths).read().split():
    d = os.path.join(proj, "Assets/Resources/Materials", os.path.dirname(p)); os.makedirs(d, exist_ok=True)
    open(os.path.join(proj, "Assets/Resources/Materials", p + ".shader"), "w").write(TPL % p)
