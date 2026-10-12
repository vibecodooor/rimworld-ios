import UnityPy
D="<repo>/RimWorldMac-nosteam.app/Contents/Resources/Data/"
env=UnityPy.load(D+"resources.assets")
for o in env.objects:
    if o.type.name!="Shader": continue
    s=o.read()
    name=(s.m_ParsedForm.m_Name or s.m_Name)
    if name!="Custom/BlitExact": continue
    pf=s.m_ParsedForm
    print("Shader attrs:", [a for a in dir(s) if a.startswith('m_')])
    ss=pf.m_SubShaders[0]
    print("SubShader attrs:", [a for a in dir(ss) if a.startswith('m_')])
    p=ss.m_Passes[0]
    print("Pass attrs:", [a for a in dir(p) if not a.startswith('_')])
    for a in [a for a in dir(p) if a.startswith('m_')]:
        try: print(a, "=", str(getattr(p,a))[:400])
        except Exception as e: print(a, "ERR", e)
    print("PropInfo attrs:", [a for a in dir(pf.m_PropInfo) if a.startswith('m_')])
    for pr in pf.m_PropInfo.m_Props:
        print("prop:", pr.m_Name, "type:", int(pr.m_Type), "flags:", int(pr.m_Flags) if hasattr(pr,'m_Flags') else None,
              "def:", [float(x) for x in pr.m_DefValue] if hasattr(pr,'m_DefValue') else None,
              "tex:", getattr(pr,'m_DefTexture',None))
    break
