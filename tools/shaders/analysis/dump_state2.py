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
    for si,ss in enumerate(t['m_ParsedForm']['m_SubShaders']):
        print(f" sub[{si}] lod={ss.get('m_LOD')} tags={ss.get('m_Tags')}")
        for pi,p in enumerate(ss['m_Passes']):
            st=p.get('m_State',{})
            print(f"  pass[{pi}] name={p.get('m_Name')!r} useName={p.get('m_UseName')!r} type={p.get('m_Type')} platforms={p.get('m_Platforms')} progMask={p.get('m_ProgramMask')} inst={p.get('m_HasInstancingVariant')}")
            print(f"   state:", json.dumps(st, default=str)[:800])
            for prog in ('progVertex','progFragment'):
                pr=p.get(prog,{})
                print(f"   {prog}: params={json.dumps(pr.get('m_CommonParameters',{}),default=str)[:400]}")
                print(f"    playerSub[{len(pr.get('m_PlayerSubPrograms',[]))} tiers]; tier3={json.dumps(pr.get('m_PlayerSubPrograms',[None,None,None,None])[3],default=str)[:400]}")
