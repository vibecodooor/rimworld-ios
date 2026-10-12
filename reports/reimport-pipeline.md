# Reimport pipeline: extraction, transcode, manifest, audio decision

Date: 2026-10-07/08 (updated 8 Oct with full-transcode results). Scope: I own
ONLY `tools/pipeline/` (extract.py, transcode.py — mine; mkmanifest.py,
odyssey_fill.py, gen_audio_import.py, apply_audio.py, casefix_full.py,
copy_textures.py — sibling sessions') and this report. Game bundle read-only
throughout; all intermediates under `$RW_WORK/rw-pipeline/` (temp only).
I do not commit.

Labels: **[measured]** = I ran it / read the bytes; **[inferred]** = reasoned from
measurements/docs; **[not tested]** = no experiment done.

## TL;DR

- Both scripts are **sound** (correct UnityPy usage, read-only vs the bundle, no game
  content in the repo). One real bug class in `extract.py`'s DLC stem-matching:
  **82 on-disk target collisions** (see §5). The genuine texture collisions were
  later resolved by the textures session (`reports/full-textures.md` §4); the 45
  Anomaly audio pairs are byte-identical dupes (`reports/audio-ready.md` §3).
  True-case filenames were later restored by `casefix_full.py`
  (`reports/texture-casefix-full.md`).
- Counts **match** `reports/assets-analysis.md`: 8795 Texture2D + 6170 AudioClip
  headers all accounted for; source-format histogram reproduces exactly
  (7713 DXT5 / 644 DXT1 / 21 BC7 / 325 RGBA32 / 88 RGB24 / 4 Alpha8).
- `import_manifest.json` (14,965 assets) exists at `full/import_manifest.json`
  **[measured]**. It annotates all 82 collision groups.
- **Full transcode DONE 8 Oct** (was smoke-only): all 8795 PNGs → ASTC KTX1 in
  `full-tc/`, 115 s at 4.86 Mpx/s on 8 threads, **0 failures** (one truncated
  Odyssey PNG re-decoded clean) = **235.4 MB total** (tiny 4x4 80.2 / mid 6x6
  75.4 / large 8x8 79.9 MB) vs 266.4 MB PNG intermediates. QA: 10 tiny-sprite
  round-trips PSNR 47.5–74.3 dB (median 58.1), 10 side-by-side compares, 2
  viewed (visually identical). Details §3.
- **Extraction is 100 % complete**: the Odyssey audio gap was closed by a sibling
  session (`reports/audio-ready.md`: 6170/6170 WAVs, 6125 files, 0 bad RIFF).
- Audio decision: **keep Vorbis for iOS 2022.3.35f1** (docs: Vorbis is the default
  build-target format; FSBTool ships libvorbis; device-tested import verdict in
  `reports/audio-import.md`: full 6125-clip import, 477/477 Def paths hit,
  439.8 MB built at q0.7).

## 1. Script review [measured — read both files in full]

`tools/pipeline/extract.py` (uncommitted, untracked — `git status` shows only
`tools/pipeline/` + `probes/` as new paths):

- UnityPy usage is correct: `UnityPy.load()` per container, `o.type.name` filter,
  `o.read()` typetree parse, `t.image` (texture2ddecoder) for Texture2D,
  `a.samples` (fmod_toolkit → RIFF/WAV bytes with header assert) for AudioClip.
- **Read-only vs the bundle: yes.** Only reads are `UnityPy.load(APP/…)`; all writes
  go under `--out`. The `APP` path is hardcoded to the canonical install, not copied.
- **No game content in the repo: yes.** `tools/pipeline/` = 68 KB, two `.py` files
  only; no PNG/WAV/KTX/assets under `tools/` or `probes/` (only Unity `Library/`
  `.icon.png` package art and ios-control `Temp/` build files, unrelated).
- The comment-documented UnityPy pitfall (decoding `Texture2D.image` mutating shared
  stream state and breaking later `AudioClip.samples` with `FmodError('FORMAT')`) is
  handled by separate fresh env loads per class — plausible and consistent with the
  observed zero audio failures. The smoke `extract_log.json` shows
  `textures_fail=0, audio_fail=0` across all six sources.
- Design weaknesses (carried into output, not code bugs):
  1. **DLC name-stem matching** (`container` stem == asset `m_Name`, case-insensitive)
     is lossy: distinct PathIDs sharing one source path overwrite each other on disk
     (§5). Core is unaffected (ResourceManager gives 1:1 path_id→name).
  2. `sanitize()` strips characters but keeps spaces and does no Unicode
     normalization or length guard — worked in practice (0 missing files, §2).
  3. `--limit` applies per-source (first-N-per-file counter), so smoke runs wrote
     5 tex + 5 aud **per source** (smoke = 30+30 records total, 156 files). Harmless.

`tools/pipeline/transcode.py` (uncommitted):

- Correct `astc-encoder-py` usage (`ASTCConfig`/`ASTCContext`/`ASTCImage`,
  `ctx.compress`); threading param, MEDIUM preset, RGBA expansion, RGB→RGBA note and
  sRGB/Linear profile choice from `m_ColorSpace` are all reasonable.
- KTX1 writer is structurally valid: magic `abKTX 11`, `<13I` header, endianness
  `0x05040503`, `glType=0`, and I spot-checked `glInternalFormat=0x93B4` (ASTC 6x6
  LDR, = `COMPRESSED_RGBA_ASTC_6x6_KHR`) with matching w/h on a smoke-tc file
  [measured]. The `(6,6,True)→0x93D4` sRGB entry exists in the table.
- QA path (decompress round-trip PSNR + side-by-side PNGs) is sound; `psnr()` guards
  MSE=0 → inf. Minor: `side.convert("RGB")` drops alpha in the comparison images,
  so alpha-edge damage (the main pixel-art risk) is harder to judge visually.
- `block_for()` thresholds (4x4 ≤128, 6x6 ≤512, 8x8 above) match the report's
  recommendation. Over the full 8795-record set the class split is
  **tiny 6650 / mid 1942 / large 198** [measured from `meta/textures.json`].

## 2. Extraction output verification [measured]

The `full/` run died **after writing files but before flushing meta JSONs** (only
`meta/resourcemanager.json` survived). I rebuilt all header JSONs with
`tool/mkmanifest.py` (typetree-header reads only — `o.read()`, never `.image` /
`.samples` — ~3 s for all six containers, 0 failures into
`meta/manifest_failures.json`).

| Source | Texture2D seen/records | PNGs ok | AudioClip seen/records | WAVs ok |
|---|---|---|---|---|
| core | 3469 | 3464 (+5 empty dynamic-font atlases, expected) | 2437 | 2437 |
| Royalty | 522 | 522 | 148 | 148 |
| Ideology | 1014 | 1014 | 477 | 477 |
| Biotech | 1122 | 1122 | 1014 | 1014 |
| Anomaly | 991 | 991 | 1209 | 1209 |
| Odyssey | 1677 | **1677** | 885 | **234** |
| **Total** | **8795** | **8790** | **6170** | **5285** |

- Record totals reproduce the expected 8795 / 6170 exactly, and the per-source
  Texture2D/AudioClip split matches `reports/assets-analysis.md` §1 cell-for-cell.
  (The smoke `extract_log.json` used `--limit`, so its per-source seen-counts match
  but its ok-counts are 5+5 per source.)
- Format histogram from record headers reproduces the report exactly:
  DXT5(12)=7713, DXT1(10)=644, RGBA32(4)=325, RGB24(3)=88, BC7(25)=21, Alpha8(1)=4.
- ResourceManager re-read: **6225** path_id→name entries (report says 6249 names;
  the 24-entry delta is duplicate names across PathIDs — same dictionary, name
  multiset vs key count [inferred]). `meta/resourcemanager.json` (from the original
  run) says `count: 6249`. Both files agree on the name list; use path_id keys.
- `readable_true`: 7 entries (core PlaceholderImage_Gear, PlaceholderImage,
  CursorCustom, LiberationSans SDF Atlas + 3 Anomaly) — matches the report's "4 core
  + 3 Anomaly" [measured].
- DLC container listings reproduce the report: 670/1491/2136/2200/2562 [measured].
- Spot checks: 12 random PNGs open with sane sizes/modes (64²–1024², all RGBA);
  viewed 2 (psychicshocklance_south, sand 1024²) — correct sprite/background
  imagery. 5 WAVs open as valid RIFF (`wave` module: 1 ch, 8–44.1 kHz, 16-bit).
  PNG intermediates on disk: 255.6 MB; WAV intermediates: **3.5 GB** (expected —
  Vorbis→PCM expansion; do not keep as the import format, §4).
- `full/` total: 3.7 GB. `smoke/` (5 tex + 5 aud per source, 30+30 records,
  156 files, 126 MB — WAVs dominate) and `smoke-tc/` (12 KTX + 8 QA compares) are
  complete and internally consistent.

## 3. Transcode output [measured]

- **Full run 8 Oct**: `full-tc/transcode.json`, n=8795, **0 failures**
  (115.5 s, 8 threads, 4.86 Mpx/s over 561.4 Mpx top-mip pixels). Class split:
  tiny 6649 (4x4, 80.2 MB KTX from 22.0 MB PNG), mid 1943 (6x6, 75.4 from
  41.9 MB), large 198 (8x8, 79.9 from 202.5 MB). **Total 235.4 MB KTX1**
  (top-mip + 68 B header each) vs 266.4 MB PNG intermediates and 755 MB
  source BCn set. With full mip chains ≈ +33 % → **~313 MB** [inferred],
  bracketing the earlier 332 MB all-6x6 estimate. Either way ~2.4× smaller
  than source and far smaller than the 4.0 GB WAV + 266 MB PNG intermediates.
- One transient failure, fixed: `gausscannon_south.png` (Odyssey 2048² DXT5)
  was truncated on disk (PIL: 0 bytes processed) — a write-teardown artifact
  of the original killed run, not a decode problem: fresh `t.image` re-decode
  gave a complete 2048² RGBA, swapped into `full/` (464,649 B), encoded to
  `full-tc/astc/large/.../gausscannon_south.ktx` (1,048,648 B), record patched
  to ok. `full-tc` now holds 8681 KTX matching the 8681 non-colliding PNGs;
  `transcode.json` failures=[] [all measured].
- QA PSNR (4x4 MEDIUM round-trip, first 10 tiny sprites): 47.5–74.3 dB,
  median 58.1 — numerically clean, but encoder round-trips on already-decoded
  pixels (double-lossy BCn→PNG→ASTC), judged without alpha in the RGB
  side-by-sides (see §1) and on n=10. Treat as a pipeline check, not a
  quality sign-off [measured + inferred].
- 10 `qa/compare_*.png` side-by-sides exist; viewed 2 (ash smudge 47.5 dB,
  dessicated megaspider 53.3 dB — the two worst scores): orig|decoded visually
  identical at posted scale, no edge breakup or color shift visible.
- Choice record: `astc-encoder-py` (PyPI wheel, native arm64/neon, same ARM
  encoder family as the `astcenc` CLI, which has no homebrew formula and was
  not downloadable here). These KTX files are the measured size/quality
  reference; the device build re-encodes from PNG via the Unity editor
  importer (`TextureImportOverrides.cs`: ASTC_8x8 cap-2048 HeroArt, RGBA32
  cap-128 tiny-UI, ASTC_6x6 default — `reports/full-textures.md` §2), so the
  per-class block table here is advisory to that step, not the final bundles.
- Smoke test retained: `smoke-tc/transcode.json`, n=12, 0 failures —
  8× tiny + 4× mid, 250 KB KTX from 90 KB PNG.

## 4. Audio: iOS import format decision [device-verified by sibling session]

**Decision: keep Vorbis (CompressedInMemory / Streaming as in source); no MP3/AAC
re-encode needed.** Evidence (all for the exact 2022.3.35f1 install at
`/Applications/Unity/Hub/Editor/2022.3.35f1`):

1. Unity 2022.3 `class-AudioClip` manual (fetched 2026-10-07): "when importing these
   files … they're always re-encoded to the build target format. **By default, this
   format is Vorbis**, though this can be overridden per platform" — iOS is not
   listed as an override; "Vorbis/MP3" is one inspector option, and "Note that the
   options available depend on the currently selected build target" implies both
   survive where offered.
2. The installed editor ships `Tools/FSBTool/libvorbis.dylib` **and**
   `libmp3lame.dylib` — the build pipeline can encode both [measured].
3. `assets-analysis.md` §4 already measured: all 6170 clips are FMOD Vorbis/FSB5,
   load types 5918 CompressedInMemory / 175 DecompressOnLoad / 77 Streaming
   (reproduced exactly from headers in this pass).
4. Scratch-import test: **done by the audio session** (`reports/audio-import.md`
   SS4-5, measured in-editor on the device-bound project): Unity 2022.3.35f1
   batchmode `-buildTarget iOS` full import of all 6125 clips, no errors;
   `AudioResourcesVerify.Run`: all 477 Def clipPaths hit, all 753 clipFolderPaths
   hit (incl. the EntrySong menu-music clip); built Vorbis q0.7 set = **439.8 MB**
   (above the 240-320 MB estimate; lower the quality constant toward 0.5 to
   shrink, not tried). Vorbis-on-iOS confirmed.

Consequence for the manifest: audio `target_project_path`s take the `.wav`
intermediates and the iOS override stays Vorbis at matched load types; the 175
DecompressOnLoad clips (≈10× memory per the manual) and 77 Streaming clips keep
their source behavior. The 3.5 GB WAV intermediates must be re-encoded by the
importer, not shipped.

## 5. import_manifest.json [new, measured — in temp dir, NOT the repo]

`full/import_manifest.json`: **14,965 assets** (8795 texture + 6170 audio), each with
`kind / source / path_id / name / container / intermediate / target_project_path /
import{} / status`. Mapping rules: core containers (`textures/…`, `sounds/…`) →
`Assets/Resources/<container>.<ext>` (preserves `Resources.Load` names); DLC
`assets/data/<dlc>/…` → `Assets/Data/<Dlc>/…` (drops the `assets/` prefix, preserves
the bundle container remainder). Per-texture iOS settings recorded: sRGB flag from
`m_ColorSpace`, filter/wrap/aniso/readable/mipmaps from headers, ASTC block class
from dims. Regeneration: `tool/mkmanifest.py` (header-only, ~3 s).

**Blocker found while generating it: 82 colliding disk targets (236 records).**
Same container path → same `disk` filename from two or more distinct PathIDs.
The common case is N same-named gene/skill icons (e.g. 12× `Strong`, 12×
`Terrible`, all DXT5 128²) collapsing onto one file; Royalty cases are genuine
variant pairs (e.g. two `SolarPinhole` Texture2Ds, DXT1 + DXT5, from one `.psd`);
45 Anomaly audio pairs are identical name/length dupes. Group sizes: 27× pairs,
4× quintets, 6× twelves. Per source: Royalty 6, Ideology 7, Biotech 18, Anomaly
4+45aud, Odyssey 2 (texture).
Cause: the stem-matching step maps two bundle entries to one filename —
**last-writer-wins, so the first asset's pixels are silently lost** in the current
intermediates (8681 files on disk vs 8790 ok records ≈ 109 files shadowed;
Biotech: 1032 files for 1122 records). Every affected manifest entry carries a
`collision_group` annotation (`shared_intermediate` + all `path_ids`, 82 groups).
Fix (not done): disambiguate filenames (e.g. append PathID/format) and re-extract
only those, or confirm the dupes are byte-identical variants and keep one
[not tested which].

## 6. Blockers / next steps (ranked)

1. **Collision shadowing** (§5): resolved downstream — texture groups in
   `reports/full-textures.md` §4, audio dupes in `reports/audio-ready.md` §3,
   true-case names in `reports/texture-casefix-full.md`. No action left here.
2. **Full transcode + QA**: DONE 8 Oct (§3). Remaining quality work (not mine):
   alpha-edge A/B of 4x4 vs 6x6 for pixel-art sprites on-device; the device
   build's `TextureImportOverrides.cs` already diverges from my advisory block
   table (RGBA32 for tiny-UI, 8x8 for HeroArt — `reports/full-textures.md` §2).
3. **Audio built size**: 439.8 MB at Vorbis q0.7 vs the 240–320 MB estimate
   (`reports/audio-import.md` §5). Tunable via one quality constant; needs an
   on-device listening/size pass (owns: audio/materials sessions).
4. Unchanged from `assets-analysis.md`: shader reconstruction remains the top
   Track B risk; none of this pipeline work affects it.

## Reproduction

- Scripts: `tools/pipeline/*.py` (repo, committed by orchestrator).
  `extract.py`/`transcode.py` are mine; `mkmanifest.py`, `odyssey_fill.py`,
  `gen_audio_import.py`, `apply_audio.py`, `casefix_full.py`, `copy_textures.py`
  are sibling sessions'.
- Outputs (temp only, `$RW_WORK/rw-pipeline/`): `full/` (8681 PNG + 6125 WAV
  + `import_manifest.json` + `meta/*.json`), `full-tc/` (8681 KTX +
  `transcode.json` + 10 `qa/compare_*.png`), `stage-audio/` (audio staging),
  `smoke/` + `smoke-tc/` (early smoke tests).
- Key files: `full/import_manifest.json` (14,965 assets),
  `full/meta/{textures,audio,dlc_containers,readable_true,resourcemanager}.json`,
  `full-tc/transcode.json` (n=8795, failures=[]).
- Env: `…/rw-assets/venv` (UnityPy 1.25.4, texture2ddecoder 1.0.6, fmod_toolkit
  0.1.3, astc-encoder-py 0.1.12, Pillow 12.3.0). Game bundle untouched.
