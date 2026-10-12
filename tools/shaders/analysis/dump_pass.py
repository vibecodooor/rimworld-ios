import UnityPy, json
D="<repo>/RimWorldMac-nosteam.app/Contents/Resources/Data/"
env=UnityPy.load(D+"resources.assets")
for o in env.objects:
    if o.type.name!="Shader": continue
    s=o.read()
    name=(s.m_ParsedForm.m_Name or s.m_Name)
    if name!="Custom/Cutout": continue
    # raw typetree of the Shader object
    t=o.read_typetree()
    print("Shader keys:", list(t.keys()))
    for k,v in t.items():
        if k in ('m_ParsedForm','m_Script','m_Name'): continue
        print("----",k,":", str(v)[:600])
    # pass typetree
    pf=s.m_ParsedForm
    p=pf.m_SubShaders[0].m_Passes[0]
    print("pass obj type:", type(p))
    try:
        pt=p.object_reader.read_typetree() if hasattr(p,'object_reader') else "n/a"
        print(json.dumps(pt, indent=1, default=str)[:4000])
    except Exception as e:
        print("pass typetree err", e)
    break
