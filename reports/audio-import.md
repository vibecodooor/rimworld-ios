# Audio import (core + 5 DLC) into the iOS Unity project

Date: 2026-10-07. Script: `tools/pipeline/apply_audio.py PROJECT [--apply] [--import]`
(dry run by default). Tested only on a copy: `$RW_WORK/rw-audio/bootstrap`
(Assets, ProjectSettings, Packages; no Library/build). `probes/bootstrap` untouched.
Labels: measured / reported / inferred / not tested.

## Layout [measured]
- Everything lands in `Assets/Resources/Sounds/<TrueDir>/<TrueStem>.wav`: 6125 clips (6170
  records; 45 Anomaly byte-identical same-name pairs collapse to one file), 3.7 GB of WAV.
- Game side [measured, decompiled]: `ContentFinder<AudioClip>.Get` = mod content holders, then
  `Resources.Load<AudioClip>("Sounds/" + clipPath)`, then DLC AssetBundles at
  `Assets/Data/<Dlc>/Sounds/<path>.{wav,mp3,ogg}`. `GetAllInFolder` (clipFolderPath) =
  `Resources.LoadAll("Sounds/" + folder)`.
- DLC route: same as DLC textures in this project, which were merged into the single
  `Resources/Textures` tree (reports/full-textures.md s4). DLC audio is merged into
  `Resources/Sounds`; later pack wins a name collision (Core<Royalty<Ideology<Biotech<Anomaly<Odyssey).
  No cross-pack name collision exists in the data (the 45 "collisions" are all Anomaly dupes).
  No AssetBundles needed, so the staging `Assets/data/<dlc>/` layout is not used.

## Case handling [measured]
- File stem: AudioClip `m_Name` (audio.json `name`, from retail); a Def clipPath spelling of
  the same file wins (2 files). 13 DLC containers end in `.mp3` (e.g. Royalty `block_universe.mp3`);
  the extension is stripped, otherwise Resources would see `block_universe.mp3`.
- Directories: `clipPath`/`clipFolderPath` in all six `Data/*/Defs` trees (tier 1), then the
  generic path-string map of `casefix_full.py` (tier 2). 20863 dir components resolved,
  34 left lowercase (8 distinct dirs referenced by no Def, e.g. `ambience/thunder/lightning`,
  `interact/food/starteat`, `weapon/shotgun/eject`) [inferred: unreferenced].
- Existing wrong-case files/dirs in the target are renamed via a temp name (APFS-safe); stale
  `.wav` not in the plan are removed (only inside `Resources/Sounds`).
- Exact-case check (python, not Unity): 477/477 Def `clipPath` files exist with exact case;
  743/753 `clipFolderPath` dirs exist exactly. Remaining 10: 9 are file paths used as folder
  paths (e.g. `UI/DragElement`; editor `LoadAll` returns the clip; player behavior not tested),
  1 is a real mismatch (Unresolved 1).

## Import settings [measured in editor; device not tested]
No sidecars, no per-file .meta. `Assets/Editor/AudioImportOverrides.cs` (AssetPostprocessor,
same pattern as TextureImportOverrides) applies Vorbis q0.7, PreserveSampleRate, forceToMono off,
default + iOS override, per-clip loadType/preload/background from `Assets/Editor/AudioImportSpec.tsv`
(5918 CompressedInMemory, 175 DecompressOnLoad, 77 Streaming). Checked in a clip's .meta
(Entry_Ambience_Full: loadType 2, Vorbis, preload 0, loadInBackground 1, iOS override present).
Quality is one constant; bump `GetVersion` after changing it.

## Verification in the copy [measured]
Unity 2022.3.35f1 batchmode, `-buildTarget iOS`, full import of 6125 clips, no errors.
`AudioResourcesVerify.Run` (`Resources.Load<AudioClip>` of exact-case paths):
- The three logged failures: StoneBlock_Drop_1a HIT, Songs/Relax/Block_Universe HIT (310.5 s),
  Songs/Entry/Entry_Ambience_Full (EntrySong) HIT (227.8 s).
- Every Def clipPath: 477 hit / 0 miss. Every clipFolderPath (LoadAll): 753 hit / 0 miss.
- The macOS editor is case-insensitive, so those hits do not prove case; the python exact-case
  check above covers that.
- Imported size: one uncompressed iOS AssetBundle of all clips = **439.8 MB** (Vorbis q0.7).
  Above audio-ready.md's 240-320 MB estimate (source Vorbis was 269 MB). Lower the quality
  constant (e.g. 0.5) to shrink; not tried.

## Unresolved
1. `Pawn/Animal/Wild_boar/Wildboar_Angry` and `.../Wildboar_Death`: two Defs in
   `Pawn_Animal_Misc_Vox.xml` spell `Wild_boar`, two others `Wild_Boar`. Retail works only because
   lookup is case-insensitive. Disk has `Wild_Boar`, so those two sounds will miss on device.
   Fix: patch those two Def strings in the Defs the device uses. [inferred]
2. Device behavior not tested (hit counts, LoadAll with a file path, memory with Streaming clips).
3. Full-project import time not benchmarked.

## Using it
`python3 tools/pipeline/apply_audio.py /path/to/project --apply` (second run is a no-op:
`unchanged: 6125`), then open the project with the iOS target or add `--import`. Check:
`Unity -batchmode -nographics -quit -projectPath P -buildTarget iOS -executeMethod AudioResourcesVerify.Run`.
Inputs live in the pipeline temp dir (`stage-audio/`, `full/meta/audio.json`); override with
`--staging`, `--audio-json`.
