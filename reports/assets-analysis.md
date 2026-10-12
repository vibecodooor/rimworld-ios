# Unity-serialized asset analysis (RimWorld 1.6.4871, Unity 2022.3.35f1, macOS build)

Date: 2026-10-07. Scope: read-only analysis of `RimWorldMac-nosteam.app` for Track B (IL2CPP rehost).
Tooling: Python 3.14 venv in the temp dir (`$RW_WORK/rw-assets/venv`) with UnityPy 1.25.4,
texture2ddecoder, fmod_toolkit, astc-encoder-py, Pillow, numpy. Nothing was written into the app;
all extraction output (decoded PNG samples, 874 MSL files, `.air` outputs, JSON) is in the temp dir
only and is not copied into this repo.

Labels: **[measured]** = I ran it and read the output; **[inferred]** = reasoned from measurements/docs;
**[not tested]** = no experiment done.

## TL;DR

- Everything serialized is **StandaloneOSX (BuildTarget 2)**, Unity 2022.3.35f1. [measured]
- **Textures:** 8,795 Texture2D, 755 MB, all decodable offline (DXT1/DXT5/BC7/RGBA32/RGB24/Alpha8).
  macOS BCn is not an iOS GPU format → must transcode to ASTC. 6x6 ASTC ≈ 332 MB. Transcoding is cheap and
  verified working. **Feasible.**
- **Shaders:** 211 Shader objects (191 `Custom/…`, 176 unique Custom names). Compiled data is **Metal
  only** (no GLCore/Vulkan/D3D). The Metal subprograms are **plain MSL source text** (hlslcc output), 874
  programs, 3.35 MB, and **all 874 compile for the iPhoneOS SDK** with `xcrun metal`. Original ShaderLab/HLSL
  source is **not** recoverable, but MSL is readable and Custom shaders are small (median 1.7 KB/program).
  **Feasible**, with a Unity-editor-side transplant/rewrite step that is not yet tested.
- **Audio:** 6,170 clips, 269 MB, all FMOD Vorbis in FSB5, all decode. iOS format choice not tested.
- **DLC bundles** contain only Texture2D + AudioClip (no shaders, materials, scripts). Built for StandaloneOSX,
  Unity docs state bundles can only be loaded on the platform they were built for → must be rebuilt.
- Biggest practical blocker is **not** the asset data but the rebuild pipeline (GUID/PathID/script binding,
  Resources path preservation, shader reconstruction in the Unity editor).

## 1. Object-type histogram per file [measured]

| File | Objects |
|---|---|
| `globalgamemanagers` | 18 manager objects (PlayerSettings, GraphicsSettings, ResourceManager, BuildSettings, QualitySettings, …) |
| `globalgamemanagers.assets` | MonoScript 6325, PreloadData 1, Material 1, Texture2D 1, Shader 1 (`Sprites/Default`), Sprite 1 |
| `resources.assets` | **Texture2D 3469, AudioClip 2437, Shader 207, Material 93**, TextAsset 16, MonoBehaviour 8, Font 5, ComputeShader 2, Sprite 1, GameObject 1, MeshRenderer 1, RectTransform 1 |
| `sharedassets0.assets` | PreloadData 1 |
| `sharedassets1.assets` | Shader 3 (`Hidden/ColorCorrection*`), PreloadData 1 |
| `level0` | GameObject 2, Transform 2, MonoBehaviour 2 (`LatestVersionGetter`, `Root_Entry`), Camera, AudioListener, settings objects |
| `level1` | GameObject 5, Transform 5, MonoBehaviour 7 (`BlackScreenFixer`×2, `LatestVersionGetter`, `CameraDriver`, `Root_Play`, `ColorCorrectionCurves`, `SubcameraDriver`), Camera, AudioListener, AudioReverbZone |
| `resources_royalty` | Texture2D 522, AudioClip 148, AssetBundle 1 |
| `resources_ideology` | Texture2D 1014, AudioClip 477, AssetBundle 1 |
| `resources_biotech` | Texture2D 1122, AudioClip 1014, AssetBundle 1 |
| `resources_anomaly` | Texture2D 991, AudioClip 1209, AssetBundle 1 |
| `resources_odyssey` | Texture2D 1677, AudioClip 885, AssetBundle 1 |

