import UnityPy, struct, sys, re
from UnityPy.helpers import CompressionHelper
def dump(path, outprefix):
    env=UnityPy.load(path)
    for o in env.objects:
        if o.type.name!="Shader": continue
        s=o.read(); pf=s.m_ParsedForm
        name=(pf.m_Name or s.m_Name).replace('/','_')
        t=o.read_typetree()
        print(f"== {name}: keywords={t['m_ParsedForm'].get('m_KeywordNames')}")
        for i in range(len(s.compressedLengths)):
            cl=s.compressedLengths[i][0]; dl=s.decompressedLengths[i][0]; off=s.offsets[i][0]
            chunk=bytes(s.compressedBlob)[off:off+cl]
            d=CompressionHelper.decompress_lz4(chunk,dl) if cl!=dl else chunk
            n=struct.unpack_from("<I",d,0)[0]
            words=struct.unpack_from("<8I",d,4)
            print(f" blob[{i}]: n={n} header={[hex(w) for w in words]}")
            # entries: after header? find xlatMtlMain occurrences and text segments
            texts=re.findall(rb'#include <metal_stdlib>.*?(?=#include <metal_stdlib>|\Z)', d, re.S)
            print(f"  MSL segments: {len(texts)} sizes={[len(x) for x in texts]}")
            open(f"{outprefix}.{name}.blob{i}.msl","wb").write(b"\n/* ==== */\n".join(texts))
for a in sys.argv[1:]:
    tag=a.split('/')[-2]
    dump(a, f"$RW_WORK/rw-shaders/probe_{tag}")
