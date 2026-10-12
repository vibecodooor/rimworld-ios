import re,os,collections,sys
root='src/acs'
structs=set(); enums=set()
files=[]
for d,_,fs in os.walk(root):
    for f in fs:
        if f.endswith('.cs'): files.append(os.path.join(d,f))
for p in files:
    s=open(p,errors='ignore').read()
    for m in re.finditer(r'\b(?:public|internal|private|protected)?\s*(?:readonly\s+|unsafe\s+|partial\s+)*(struct|enum)\s+(\w+)',s):
        (structs if m.group(1)=='struct' else enums).add(m.group(2))
prims={'int','float','bool','byte','sbyte','short','ushort','uint','long','ulong','double','char','decimal'}
unity_structs={'Vector2','Vector3','Vector4','Color','Color32','Rect','IntVec3','IntVec2','Quaternion','Vector2Int','Vector3Int','Bounds','Matrix4x4','float3','float2','int2','int3','Rot4','CellRect','Pair','LocalTargetInfo','TargetInfo','GlobalTargetInfo','PlanetTile','IntRange','FloatRange','QualityRange','QualityCategory'}
vt=prims|structs|enums|unity_structs
fieldre=re.compile(r'^\s*(?:public|internal|private|protected)\s+(?:static\s+)?(?:readonly\s+)?((?:List|Dictionary|HashSet)<[^;=(]*>)\s+\w+\s*(?:;|=)',re.M)
inst=collections.Counter()
for p in files:
    s=open(p,errors='ignore').read()
    for m in fieldre.finditer(s):
        t=m.group(1)
        inner=re.findall(r'[A-Za-z_][\w\.]*',t)
        if any(x in vt for x in inner[1:]):
            inst[t]+=1
print('distinct List/Dictionary/HashSet field instantiations with a value-type argument:',len(inst))
print('struct types:',len(structs),'enum types:',len(enums))
for t,c in inst.most_common(25): print(c,t)
