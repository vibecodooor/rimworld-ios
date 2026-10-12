import UnityPy, json, struct
D="<repo>/RimWorldMac-nosteam.app/Contents/Resources/Data/"
env=UnityPy.load(D+"resources.assets")
want={"Custom/BlitExact","Custom/Cutout","Custom/CutoutComplex"}
out={}
for o in env.objects:
    if o.type.name!="Shader": continue
    s=o.read(); pf=s.m_ParsedForm
    name=pf.m_Name or s.m_Name
    if name not in want: continue
    info=dict(pid=o.path_id, name=name, fallback=pf.m_FallbackName, req=getattr(s,'m_ShaderRequirements',None),
              keywords=list(pf.m_KeywordNames),
              props=[dict(n=p.m_Name,t=int(p.m_Type),d=list(p.m_Dims) if hasattr(p,'m_Dims') else None) for p in pf.m_PropInfo.m_Props])
    subs=[]
    for ss in pf.m_SubShaders:
        passes=[]
        for p in ss.m_Passes:
            st=dict(name=p.m_Name, tags=dict(p.m_Tags) if hasattr(p.m_Tags,'keys') or hasattr(p.m_Tags,'__iter__') else str(p.m_Tags),
                    blend=p.m_Blend if hasattr(p,'m_Blend') else None,
                    blendOp=getattr(p,'m_BlendOp',None), cull=getattr(p,'m_CullMode',None),
                    ztest=getattr(p,'m_ZTest',None), zwrite=getattr(p,'m_ZWrite',None),
                    stencil=getattr(p,'m_StencilRef',None) if hasattr(p,'m_StencilRef') else None)
            try:
                st['cull']=int(p.m_CullMode); st['ztest']=int(p.m_ZTest); st['zwrite']=int(p.m_ZWrite)
            except Exception: pass
            passes.append(st)
        subs.append(dict(lod=getattr(ss,'m_LOD',None), tags=str(ss.m_Tags), passes=passes))
    info['subshaders']=subs
    # decompressed blob header: version string?
    from UnityPy.helpers import CompressionHelper
    i=0
    cl=s.compressedLengths[i][0]; dl=s.decompressedLengths[i][0]; off=s.offsets[i][0]
    chunk=bytes(s.compressedBlob)[off:off+cl]
    d=CompressionHelper.decompress_lz4(chunk,dl) if cl!=dl else chunk
    n=struct.unpack_from("<I",d,0)[0]
    # find ascii version string
    import re
    strs=re.findall(rb'[ -~]{6,}', d)
    info['blob_header_words']=[hex(w) for w in struct.unpack_from("<8I",d,4)]
    info['blob_ascii']=[t.decode() for t in strs[:20]]
    info['n_blob_entries']=n
    out[name]=info
    print("="*20, name, "pid", o.path_id)
    print(json.dumps(info, indent=1, default=str))
json.dump(out, open("$RW_WORK/rw-shaders/parsed3.json","w"), indent=1, default=str)
