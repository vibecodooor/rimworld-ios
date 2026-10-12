import UnityPy, json
D="<repo>/RimWorldMac-nosteam.app/Contents/Resources/Data/"
env=UnityPy.load(D+"resources.assets")
out=[]
for o in env.objects:
    if o.type.name!="Shader": continue
    s=o.read(); pf=s.m_ParsedForm
    name=pf.m_Name or s.m_Name
    if not (name.startswith("Custom/") or name in ("GrayscaleGUITexture",)): continue
    t=o.read_typetree()
    subs=[]
    for ss in t['m_ParsedForm']['m_SubShaders']:
        passes=[]
        for p in ss['m_Passes']:
            st=p.get('m_State',{})
            rb=st.get('rtBlend0',{})
            def bv(x): return x.get('val') if isinstance(x,dict) else x
            progs={}
            for prog in ('progVertex','progFragment'):
                pr=p.get(prog,{})
                tiers=[]
                for tr in pr.get('m_PlayerSubPrograms',[]):
                    tiers.append([{'kw':e.get('m_KeywordIndices'),'req':e.get('m_ShaderRequirements')} for e in (tr or [])])
                progs[prog]={'tiers':tiers}
            passes.append({'name':p.get('m_Name'),'type':p.get('m_Type'),'platforms':p.get('m_Platforms'),
                'progMask':p.get('m_ProgramMask'),'inst':p.get('m_HasInstancingVariant'),
                'blend':[bv(rb.get('srcBlend')),bv(rb.get('destBlend')),bv(rb.get('srcBlendAlpha')),bv(rb.get('destBlendAlpha'))],
                **progs})
        subs.append({'lod':ss.get('m_LOD'),'tags':ss.get('m_Tags'),'passes':passes})
    props=[{'n':pp.m_Name,'t':pp.m_Type} for pp in pf.m_Props] if hasattr(pf,'m_Props') else []
    out.append({'pid':o.path_id,'name':name,'props':props,'subs':subs})
json.dump(out,open('$RW_WORK/rw-shaders/all_custom.json','w'))
print(len(out),'shaders')
