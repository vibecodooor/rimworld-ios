# Audio ready for iOS import (WAV completion + Vorbis import spec + staging)

Date: 2026-10-07. Scope: I own ONLY `tools/pipeline/odyssey_fill.py`,
`tools/pipeline/gen_audio_import.py` (both committed to the repo by the
orchestrator, not by me — I do not commit) and this report. Game bundle
read-only throughout. All extraction/staging under
`…/rw-pipeline/` (temp only, not the repo, not `probes/`). Unity import NOT
run (probe build belongs to the materials session).

Labels: **[measured]** = I ran it / read the bytes; **[inferred]** = reasoned
from measurements/docs; **[not tested]** = no experiment done.

## 1. WAV completion [measured]

- `tools/pipeline/odyssey_fill.py` (skip-if-present, same `sanitize()` /
  stem-match / `dlc/Odyssey/...` layout as `extract.py`) re-ran to completion:
  **TEX new=0 skipped=1677 fail=0; AUD new=651 skipped=234 fail=0.**
- `full/meta/{audio,textures}.json` + `import_manifest.json` regenerated via
  `tool/mkmanifest.py`: **audio 6170/6170 `ok`, textures 8790/8795 `ok`**
  (5 empty dynamic-font atlases, expected). Zero `MISSING-from-disk` remain.
- RIFF check over all staged WAVs: **6125 files on disk, 0 bad headers**
  (`RIFF....WAVE` assert in both the fill script and the validator).
  File count 6125 < record count 6170 because 45 Anomaly same-name pairs
  (§3) share one disk file — every record resolves to a valid file.
- Staging WAV total: **4.0 GB** (Vorbis→PCM expansion; intermediates only,
  never shipped).

## 2. Unity import shape — decision: WAV intermediates → Unity re-encodes to Vorbis [measured docs + headers, not device-tested]

Per `reports/reimport-pipeline.md` §4 (unchanged, re-verified against the
installed 2022.3.35f1: `Tools/FSBTool/libvorbis.dylib` present; manual says
Vorbis is the default build-target format): **keep Vorbis on iOS at matched
source load types** — 5918 CompressedInMemory / 175 DecompressOnLoad /
77 Streaming (reproduced exactly from headers).

Per-class `AudioImporter` recipe (written into every `*.import.json` sidecar;
applied by the generated `APPLY.cs.txt` Editor template, which sets both
`defaultSampleSettings` and the `BuildTargetGroup.iOS` override):

| Class (source `m_LoadType`) | n | compression | loadType | sampleRate | quality | preload | loadInBackground | forceToMono |
|---|---|---|---|---|---|---|---|---|
| CompressedInMemory (1) | 5918 | Vorbis | CompressedInMemory | PreserveSampleRate | 0.7 | true | false | false |
| DecompressOnLoad (0) | 175 | Vorbis | DecompressOnLoad | PreserveSampleRate | 0.7 | true | false | false |
| Streaming (2) | 77 | Vorbis | Streaming | PreserveSampleRate | 0.7 | false | true | false |

Notes:
- DecompressOnLoad with Vorbis is legal — Unity decompresses to PCM at load,
  matching source behavior (Odyssey holds 143 of the 175; runtime PCM cost
  ≈ 64 MB — acceptable, but the materials session should keep the 70 s
  longest one in mind) [measured sizes + inferred acceptability].
- Streaming = the 77 music/song clips (all stereo, 66 > 60 s, 69 @ 44.1 kHz);
  `preload=false` + `loadInBackground=true` keeps menu music off the load
  hitch path [measured].
- `forceToMono=false` everywhere: 113 clips are stereo (all 77 Streaming +
  36 SFX); forcing mono would collapse the music mix [measured]. No
  resampling (`PreserveSampleRate`): source rates span 8–48 kHz and the
  original encoder already chose per-clip rates; `OptimizeSampleRate` would
  need a listening test [inferred].
- Quality 0.7 is a starting value, not a sign-off: the source Vorbis quality
  is unknown, so 0.7 may be transparent or slightly lossy vs the Mac build.
  A/B on-device against the Mac build is still open [not tested].

