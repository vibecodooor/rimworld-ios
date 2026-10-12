import UnityPy, json, glob, os
# load our exported iOS build's shaders? Instead: import-check via Library metadata is complex.
# Use UnityPy on the exported Xcode build's Data/Raw? Simplest: build AssetBundles is heavy.
# Alternative: read Library/ShaderCache? Skip: verify via editor log + asset import success.
# Instead dump OUR shader source-declared names present in project:
for f in sorted(glob.glob('<repo>/probes/bootstrap/Assets/Resources/Materials/*/*.shader')):
    txt=open(f).read()
    import re
    m=re.search(r'Shader\s+"([^"]+)"',txt)
    print(os.path.basename(os.path.dirname(f))+'/'+os.path.basename(f), '->', m.group(1) if m else '???')