Notes:
- Only two scenes exist (`level0` = `Root_Entry`, `level1` = `Root_Play`), tiny. No meshes, no sprites worth
  mentioning, no prefabs. RimWorld's world is built from code; all art is Texture2D + Materials.
- `globalgamemanagers.assets` has 6,325 MonoScripts (5,857 Assembly-CSharp, rest Unity/TMP/Steamworks/Burst). The
  scenes only bind ~9 of them; the rest are used by `AddComponent` etc.
- `ResourceManager` (in `globalgamemanagers`) holds a 6,249-entry name→PPtr container (lowercase paths):
  `textures/…` 3456, `sounds/…` 2437, `materials/…` 286, `shaders/…` 14, `fonts…`, `text`, `backstories`. So Core
  art is loaded via `Resources.Load`-style names; **those path names must be preserved** on rebuild.

## 2. Texture2D [measured unless noted]

TextureFormat enum values: 1 Alpha8, 3 RGB24, 4 RGBA32, 10 DXT1, 12 DXT5, 25 BC7.

| Source | Count | Bytes | DXT5 | DXT1 | BC7 | RGBA32 | RGB24 | Alpha8 |
|---|---|---|---|---|---|---|---|---|
| resources.assets | 3469 | 254.4 MB | 3005 | 229 | 10 | 159 | 62 | 4 |
| Royalty | 522 | 27.7 MB | 437 | 81 | 4 | – | – | – |
| Ideology | 1014 | 49.2 MB | 907 | 59 | 7 | 34 | 7 | – |
| Biotech | 1122 | 147.8 MB | 926 | 108 | – | 77 | 11 | – |
| Anomaly | 991 | 63.4 MB | 918 | 41 | – | 25 | 7 | – |
| Odyssey | 1677 | 212.5 MB | 1520 | 126 | – | 30 | 1 | – |
| **Total** | **8795** | **755.1 MB** | **7713 (459 MB)** | **644 (86 MB)** | **21 (57 MB)** | **325 (130 MB)** | **88 (19 MB)** | **4 (3.4 MB)** |

(The BC7 total 21 = 10 core + 4 Royalty + 7 Ideology. The 4 Alpha8 are the TextMeshPro SDF font
atlases, 1024², e.g. `LiberationSans SDF Atlas`.)

- Dimensions (resources.assets): ≤64 px 1188, ≤128 1518, ≤256 543, ≤512 155, ≤1024 56, ≤2048 2, >2048 7
  (the 3840×2160 BC7 menu backgrounds, 8.3 MB each). Largest in DLCs: several 2048² DXT5 (5.6 MB each with mips).
  Overwhelmingly small sprites (≤128 px = 78 % of core). Non-power-of-two: 263/3469 core, 38+86+28+22 in DLCs.
- Mipmaps: core mip counts 1 (541), 6–13 (rest, mostly 7–9). Sprites mostly have full mip chains.
- Sampler: filter Trilinear 3007 / Bilinear 458 / Point 4; wrap Clamp 2737 / Repeat 730; aniso mostly 1.
  All Texture2D (dim 2), no cubemaps/arrays. Streaming mipmaps off. (core)
- **Readable flag:** only 4 core + 3 Anomaly textures are `isReadable=true`; the rest false. A rebuild must preserve
  those 7 flags (code probably calls GetPixels on them) [inferred].
- Pixel data: 3460 core textures stream from `resources.assets.resS`, 9 are inline. 5 "Font Texture" entries (dynamic
  OS-font atlases) have no data at all (stream path empty); not a problem, Unity regenerates dynamic font atlases.
- **Extractable / decodable:** decoded all textures in `resources.assets` (3464 OK + 5 empty dynamic-font
  placeholders) and all 5,326 DLC textures with UnityPy+texture2ddecoder, 0 failures, ~2 s for the core file.
  Spot-checked a BC7 3840×2160 (decoded to a correct picture) and a DXT5 sprite visually.
