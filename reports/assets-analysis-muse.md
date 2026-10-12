# RimWorld macOS assets — read-only analysis for Track B (IL2CPP iOS rehost)

Game: `<repo>/RimWorldMac-nosteam.app` (never modified; all reads direct from bundle).
Tools run from `$RW_WORK/rw-assets-muse/` (venv: UnityPy 1.25.4, lz4, texture2ddecoder, fmod_toolkit).
Each finding is labeled **measured** / **inferred** / **not tested**.
Related brief claimed `resources.resource` = 98 MB; on disk it is 103,021,664 B (98.2 MiB) — same file, rounding.

## 0. Files surveyed (measured)

| File | Size | Objects (UnityPy) |
|---|---|---|
| `Contents/Resources/Data/resources.assets` | 7,484,600 | 6241 |
| `Contents/Resources/Data/resources.assets.resS` (texture stream) | 254,078,496 | — (raw blobs) |
| `Contents/Resources/Data/resources.resource` (audio/binary stream) | 103,021,664 | — (raw blobs) |
| `globalgamemanagers` / `.assets` / `.assets.resS` | 738,732 / 856,600 / 2,796,240 | 18 / 6330 / — |
| `sharedassets0.assets` / `sharedassets1.assets` | 289 / 13,684 | 1 / 4 |
| `level0` / `level1` | 1,776 / 3,496 | 12 / 23 |
| `Data/Royalty/AssetBundles/resources_royalty` | 40,144,397 | 671 |
| `Data/Ideology/AssetBundles/resources_ideology` | 21,783,193 | 1492 |
| `Data/Biotech/AssetBundles/resources_biotech` | 44,658,377 | 2137 |
| `Data/Anomaly/AssetBundles/resources_anomaly` | 81,202,807 | 2201 |
| `Data/Odyssey/AssetBundles/resources_odyssey` | 74,087,016 | 2563 |

Bundle headers (measured, xxd + UnityPy): magic `UnityFS`, version 8, `version_engine = 2022.3.35f1`.
Serialized-file headers (measured): `version=22, UnityVersion 2022.3f1, target_platform = StandaloneOSX (2), little-endian` for
`resources.assets`, `globalgamemanagers`, `globalgamemanagers.assets`, `sharedassets{0,1}`, `level{0,1}`.
Bundle-inner CAB platform field was not read (not tested); base-game files are StandaloneOSX.

## 1. Object-type histogram per file (measured)

`resources.assets` (6241): Texture2D 3469, AudioClip 2437, Shader 207, Material 93, TextAsset 16,
MonoBehaviour 8, Font 5, ComputeShader 2, GameObject 1, Sprite 1, MeshRenderer 1, RectTransform 1, **Mesh 0**.

`globalgamemanagers` (18): AudioManager, BuildSettings, DelayedCallManager, GraphicsSettings, InputManager,
MonoManager, NavMeshProjectSettings, Physics2DSettings, PhysicsManager, PlayerSettings, QualitySettings,
ResourceManager, RuntimeInitializeOnLoadManager, ScriptMapper, StreamingManager, TagManager, TimeManager, VFXManager (1 each).

`globalgamemanagers.assets` (6330): **MonoScript 6325**, Material 1 (`Sprites-Default`), Shader 1, Sprite 1, Texture2D 1, PreloadData 1.
Sampled MonoScripts bind `RimWorld.*`/`Verse.*` classes (ThingDef, Root, TaleFactory, CompAbilityEffect_*, WorkGiver_*, …)
plus Unity engine scripts — i.e. the script-link table for Assembly-CSharp (measured, first 15 reads).

`sharedassets1.assets` (4): PreloadData 1 + 3 shaders, all `Hidden/ColorCorrection*` (measured).
`level0` (12): Camera, AudioListener, Lighting/Lightmap/Render/NavMesh settings, 2 GameObjects, 2 Transforms, 2 MonoBehaviours.
`level1` (23): same + AudioReverbZone, 5 GameObjects/Transforms, 7 MonoBehaviours.

DLC bundles (each: 1× AssetBundle manifest object + only art/audio, measured):
Royalty 522 tex / 148 audio; Ideology 1014 / 477; Biotech 1122 / 1014; Anomaly 991 / 1209; Odyssey 1677 / 885.
**No shaders, materials, prefabs, or MonoBehaviours in any DLC bundle** (measured) — DLC code ships in Assembly-CSharp,
DLC rendering reuses the 207 base-game shaders.

Total across all files (measured): **8795 Texture2D, 6170 AudioClip, 211 Shader, 94 Material, 5 Font, 16 TextAsset, 0 Mesh.**

## 2. Texture2D (measured unless noted)

