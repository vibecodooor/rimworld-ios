import UnityPy, json
D="<repo>/RimWorldMac-nosteam.app/Contents/Resources/Data/"
env=UnityPy.load(D+"resources.assets")
want={3678,3652,3676,3672,3748,3702,3728,3704,3662,3736,3607,3631}
for o in env.objects:
    if o.type.name!="Shader" or o.path_id not in want: continue
    s=o.read(); name=s.m_ParsedForm.m_Name or s.m_Name
    t=o.read_typetree()
    print('='*25, name, o.path_id)
    for ss in t['m_ParsedForm']['m_SubShaders']:
        for p in ss['m_Passes']:
            st=dict(p.get('m_State',{}))
            st.pop('rtBlend0',None); st.pop('rtBlend1',None); st.pop('rtBlend2',None)
            st.pop('rtBlend3',None); st.pop('rtBlend4',None); st.pop('rtBlend5',None)
            st.pop('rtBlend6',None); st.pop('rtBlend7',None)
            print(' pass m_Name=%r type=%s'%(p.get('m_Name'),p.get('m_Type')))
            print('  state:', json.dumps(st, default=str))