- **What iOS needs:** Unity's docs table (docs.unity3d.com Manual "Choose a GPU texture format by platform" /
  "Recommended, default, and supported texture formats") lists RGB(A) Compressed BC7, DXT1/BC1, DXT5/BC3 as
  **"iOS & tvOS: no"**, ASTC as "yes (6)" (not on A7 chip), ETC2 yes, PVRTC yes. Default iOS import is ASTC 6x6 "Normal
  quality". So all 7.7 k DXT5 / 644 DXT1 / 21 BC7 textures must be re-encoded; RGBA32/RGB24/Alpha8 are fine as-is
  (but ASTC saves a lot on the 130 MB of RGBA32).
- **Size on iOS** (computed from dims+mips, all textures): source 755 MB → ASTC 4x4 **731 MB**, ASTC 6x6 **332 MB**,
  ASTC 8x8 **183 MB**. Alpha8 SDF atlases would stay as-is (or R8).
- **Transcode cost** (tested with astc-encoder-py, 6x6, MEDIUM preset, single thread): 206 sampled textures
  (17.7 Mpx) in 3.6 s ≈ 5 Mpx/s; extrapolates to ~2–3 min for the whole set top-mips single-threaded [inferred
  extrapolation]. Quality (double-lossy BCn→ASTC, point-filtered pixel-art sprites at 6x6) was **not visually evaluated**.
  Pixel-art sprites with hard alpha edges may want 4x4 or RGBA32/ETC2 for the small ones.
- Memory risk [inferred]: RimWorld loads all textures; 332 MB (6x6) of GPU/CPU resident texture on a phone is
  significant but plausible; 8x8 for large terrain/overlays could halve it.

## 3. Shaders [measured]

### 3.1 Inventory

211 Shader objects: `resources.assets` 207, `globalgamemanagers.assets` 1 (`Sprites/Default`), `sharedassets1` 3.

| Class | Objects | Subprograms (Metal) | MSL bytes |
|---|---|---|---|
| `Custom/…` (RimWorld) | **191** (176 unique names; 13 names duplicated) | 416 | 807 KB |
| `TextMeshPro/…` | 11 | 128 | 621 KB |
| Unity built-in / other | 9: `Standard` (99 variants/282 progs), `Legacy Shaders/VertexLit`, `Sprites/Default`, `Unlit/Texture`, `Unlit/MetaOverlayDesaturated`, `Hidden/ColorCorrectionCurves`, `Hidden/ColorCorrectionCurvesSimple`, `Hidden/ColorCorrectionSelective`, `GrayscaleGUITexture` | 330 | 1.93 MB |
| **Total** | **211** | **874** (454 VS + 420 FS) | **3.35 MB** |

Custom shader structure: 174 have exactly 2 programs (1 vertex + 1 fragment), 17 have 4 (second pass or
`INSTANCING_ON`); passes: 166 single-pass, 24 two-pass, 1 three-pass. The only keyword seen on Custom shaders is
`INSTANCING_ON` (14). Median MSL per program ≈ 1.7 KB. 935 serialized properties across Custom shaders.
RimWorld's own list (Custom/): Additive Change Hue, BioferriteHarvester, Bioluminescent spore overlay, BlitExact,
BuildingSquashNStretch, BuildingWorking, Bullet shield psychic, CaveExitRope, Clouds, Cutout*, Darkness, Edge shadow,
EndlessPit, ExpandingIconUI, Fish Shadow, Fog of war, Gas rotating, Gravship* (≈10), GroundFog, HighlightRing, Indoor
mask*, Light overlay, Lightshaft, MapEdgeTerrain, MetaOverlay, Mote* (≈40), Multiply*Scroll*, Oxygen/Vacuum overlay*,
Pawn silhouette stencil*, PlanetGlow, Plant cutout/transparent, Pollution Cloud, Rain overlay, Ritual*, Rivers, Roads,
Roofed outdoor mask, Shadow mask, Silhouette, Snow, Solid Color*, Stars, Sun*, Terrain* (≈15, incl. water/lava),
Transparent*, UngeneratedPlanetParts, WaterDepth, World* (≈12), Wound/WoundSkin.