Format enum verified against UnityPy (`12=DXT5, 10=DXT1, 25=BC7, 4=RGBA32, 3=RGB24, 1=Alpha8`):

| Set | n | DXT5 | DXT1 | BC7 | RGBA32 | RGB24 | Alpha8 |
|---|---|---|---|---|---|---|---|
| base | 3469 | 3005 | 229 | 10 | 159 | 62 | 4 |
| royalty | 522 | 437 | 81 | 4 | 0 | 0 | 0 |
| ideology | 1014 | 907 | 59 | 7 | 34 | 7 | 0 |
| biotech | 1122 | 926 | 108 | 0 | 77 | 11 | 0 |
| anomaly | 991 | 918 | 41 | 0 | 25 | 7 | 0 |
| odyssey | 1677 | 1520 | 126 | 0 | 30 | 1 | 0 |
| **total** | **8795** | **7713 (~88%)** | 644 | 21 | 325 | 88 | 4 |

- **Zero ASTC / ETC / ETC2 / PVRTC anywhere** (measured). iOS builds need ASTC (or ETC2/PVRTC fallback) —
  every texture must be recompressed; none of the shipped bytes are directly usable as iOS GPU textures (inferred consequence).
- Storage: 8791/8795 textures are externally streamed, not inline (measured: base 3465 ext via `resources.assets.resS`;
  all DLC texture bytes inside the bundle archive as CAB `.resS` sections, e.g.
  `archive:/CAB-ed76…/CAB-ed76….resS`). Only 4 base + 3 anomaly textures have inline `image_data` (277 KB + 44 KB).
- Mipmaps: full chains on the large majority (base mipcount histogram: 1:541, 7:825, 8:1450, 9:487, 10:91, 11:44;
  DLC similar; mipcount 8 ≈ 128px textures). `m_IsReadable=False` on all but 7 (measured).
- Dimensions: avg ≈ 150–200 px; dominant sizes 128×128 (then 64, 256, 512). Largest: `BGPlanet` 4096×2560 BC7 (base),
  `PollutionFloorSmooth` / `AnomalyEndGameFloorCracks` / `AnticraftBeam_west` 2048×2048 DXT5; menu BGs up to 4096×2304 (measured).
- Extractable/decodable: **yes** (measured) — UnityPy decoded 6/6 base + 60/60 Odyssey samples to RGBA PIL images
  (DDS path: DXT5, RGBA32, RGB24, BC7 all decode; sample pixels sane, e.g. `Dessicated_HermitCrabC_south` → (115,77,66,13)).
  No failures observed in the tested samples (broader 8795-file decode not tested).

## 3. Shaders (measured unless noted)

- Counts: 207 in `resources.assets` (measured; orchestrator-confirmed, 191 `Custom/`-named) + 1 in
  `globalgamemanagers.assets` + 3 `Hidden/ColorCorrection*` in `sharedassets1` = **211 total**;
  192 unique names in `resources.assets` (207 objects, some duplicated, e.g. `Custom/Cutout` ×2).
- Names: **176 `Custom/…`** (Cutout/CutoutComplex/Hair/Skin family, ~90 `Mote…` variants, ~10 `Gravship…`, Terrain water,
  Fog of war, Darkness, Edge shadow, Heat diffusion, Fish Shadow, Vacuum/Oxygen overlays, etc. — full list recoverable from
  `m_ParsedForm.m_Name`; largest decompressed: `Custom/Vacuum overlay particles` 13 KB) vs **16 non-custom**:
  `Standard`, `Legacy Shaders/VertexLit`, `Unlit/Texture`, `Unlit/MetaOverlayDesaturated`, `GrayscaleGUITexture`,
  10× `TextMeshPro/…`, plus `Hidden/ColorCorrection*` in sharedassets1.
- **KEY RESULT — compiled API: Metal only.** Every one of the 207 `resources.assets` shaders has `platforms == [14]`
  (`kShaderCompPlatformMetal`) (measured; verified by orchestrator: 207/207, 191 `Custom/`-named). No GLCore/Vulkan/D3D11
  subprograms exist in the file (measured).
- **Form: MSL source text with a binary header, not pure binary.** All 207 LZ4 blobs decompress (measured; orchestrator
  re-ran full-corpus: 207/207, 3.33 MB total, 1616 `xlatMtlMain` entry points: mostly 4 per shader, `Standard` alone has
  488). Each blob starts with a small binary subprogram table (offsets/sizes), followed by readable Metal Shading Language
  (`#include <metal_stdlib>`, `metal_texture`, `stage_in`, `color()` attachments). Example (`Custom/BlitExact`, 2400 B):
  trivial vertex/fragment pair sampling `_MainTex`. `Standard` is the outlier at 1.7 MB decompressed (many keyword
  variants); next largest are TextMeshPro Distance Field variants (25–240 KB).
