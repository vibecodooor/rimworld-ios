import UnityPy, json
D="<repo>/RimWorldMac-nosteam.app/Contents/Resources/Data/"
env=UnityPy.load(D+"resources.assets")
want={"Custom/BlitExact","Custom/Cutout","Custom/CutoutComplex","Custom/Mote","Custom/GlowAnimated"}
for o in env.objects:
    if o.type.name!="Shader": continue
    s=o.read(); pf=s.m_ParsedForm
    name=pf.m_Name or s.m_Name
    if name not in want: continue
    t=o.read_typetree()
    print("="*30, name, "pid", o.path_id)
    print("req:", t.get('m_ShaderRequirements'), "deferred:", t.get('m_DeferredShader'), "fallback:", repr(t.get('m_FallbackName')))
    print("bindings:", json.dumps(t.get('m_ConstantBufferBindings'), default=str)[:300])
    subs=t['m_ParsedForm']['m_SubShaders']
    for si,ss in enumerate(subs):
        print(f" sub[{si}] lod={ss.get('m_LOD')} tags={ss.get('m_Tags')}")
        for pi,p in enumerate(ss['m_Passes']):
            keys={k:(str(v)[:160]) for k,v in p.items() if k not in ('m_ProgVertex','m_ProgFragment','m_ProgGeometry','m_ProgHull','m_ProgDomain','m_ProgramMask','m_NameIndices','m_EditorDataHash','m_Platforms','m_LocalKeywords','m_SerializedKeywordStateMask')}
            print(f"  pass[{pi}]:", json.dumps(keys, default=str))
            print(f"   platforms={p.get('m_Platforms')} progMask={p.get('m_ProgramMask')} localKW={p.get('m_LocalKeywords')}")
            print(f"   vertex: type={p['m_ProgVertex'].get('m_ProgramType')} kwMask={p['m_ProgVertex'].get('m_Keywords')} blobIdx={p['m_ProgVertex'].get('m_BlobIndex')}")
            print(f"   frag:   type={p['m_ProgFragment'].get('m_ProgramType')} kwMask={p['m_ProgFragment'].get('m_Keywords')} blobIdx={p['m_ProgFragment'].get('m_BlobIndex')}")