### 3.2 Graphics APIs present

- Every Shader's `platforms` list = `[14]` = `kShaderCompPlatformMetal`. **No GLCore, Vulkan, D3D11 or GLES
  subprograms exist.** (My first parse miscounted GLES types because it was reading parameter blobs as programs;
  corrected by walking `m_PlayerSubPrograms`/`m_BlobIndex` from the parsed form.) The macOS build is Metal-only.
- Subprogram types: only `MetalVS` (23) and `MetalFS` (24). No compute/geometry/tessellation programs.
  Two `ComputeShader` objects (`Mipmapper`, `EncodeBCn`) exist in resources.assets; not analysed further, and
  `EncodeBCn` is BCn-specific (runtime texture compression) [inferred; not tested].

### 3.3 Form of the Metal blobs (KEY QUESTION)

- Each program = Unity subprogram header + `0xF00DCAFE` wrapper (header offset 0x30, flags) + entry name
  `xlatMtlMain` + **UTF-8 Metal Shading Language source text** (`#include <metal_stdlib>` … `vertex Mtl_VertexOut
  xlatMtlMain(...)`). All 874/874 programs are text; **0 binary `.metallib`/AIR**. This is hlslcc/HLSLcc output
  (`u_xlat0` temporaries, `hlslcc_mtx4x4unity_ObjectToWorld`), i.e. already optimised and macro-expanded.
- **Compiles for iOS:** extracted all 874 MSL files and ran `xcrun -sdk iphoneos metal -c -x metal -std=metal3.0
  -mios-version-min=16.0` (Xcode 27.1, iPhoneOS27.1.sdk): **874/874 OK, 0 errors, 0 warnings-as-failures**, 874
  AIR files produced (7.5 MB). Features used: `function_constant` (473 files; `rp_output_remap_*`), `discard_fragment`
  (91), `texturecube` (61), `depth2d`+`sample_compare` (12/36), MRT `SV_Target1` (14). None of: simdgroup,
  atomics, threadgroup, ray tracing, texture arrays, 64-bit ints. [measured compile; not measured on a device]
- **Original source:** `m_Script` is empty; `m_ParsedForm` keeps ShaderLab *structure* (properties, tags, blend/
  cull/ZTest/stencil state, pass names, constant-buffer layouts, keyword names) but the program bodies exist only
  as MSL. **No ShaderLab/HLSL/CG source is recoverable** [measured]. The `Custom/…` shaders can be understood from
  MSL + parsed-form state, and are small enough to rewrite by hand in HLSL/ShaderLab (**not done**).
- AssetRipper's own docs (assetripper.com "Shader Decompilation") list decompilation platform support as
  Vulkan / DirectX / OpenGL only; **Metal is not listed**, and its GitHub maintainers describe the existing decompiler
  as "unmaintained, provided as-is" and say to "use dummy shaders if you want shaders to compile in the editor."
  [from web search results; I did not run AssetRipper]
- Consequence: you cannot get a compilable Unity `.shader` out of this build with existing tools; rebuilding
  needs either (a) hand-written HLSL/ShaderLab equivalents (Unity then generates its own iOS Metal blobs),
  or (b) **transplanting the existing Shader objects** (typetree + Metal blob) into an iOS player's data files.
  A GitHub thread on AssetRipper shows the UnityPy `obj.save_typetree()` shader-patching trick working for repackaged
  builds (reported by another user, **not reproduced here**). Since iOS also uses Metal, `platforms=[14]` and the MSL
  text already compile for iOS, (b) looks viable but must be validated: parameter tables, `m_ShaderRequirements`,
  keyword index tables, and tier/feature flags must match what the iOS player expects [inferred; not tested].

## 4. AudioClip [measured]