- **No original ShaderLab source is recoverable.** Zero of 207 blobs contain any of `Shader "`, `SubShader`, `CGPROGRAM`,
  `HLSLPROGRAM`, `GLSLPROGRAM`, `Properties`, `Fallback` markers (measured). Only the `SerializedShader` parsed form survives:
  shader name, PropInfo, SubShader/Pass topology, 44 distinct keywords (all 207 carry the 4 stereo keywords;
  FOG_*/INSTANCING_ON/Standard PBR keywords where expected), fallback names (measured).
- Consequence (inferred): the MSL gives exact per-variant algorithms, but an iOS Unity project cannot ingest compiled MSL —
  all 191 `Custom/` shaders must be **rewritten as ShaderLab/HLSL from scratch** (MSL as reference), then compiled for
  iOS Metal by the 2022.3.35f1 editor. The 16 non-custom shaders mostly exist in a stock 2022.3 iOS player already
  (inferred; TextMeshPro/Standard/VertexLit/Unlit ship with the engine).

## 4. AudioClip (measured unless noted)

- Counts: base 2437 + royalty 148 + ideology 477 + biotech 1014 + anomaly 1209 + odyssey 885 = **6170 clips** (measured histogram).
- Compression: **100 % Vorbis** (`m_CompressionFormat == 1` on all items inspected; 200-per-file cap in the detail dump,
  histogram counts are full) (measured).
- Load type (`m_LoadType`, enum order DecompressOnLoad=0 / CompressedInMemory=1 / Streaming=2 — mapping inferred from Unity docs):
  base ≈ 2368 CompressedInMemory / 43 Streaming / 26 DecompressOnLoad; DLC mostly CompressedInMemory with a few Streaming
  (royalty 13, odyssey 2, anomaly 1) and a few DecompressOnLoad (odyssey 27). Sample rates 11–44.1 kHz, mono (measured on samples).
- Storage/size: base audio bytes live in `resources.resource` (103 MB file, inferred to be predominantly audio — its exact
  clip map was not parsed); DLC audio bytes are inline in the bundles (Odyssey: 885/885 clips returned sample data via
  UnityPy; export path yields `.wav`, verified key listing on one clip) (measured). Total audio payload ≈ 103 MB base + a
  share of the ≈259 MB DLC bundles (inferred; exact per-clip byte accounting not tested).
- iOS implication (inferred): Vorbis decodes on iOS Unity players, so runtime playback is the least-risky asset class;
  only the container/bundle problem (§7) stands in the way.

## 5. Fonts, TextAssets, materials (measured)

- Fonts (5): `Arial_medium`, `Arial_tiny`, `Arial_small`, `LiberationSans`, `Calibri_tiny` + a `LiberationSans SDF Atlas`
  512×512 RGBA32 texture (one of the 4 readable/inline base textures). TMP bitmap/distance-field shaders present (§3).
- TextAssets (16, base): name/backstory lists (`First_Male/Female`, `Nick_*`, `Last`, `names`, `backstories`),
  `russian/misc non-english characters`, `LineBreaking Leading/Following Characters`, `PerformanceTestRun{Info,Settings}`,
  `Rare` (measured names; contents not dumped).
- Materials (93 base + 1 `Sprites-Default`): named game materials (`Gravship*`, `VacuumOverlay*`, `FogOfWar`, `Darkness`,
  `IndoorMask*`, `Sand`, `SunShadow*`, …) referencing shaders by PathID (measured; property blocks not dumped).
- MonoBehaviours: 8 in `resources.assets` (+2 level0, +7 level1) — UnityPy raised `ValueError` reading their `m_Script`
  pointers (measured failure; upgrade/downgrade path or typetree needed — a small tooling gap, not a content gap).
- Meshes: **zero** Mesh objects in any surveyed file (measured) — consistent with RimWorld's sprite/immediate-mode rendering.
- ComputeShaders (2, base): **`Mipmapper` and `EncodeBCn`** — Unity's built-in texture-pipeline kernels, not game code (measured).

## 6. DLC AssetBundles (measured unless noted)

- Format: `UnityFS` v8, engine `2022.3.35f1`, LZMA/chunked archive (`0x43` flags byte observed; recompression behavior not tested).
  Each bundle holds one `AssetBundle` object + exactly two asset classes: Texture2D + AudioClip (pure art/audio packs).
  Asset source paths in `.manifest` (`Assets/Data/<DLC>/Textures/…png|.psd`, `…/Sounds/…wav`) confirm originals were loose
  PNG/PSD/WAV at Ludeon build time — sources are not shipped (measured manifest listings).
