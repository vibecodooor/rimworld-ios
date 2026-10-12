import re,os,sys,collections
SRC="$RW_WORK/rw-managed/src/acs"
txt=open(sys.argv[1]).read()
names=set(re.findall(r'new (?:List|Dictionary)<(?:string, )?([\w\.]+)>',txt))
PRIM={"int","float","bool","byte","sbyte","short","ushort","uint","long","ulong","double","char","decimal","string"}
UNITY={"Color":"UnityEngine.Color","Color32":"UnityEngine.Color32","Vector2":"UnityEngine.Vector2","Vector3":"UnityEngine.Vector3","Vector4":"UnityEngine.Vector4","Rect":"UnityEngine.Rect","Quaternion":"UnityEngine.Quaternion","Matrix4x4":"UnityEngine.Matrix4x4","Bounds":"UnityEngine.Bounds","Vector2Int":"UnityEngine.Vector2Int","Vector3Int":"UnityEngine.Vector3Int"}
# index: simple type name -> list of (ns, file basename, nested?)
decl=collections.defaultdict(list)
for d,_,fs in os.walk(SRC):
    for f in fs:
        if not f.endswith(".cs"): continue
        s=open(os.path.join(d,f),errors="ignore").read()
        m=re.search(r'^namespace\s+([\w\.]+)',s,re.M); ns=m.group(1) if m else ""
        for m in re.finditer(r'^([ \t]*)(public[ \t]+|internal[ \t]+|private[ \t]+|protected[ \t]+)?(?:readonly\s+|unsafe\s+|partial\s+|sealed\s+)*(struct|enum)\s+(\w+)',s,re.M):
            decl[m.group(4)].append((ns,f[:-3],len(m.group(1))>0,(m.group(2) or "").strip()))
res={}
for n in names:
    if n in PRIM: continue
    if n in UNITY: res[n]=UNITY[n]; continue
    parts=n.split(".")
    if len(parts)>1:
        c=decl.get(parts[-1],[])
        hit=[x for x in c if x[1]==parts[0] or x[1].startswith(parts[0])]
        if hit and hit[0][3]=="public":
            res[n]=(hit[0][0]+"."+n) if hit[0][0] else n
        continue
    c=[x for x in decl.get(n,[]) if not x[2] and x[3]=="public"]
    if len(c)==1 or (c and len(set(x[0] for x in c))==1): res[n]=(c[0][0]+"."+n) if c[0][0] else n
out=[]
drop=0
for line in txt.split("\n"):
    m=re.match(r'\s*static void Touch(?:List|Dict)_\w+\(\)',line)
    if m:
        t=re.search(r'new (?:List|Dictionary)<(?:string, )?([\w\.]+)>',line).group(1)
        if t in PRIM: out.append(line); continue
        if t not in res: drop+=1; continue
        q=res[t]
        line=re.sub(r'(?<![\w\.])'+re.escape(t)+r'(?![\w])',q,line)
        out.append(line); continue
    out.append(line)
txt2="\n".join(out)
# drop calls to dropped methods
live=set(re.findall(r'static void (Touch(?:List|Dict)_\w+)\(',txt2))
txt2=re.sub(r'\b(Touch(?:List|Dict)_\w+)\(\);\s*',lambda m: m.group(0) if m.group(1) in live or True else "",txt2)
def fixcalls(t):
    lines=[]
    for l in t.split("\n"):
        if re.match(r'\s*Touch(List|Dict)_',l):
            parts=re.findall(r'(Touch(?:List|Dict)_\w+)\(\);',l)
            parts=[p for p in parts if p in live]
            if not parts: continue
            l="        "+" ".join(p+"();" for p in parts)
        lines.append(l)
    return "\n".join(lines)
txt2=fixcalls(txt2)
open(sys.argv[2],"w").write(txt2)
print("types",len(names),"resolved",len(res),"dropped methods",drop)