| Source | Clips | Bytes | Format | Load type (CompressedInMemory / DecompressOnLoad / Streaming) |
|---|---|---|---|---|
| resources.assets | 2437 | 103.0 MB (`resources.resource`) | Vorbis ×2437 | 2368 / 26 / 43 |
| Royalty | 148 | 36.2 MB | Vorbis | 135 / 0 / 13 |
| Ideology | 477 | 10.8 MB | Vorbis | 476 / 0 / 1 |
| Biotech | 1014 | 13.5 MB | Vorbis | 1013 / 1 / 0 |
| Anomaly | 1209 | 71.1 MB | Vorbis | 1192 / 5 / 12 |
| Odyssey | 885 | 34.5 MB | Vorbis | 734 / 143 / 8 |
| **Total** | **6170** | **269.2 MB** | all Vorbis | |

- Container: FSB5 (magic `FSB5` at the start of each `resources.resource` chunk), 16-bit, mostly 44.1 kHz (also
  8/11/16/22/24/32/48 kHz), 98 % mono. Longest music tracks 300–475 s, ≤5.6 MB each. Total duration ≈ 11,939 s core.
- Decoding: `clip.samples` (UnityPy → fmod_toolkit) worked on a 80-clip sample (core first 60 + last 20), 0 failures;
  produced RIFF/WAV. Other 6.1 k clips not decoded individually [partly tested].
- iOS: Unity docs (class-AudioClip page) say the available Compression Format options depend on the selected build
  target (PCM / ADPCM / Vorbis/MP3). Whether iOS 2022.3 keeps Vorbis or forces MP3/AAC, and whether the existing
  FSB5/Vorbis chunks can be reused without re-encoding, was **not tested**. Safe fallback: decode to PCM/WAV (as done
  above) and let Unity re-import with a mobile format; 269 MB of Vorbis → WAV would be several GB so re-encode.

## 5. Fonts, TextAssets, Materials

- **Font ×5** (legacy Unity `Font`): `Arial_tiny` (embedded TTF, 778 KB), `LiberationSans` (embedded TTF, 350 KB),
  `Calibri_tiny` (embedded TTF 811 KB, names Calibri+Arial), `Arial_medium` and `Arial_small` (no embedded data,
  dynamic OS font "Arial" — iOS has system Arial, probably OK [inferred]). TTF magic `00010000` confirmed.
- **TextMeshPro** assets (MonoBehaviours in resources.assets, scripts in `Unity.TextMeshPro`): 4 `TMP_FontAsset`
  (LiberationSans SDF, Fallback, russian, misc non-english; atlases Alpha8 1024², SDF), `TMP_SpriteAsset EmojiOne`,
  `TMP_StyleSheet`, `TMP_Settings`, and a `TextMeshPro` component. 11 TextMeshPro shaders (MSL present).
  UnityPy typetree reading of these MonoBehaviours failed (script type trees not in the player) — they would
  need Assembly-CSharp/TMP DLLs to deserialize [measured failure].
- **TextAsset ×16** (names, backstories 90 KB, names 2.6 MB, line-breaking lists, etc.): plain text, trivially
  portable. Most game *content* (Defs XML) is loose in `Data/Core` and DLC folders.
- **Material ×93** in resources.assets (+1 in `globalgamemanagers.assets`): reference Custom/TMP shaders (e.g. 15×
  `Custom/Rain overlay`, 8× `Custom/Fog overlay`, 6× TMP Mobile DF; 6 with unresolved shader refs). The
  `ResourceManager` container names 286 `materials/…` entries. Most RimWorld Materials are created at runtime from
  Shader + Texture via `MaterialPool`/`ShaderDatabase` [inferred from names; not read from code].
- `Sprite ×1` (`Empire`) + `GameObject`/`MeshRenderer`/`RectTransform` (a "WorldText" prefab).
- **Missing from player:** no Mesh, no AnimationClip/Controller, no Cubemap, no AudioMixer.

## 6. DLC AssetBundles [measured]

Format: `UnityFS` version 8, "5.x.x", engine `2022.3.35f1`, LZ4-type block flags. Each bundle = one CAB serialized
file + `.resS` (textures) + `.resource` (audio). Embedded SerializedFile `target_platform = 2` →
`BuildTarget.StandaloneOSX` (UnityPy enum: 2=StandaloneOSX, 9=iOS). `.manifest` files confirm
`ClassTypes: 28 (Texture2D), 83 (AudioClip)` only, `Dependencies: []`.

