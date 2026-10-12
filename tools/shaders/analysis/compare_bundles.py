import UnityPy, json, struct, sys
def show(path):
    env=UnityPy.load(path)
    print("#"*30, path)
    for o in env.objects:
        if o.type.name!="Shader": continue
        s=o.read(); pf=s.m_ParsedForm
        t=o.read_typetree()
        print("==", pf.m_Name or s.m_Name, "pid", o.path_id)
        for si,ss in enumerate(t['m_ParsedForm']['m_SubShaders']):
            for pi,p in enumerate(ss['m_Passes']):
                print(f" pass[{pi}] platforms={p.get('m_Platforms')} mask={p.get('m_ProgramMask')} inst={p.get('m_HasInstancingVariant')}")
                for prog in ('progVertex','progFragment'):
                    pr=p.get(prog,{})
                    tiers=pr.get('m_PlayerSubPrograms',[])
                    for ti,tl in enumerate(tiers):
                        for sp in (tl or []):
                            print(f"  {prog} tier{ti}: blobIdx={sp.get('m_BlobIndex')} kwIdx={sp.get('m_KeywordIndices')} req={sp.get('m_ShaderRequirements')} gpuType={sp.get('m_GpuProgramType')}")
        for i in range(len(s.compressedLengths)):
            cl=s.compressedLengths[i][0]; dl=s.decompressedLengths[i][0]
            print(f" blob[{i}]: compressed={cl} decompressed={dl}")
for a in sys.argv[1:]: show(a)