- Bundle-inner build-target field was not extracted (not tested); all base-game serialized files read StandaloneOSX.
- Dedup note (measured): identical names appear in both base and DLC (e.g. `Sand` 1024×1024 twice in base) — re-import must
  handle collisions.

## 7. Can StandaloneOSX AssetBundles load on iOS? (docs — quoted, not device-tested)

Unity's docs state the rule explicitly (fetched Oct 2026, still applicable to 2022.3-era bundles):
- Legacy `BuildPipeline.BuildAssetBundle` scripting reference (4.x/5.x docs, still cited in current forum answers):
  *"asset bundles built for standalone targets **cannot be loaded by applications built for mobile platforms and vice versa**.
  Furthermore, bundles are not compatible between iOS and Android platforms."*
- Unity Blog "Asset Bundles tips and pitfalls" (Apr 2024): *"Asset Bundles do **not generally offer cross-platform support**.
  While in the Editor, you will be able to load bundles from another target platform, **however on-device this will fail**…
  data might be optimized or compressed in ways that only work for the target platform."*
- Unity staff forum answer (to "Do macOS and Windows need different asset bundles?"):
  *"bundles built for standalone platforms are **not compatible** with those built for mobiles… Asset Bundles contain
  platform specific serialized data."* Failure mode on device is a hard load error
  ("created for another build target that is not compatible with this platform").
- Status: **documented rule, not re-verified on device here** (no 2022.3.35f1 editor installed — Hub has only 6000.6.0f1;
  target iOS devices offline). Practical upshot (inferred): the five `resources_<dlc>` bundles **cannot be reused as-is**;
  art/audio must be re-bundled (or side-loaded) under the iOS build target.

## 8. Rebuild paths (inferred — engineering judgment on top of the measurements above)

**(a) AssetRipper/UnityPy extraction → Unity 2022.3.35f1 project → iOS build.**
- Textures: mechanical (measured decodable; script the 8795 → PNG → ASTC reimport). Mip chains re-derivable (measured counts).
- Audio: mechanical (Vorbis → wav via UnityPy/fmod; reimport) (measured exportable).
- Fonts/TextAssets/Materials: small counts; materials need shader-name remapping to rewritten shaders.
- Shaders: **the hard blocker.** 191 `Custom/` shaders need hand-rewritten ShaderLab (MSL reference exists, measured;
  orchestrator verified: 207/207 blobs decompress, Metal-only, 1616 entry points total).
  Simple blit/cutout ones are days of work; screen-space effects (Fog of war, Darkness, Edge shadow, Heat diffusion,
  Indoor mask, Gravship distortion stack) need validation against the running game.
- GUIDs/PathIDs: extraction tools regenerate IDs; all internal references must be remapped consistently in one pass.
  MonoBehaviour `ValueError` reads (§5) must be fixed first (typetree/upgrade path) or the 17 component links are lost.
- MonoBehaviours bind `Verse.*`/`RimWorld.*` in Assembly-CSharp — the iOS project must compile the **same source/assembly**
  with identical class/field names or every script reference breaks (not tested; no source access evaluated here).
- Net: viable but shader + script-binding work dominates; textures/audio are the easy part.

**(b) Runtime loader (custom parser feeding an iOS player at runtime).**
- Blocked at three independent layers (inferred): (1) StandaloneOSX bundle/container rejection (§7) forces a custom reader
  for UnityFS + serialized files + LZ4 + DXT5/BC7 CPU decode + ASTC re-encode or RGBA32 upload (memory: 254 MB resS as
  RGBA32 ≈ 4× GPU cost — too big; recompression offline is mandatory); (2) the Metal MSL blobs are macOS-baked
  (platform 14 covers both macOS and iOS Metal in 2022.3, but Unity selects/uploads per build target — reuse not tested and
  undocumented); (3) script-object binding still requires Assembly-CSharp parity per (a).
- Net: strictly harder than (a); no shortcut around the shader rewrite or the script binding.

## Verdict (inferred)

Textures: **feasible, mechanical** — 8795 DXT5/DXT1/BC7/RGBA32 textures decode cleanly today; recompress to ASTC in a
2022.3.35f1 iOS project. Shaders: **the critical path** — Metal-only compiled MSL with zero ShaderLab source means
~191 custom shaders must be rewritten by hand (orchestrator-verified: 207/207 blobs, 1616 entry points); nothing
off-the-shelf (AssetRipper included) recovers them. Audio/fonts are
non-issues. DLC bundles cannot load on iOS per Unity's documented platform rule — rebuild under the iOS target.
Biggest unknowns: MonoBehaviour link repair, Assembly-CSharp script parity, and per-shader visual validation.