| Bundle | File size | Texture2D | AudioClip | Container entries |
|---|---|---|---|---|
| Royalty | 40.1 MB | 522 (63 png/459 psd sources) | 148 (135 wav/13 mp3) | 670 |
| Ideology | 21.8 MB | 1014 | 477 | 1491 |
| Biotech | 44.7 MB | 1122 | 1014 | 2136 |
| Anomaly | 81.2 MB | 991 | 1209 | 2200 |
| Odyssey | 74.1 MB | 1677 | 885 | 2562 |

Asset paths in the container are like `assets/data/royalty/textures/things/pawn/…` — original Unity-project
paths are preserved. **Textures+audio only**: no shaders, materials, scripts, scenes. They rely on Core shaders /
Materials created at runtime. Interesting: Royalty originals were `.psd`/`.png`/`.wav`/`.mp3`, which Unity
re-encoded to DXT/Vorbis; **no original lossless source is available** from the shipped bundles.

## 7. Can StandaloneOSX AssetBundles load on iOS?

**No (per Unity docs); [not tested on device].** Quotes from the pages I fetched/searched:
- docs.unity3d.com/Manual/assetbundles-platforms.html (fetched, Unity 6.6 manual): "AssetBundles are platform
  specific, meaning at runtime you can only load AssetBundles built for the target platform. This is because
  AssetBundles contain platform-specific asset formats, which leads to unexpected behavior if loaded on other
  platforms."
- docs.unity3d.com/2022.3 ScriptReference/AssetBundle (search result): "A bundle built for any of the standalone
  platforms can only be loaded on that platform, for example a bundle build on iOS is not compatible with Android.
  This is because shaders, textures and other types of data are built into platform-specific formats based on the
  BuildTarget."
- docs.unity.com 6000.7 "Organizing assets into AssetBundles": "AssetBundles can only be loaded on the specific
  platform you build them for."
Also the BCn textures inside are unsupported by iOS GPUs per the Unity texture-format table (§2). Technically the
audio FSB5 chunks and bundle structure are not what is rejected; the *docs* and the textures are. Whether the
runtime hard-rejects a bundle with a StandaloneOSX header is unverified; because the DXT/BC7 textures would not be
renderable anyway, the rebuild must re-encode regardless.
Rebuild options: build new iOS bundles in a 2022.3.35f1 editor, or hand-write bundles with UnityPy/AssetsTools.NET
with ASTC texture data and target_platform=9 (both **not tested**).

## 8. Is there a viable rebuild path?

**(a) AssetRipper-style extraction → Unity 2022.3 project → iOS build.** [not tested; Unity 2022.3.35f1 isn't
installed per]
- Textures/audio/TextAssets/fonts: straightforward; Unity will re-import to ASTC/mobile audio. Needs the original
  resource names preserved so `Resources.Load("Textures/…")` and the DLC bundle container paths still resolve
  (the `ResourceManager` container shows these are lowercase names; **Resources folder layout must reproduce them**).
- **GUID/PathID:** all serialized references inside the original files are by (FileID, PathID); AssetRipper
  invents new GUIDs. That is fine **only if** no external data (saves, mods, Defs XML) references PathIDs/GUIDs.
  RimWorld's Defs refer to texture *paths* (strings), so this looks OK [inferred, not verified]. The DLC bundles
  need `m_Container` path names reproduced as asset paths (`Assets/Data/<DLC>/Textures/…`).
- **Script references:** the only scene-bound MonoBehaviours are ~9 (Root_Entry, Root_Play, CameraDriver, etc.) +
  8 TMP behaviours in resources.assets that bind to Assembly-CSharp / Unity.TextMeshPro by MonoScript PPtr
  (ggm.assets MonoScript table 6,325 entries; assembly names recorded). Unity can attach classes from precompiled
  DLLs but the importer needs the owned `Assembly-CSharp.dll` (+ firstpass) in the project; the 2 scenes can be
  recreated by hand or by script (few fields to restore) [inferred]. TMP font assets must be re-bound to the TMP
  package version matching the game's.