## 3. Collisions / case audit [measured]

- The 45 Anomaly audio "collision groups" are **same container + same name +
  same length + same src_bytes, distinct PathIDs** (e.g. two PathIDs →
  `entity_chains_low_a_23.wav`, 1.42 s, 13760 B each): byte-identical dupes
  in the source bundle, not extract.py data loss. Both records are staged to
  the single target path (file staged once, dupe logged with its path_id);
  a size-mismatch guard fires if the two ever diverge. **No audio is missing.**
- Texture collisions (37 remaining groups) are NOT mine — left for the
  materials session.
- Case audit over all 6125 staged target paths: **0 case collisions**
  (relevant for APFS case-insensitive checkouts).
- Every one of the 6170 manifest audio records resolves to a staged file
  (6125 unique targets + 45 logged dupes); 6125/6125 sidecars parse and carry
  Vorbis + PreserveSampleRate.

## 4. Staging set (temp only) [measured]

- `…/rw-pipeline/stage-audio/` (3.8 GB): `Assets/Resources/sounds/…` (core,
  2437, preserves `Resources.Load` names) + `Assets/Data/<Dlc>/sounds/…`
  (DLC, 3733, preserves bundle container remainder) + per-clip
  `*.import.json` sidecar + `APPLY.cs.txt` + `audio_import_report.json`.
- The materials session copies this tree into the probe project and runs the
  `Tools/RimWorld/Apply Staged Audio Import` menu item with the iOS build
  target selected. Nothing in `probes/` was touched by me.

## 5. Built-size estimate [measured source bytes + inferred encoder ratio]

- Source Vorbis on disk: **269.2 MB** (CompressedInMemory 78.6 /
  DecompressOnLoad 11.2 / Streaming 179.4).
- Re-encoding the same PCM to Vorbis q0.7 should land near the source size:
  **≈ 240–320 MB** in the iOS build (0.9–1.2× band for quality differences).
  Streaming clips dominate (179 MB — all full-length songs stay resident in
  the build but stream at runtime, so runtime memory is unaffected).
- Runtime PCM for DecompressOnLoad ≈ 64 MB total; CompressedInMemory Vorbis
  decodes on first play (small per-clip working set).

## 6. Debug-log / EntrySong note [measured XML + headers, not device-tested]

- `EntrySong` (`Data/Core/Defs/Misc/SongDefs/Songs_Entry.xml`) points at
  `Songs/Entry/Entry_Ambience_Full` → `sounds/songs/entry/entry_ambience_full`
  (Streaming, 227.8 s, stereo 44.1 kHz). **That WAV was already on disk
  before this task** (core audio was complete) — so `EntrySong.clip=null`
  and the `no resolvedGrains` spam are a probe-project wiring gap (clip not
  imported / Resources path not reproduced / AudioClip not yet assigned), not
  missing source audio. Once the staging set is imported at the
  `Assets/Resources/sounds/…` layout with the Streaming recipe, menu music
  has what it needs [inferred fix from measured paths].

## 7. Open / not tested

1. Unity batchmode/headless import of the staging set (materials session).
2. Audible A/B of Vorbis q0.7 vs the Mac build; quality value is tunable per
   sidecar without re-staging.
3. Device confirmation that `no resolvedGrains` spam clears once clips exist.
4. Unchanged top risk: shader reconstruction (not audio, not mine).

## Reproduction

- Fill: `…/rw-assets/venv/bin/python tools/pipeline/odyssey_fill.py`
  (repo script; `--out` defaults to `…/rw-pipeline/full`).
- Stage: `…/venv/bin/python tools/pipeline/gen_audio_import.py --staging
  …/rw-pipeline/stage-audio --overwrite` → `audio_import_report.json`.
- Key numbers: 6170/6170 WAV records ok; 6125 files, 0 bad RIFF; staging
  6170 records / 0 missing / 45 dupes logged / 0 case collisions; built
  estimate 240–320 MB.