- **Shaders:** see §3.3. AssetRipper cannot decompile Metal; need to hand-port ~176 small Custom shaders (+11 TMP —
  use the TMP package copies, +built-ins) **or** transplant Metal blobs [not tested].
- **Variants/strip:** the macOS build is already stripped to the variants it uses (Custom shaders have no keyword
  variants except `INSTANCING_ON`). Re-authored shaders must provide exactly the property/keyword names the game's C#
  sets (`Material.SetXxx`, `Shader.PropertyToID`) — the parsed form + MSL give the complete property list [inferred].
- Also needed: `Resources` stripping control, `link.xml`, graphics settings (`GraphicsSettings` / `QualitySettings` in
  `globalgamemanagers` need to be re-created).

**(b) Runtime loader for iOS (no Unity-project rebuild).** Write a runtime that reads Resources/bundles directly:
- Textures: pre-transcode to ASTC (offline, done with astc-encoder-py in ~minutes) and create `Texture2D` +
  `LoadRawTextureData` at runtime (Unity API accepts ASTC on iOS). 8.8 k textures + lookups by name is easy.
- Audio: pre-decode/re-encode to a mobile format (or Vorbis if supported) and load via `AudioClip.Create` / bundle.
- Shaders: **cannot** create Unity shaders at runtime from MSL. They have to exist as Shader objects in the iOS
  player/bundle (so (a) or transplant needed anyway).
- Fonts: OK (TTFs extracted; TMP assets must be rebuilt).
Net: (b) removes the AssetRipper/GUID problem for textures/audio but still needs an iOS-built carrier for shaders
and Materials.

**Recommended path [inferred]:** hybrid — a minimal Unity 2022.3.35f1 iOS project containing: Assembly-CSharp (owned),
two scenes, TMP package, **re-authored or transplanted Custom shaders**, and a build-time script that imports the
extracted textures (as ASTC) and audio at preserved paths; DLC content rebuilt as iOS AssetBundles.

## Practical blockers / risks (ranked)

1. **Shader reconstruction** (Metal MSL only; no source; AssetRipper doesn't support Metal) — hand port 176 Custom
   shaders (≈ 807 KB MSL total, tiny) or validate blob transplant. Property names/layout must match the C#.
2. **Unity 2022.3.35f1 editor not installed** (Unity Hub only has 6000.6) per; any rebuild needs it (version
   match matters for the shader blob format `202012090` and serialization).
3. **Texture quality/memory:** BCn→ASTC double lossy; 332 MB (6x6) resident; need per-class block-size choices.
4. **Resources path / container fidelity:** 6,249 `Resources` names and DLC bundle container keys.
5. **Script/MonoBehaviour binding** for the 2 scenes + TMP; small but must be rebuilt by hand.
6. **Audio:** iOS compression format choice, 269 MB, memory with DecompressOnLoad clips (Odyssey 143).
7. Not an issue: Textures/audio/TextAssets/fonts are all openly extractable (no encryption, standard Unity formats).

## Not tested / open

- Running AssetRipper, importing into Unity, building for iOS, loading anything on a device.
- Shader transplant into an iOS player; runtime MSL compile on-device (source-text MSL compiled via Metal at load).
- Visual quality of ASTC re-encode; compute shaders `Mipmapper`/`EncodeBCn` usage.
- Whether the macOS `GraphicsSettings`/`QualitySettings` tiers/shader-requirement flags (`m_ShaderRequirements`) are
  compatible with iOS device families.
- Whether 8 GB-class iPhones can hold 332 MB textures + game state under jetsam limits.

## Reproduction (temp dir only)

Scripts: `hist.py` (histograms), `tex.py`, `dec.py`/`dec2.py` (decode+ASTC size estimates), `shaders2.py` (blob walk
via `m_PlayerSubPrograms`), `mc.sh` (iphoneos metal compile), `aud.py`, in
`$RW_WORK/rw-assets/`.
