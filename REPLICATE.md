# REPLICATE: RimWorld on iPad/iPhone from a blank Mac

Written 7 Oct 2026 from a read-only review of the repo and the owner's Mac. Goal: someone else can rebuild
the working setup (Track B: an iOS Unity 2022.3.35f1 IL2CPP player wrapped around the owned game's patched
`Assembly-CSharp.dll` plus re-imported textures, audio and rewritten shaders).

Labels: **checked** = I ran or looked at it today. **unverified** = taken from a report or inferred, not re-run.

Update 7 Oct 2026 (later the same day): the gaps found in the first pass are closed and verified.
The rewritten shaders and generated materials are now in git (`probes/bootstrap/Assets/Resources/Materials`),
the throwaway scripts were copied into `tools/`, the texture copy (step 5) and data staging (step 10) are real
scripts, and both reproduce today's working tree **exactly** (8683/8683 textures by path and md5; staged XML
identical by `diff -r`). The patch tool now uses a NuGet PackageReference and still produces the same DLL
(sha `9796eba2...`). What still can't be regenerated: the JSON inputs of `gen_mats.py` (game-derived, not in
git), but its 95 outputs are in git, so that only matters if you need to regenerate materials.

Never commit or share game content, built apps or IPAs (Ludeon EULA, see `.gitignore`).

## 0. Prerequisites

| Item | Value used | Source |
|---|---|---|
| Mac | Apple silicon, macOS 27.0 | (checked: Darwin 27.0.0) |
| Xcode | 27.1 (27A9269), with iOS 27 SDK and device support | checked |
| Unity | **2022.3.35f1**, changeset `011206c7a712`, arm64 editor, iOS module. Path must be `/Applications/Unity/Hub/Editor/2022.3.35f1/` (hardcoded in `probes/bootstrap/build_and_run.sh` and `tools/pipeline/apply_audio.py`) | `reports/unity-toolchain.md` |
| Unity install command | `"/Applications/Unity Hub.app/Contents/MacOS/Unity Hub" -- --headless install --version 2022.3.35f1 --changeset 011206c7a712 --module ios --architecture arm64` | `reports/unity-toolchain.md` (command text only; run once by the owner) |
| Unity license | Sign in to Unity Hub once (Personal license). If a batch build fails on license, open Hub and retry | `reports/ios-control.md` ("license-starved runs") |
| Apple Developer | Team `<TEAM_ID>` (hardcoded in `BootstrapBuilder.cs`, `repatch_ios.sh`). A new person must change it in both files and sign in to Xcode with their own Apple ID (a free personal team works for a few devices, unverified). Automatic signing, no manual profiles | `reports/ios-control.md` |
| Bundle ID | `com.example.rimworldios.bootstrap` (game) and `.control` (M1 test). Use a dedicated ID, scene-session bugs otherwise | `HANDOFF.md` |
| Device | iPad Pro 13" M5, UDID `<DEVICE_UDID>` (primary); iPhone Air, UDID `<DEVICE_UDID>` (default in `build_and_run.sh`). Developer Mode ON, cable paired and trusted. Check with `xcrun devicectl list devices` (checked: both listed) | `HANDOFF.md` |
| Python | 3.14.7 (Homebrew) with pip packages: `UnityPy 1.25.4`, `Pillow 12.3.0`, `numpy 2.5.3`, `astc_encoder_py 0.1.12`, `texture2ddecoder 1.0.6`, `lz4 4.4.5`, `pyfmodex 0.7.2` (checked: installed globally, no venv; two old venvs exist in `rw-assets/venv`) | checked |
| .NET | dotnet SDK 10.0.400 (Homebrew) | checked |
| NuGet | Mono.Cecil **0.11.5**, restored automatically by `dotnet build` (PackageReference in `tools/transforms/patchtool.csproj`; checked: builds and reproduces sha `9796eba2...`) | checked |
| dotnet tool | `ilspycmd` 11.1.0.9782 (`dotnet tool install -g ilspycmd`). Installed in `~/.dotnet/tools` (checked) | `reports/managed-analysis.md` |
| Disk | Plan on 60 GB free. Today: intermediates `rw-pipeline` 7.9 GB, `Assets/Resources` 4.1 GB, `Library` 3.3 GB, `build` 12 GB | checked |
| brew tools | None required beyond python and dotnet. `astcenc` CLI is not installed and not needed (Unity re-encodes textures) | checked |

## 1. Get the game files

1. Own RimWorld for Mac with all DLCs: Royalty, Ideology, Biotech, Anomaly, Odyssey. Version **1.6.4871 rev595** (Unity 2022.3.35f1), the no-Steam copy.
2. Put the app at `<repo>/RimWorldMac-nosteam.app`. Never edit it. Check the hash of the key DLL:
   `shasum -a 256 RimWorldMac-nosteam.app/Contents/Resources/Data/Managed/Assembly-CSharp.dll` must start `6d06b881d59cb54d05b674e8631fa2e8b1629dc8b8dd294a5bcc928f1e5d2148` (checked; the patch tool refuses other input).
3. Optional audit: `python3 tools/audit/audit.py RimWorldMac-nosteam.app -o /tmp/rw-audit` (`tools/audit/README.md`, writes only outside the app).
4. Repo: `git clone` the private repo to `/Users/<you>/rimworldios`. Many scripts hardcode `<repo>` and the owner's temp dir (see "Hardcoded paths").

## 2. Pipeline, in order

Set a work dir once. Scripts default to `$RW_WORK/`, which macOS may delete on reboot. Use a stable folder (`W=~/rw-work; mkdir -p $W`) and edit the paths listed under "Hardcoded paths" (section 4) to point at it. Below, `$W` stands for that folder (it replaces `T/`).

**Step 1. Decompile managed code (needed as a string source by later steps).**
`ilspycmd -p -o $W/rw-managed/src/acs RimWorldMac-nosteam.app/Contents/Resources/Data/Managed/Assembly-CSharp.dll`
(same for `fp` = Assembly-CSharp-firstpass, `steam` = com.rlabrecque.steamworks.net). Output is about 54 MB, 9.7k files. Used by `tools/pipeline/casefix_full.py` (hardcoded `SRC_DIR=.../rw-managed/src`), `tools/transforms/aot_seed.py`, `probes/bootstrap/tools/fixseed.py`. The exact original command is **unverified**; layout `src/{acs,fp,steam}` is checked. See `reports/managed-analysis.md`.

**Step 2. Patch Assembly-CSharp.dll** (`tools/transforms/emit_patch.cs`, `reports/emit-patch-prototype.md`, `reports/patch-upgrades.md`). About 2 s.
```
cp -R tools/transforms /tmp/pt && cd /tmp/pt
dotnet build patchtool.csproj -c Release -o /tmp/ptout
cp <app>/Contents/Resources/Data/Managed/Assembly-CSharp.dll /tmp/in/Assembly-CSharp.dll
dotnet /tmp/ptout/patchtool.dll /tmp/in/Assembly-CSharp.dll /tmp/out/Assembly-CSharp.dll --only=T1,T2,T3,T4,T5,T6,T7,T8
```
Checked today: with `--only=T1..T8` the output sha256 is `9796eba28ccca34aa51837d90ce14a4cad687631c8fb5b2dce609b209bbe6c09`, byte-identical to the DLL currently shipped on the devices (`Assets/Plugins/Game/Assembly-CSharp.dll`). Running with no flag applies T1 to T10 and gives a different file (`842410591723...`). Important: the boot-gate and benchmark results in `HANDOFF.md` were measured with the **T1-T8** DLL. T9 (skip open generics in CallAll) and T10 (Steam dialog skip) are committed in the tool but **unverified on device**. Use `--only=T1,...,T8` to reproduce, or test T1-T10 and update this file.

**Step 3. Create the Unity project's game plugins.** The project `probes/bootstrap/` is in git without game content. Copy all 14 DLLs from `<app>/Contents/Resources/Data/Managed/` named in `Assets/Plugins/Game/` (list below) into `probes/bootstrap/Assets/Plugins/Game/`, with the patched `Assembly-CSharp.dll` from step 2. Unity writes the `.meta` files itself. DLL list (checked): Assembly-CSharp (patched), Assembly-CSharp-firstpass, com.rlabrecque.steamworks.net, ISharpZipLib, Unity.AI.Navigation, Unity.Burst, Unity.Burst.Unsafe, Unity.Collections, Unity.Collections.LowLevel.ILSupport, Unity.Mathematics, Unity.MemoryProfiler, Unity.Profiling.Core, Unity.TextMeshPro, UnityEngine.UI. All except Assembly-CSharp are byte-identical copies of retail (checked). The `.meta` files are gitignored, so the plugin GUIDs and platform settings are regenerated by Unity on first import (iOS-only plugin settings: unverified, check in Inspector if the player has no game code). Source: `reports/bootstrap.md` section 4.

**Step 4. Extract textures and audio from the Unity data files** (`tools/pipeline/extract.py`, `reports/reimport-pipeline.md`).
`python3 -I tools/pipeline/extract.py --out $W/rw-pipeline/full` (read-only on the app). Expected: 8795 textures and 6170 audio clips, core in `full/core`, DLCs in `full/dlc/<Name>`. Duration: unverified (long; the run was interrupted before it wrote its JSON metadata). That is why `rw-pipeline/tool/mkmanifest.py` exists: it rebuilds `full/meta/*.json` and `full/import_manifest.json` (14965 assets) from object headers in about 3 s. Now in git: `python3 -I tools/pipeline/mkmanifest.py` (edit its paths to your work dir; it was a temp-dir tool). Then run `tools/pipeline/odyssey_fill.py` to fill about 650 missing Odyssey intermediates (`reports/audio-ready.md`; it has a hardcoded `DEFAULT_OUT`). Optional size study: `tools/pipeline/transcode.py` (ASTC reference only; the build does not use it).

**Step 5. Copy textures into the Unity project.** Target: `probes/bootstrap/Assets/Resources/Textures/<path>.png`, core and all DLCs merged into one tree, later DLC wins on a name clash (order Core, Royalty, Ideology, Biotech, Anomaly, Odyssey). Source paths and target paths come from `full/import_manifest.json` (`intermediate`, `target_project_path`). Special cases (`reports/full-textures.md` section 4): 17 stem-fallback paths placed at the requested path, 2 audio-container textures placed under UI, 18 non-texture containers skipped. Result today: 8683 PNGs, 278 MB, about 18.5k files with `.meta`. Script (checked: `--verify` reports 0 differences against today's tree, paths and md5):
```
python3 -I tools/pipeline/copy_textures.py $W/rw-pipeline/full probes/bootstrap --verify   # compare only
python3 -I tools/pipeline/copy_textures.py $W/rw-pipeline/full probes/bootstrap --apply    # copy (lowercase paths)
```
Special cases live in `tools/pipeline/texture_extras.tsv` (19 placements: stem fallbacks and Texture2D assets stored
under `sounds/`) and `tools/pipeline/generated_textures/` (our own 64x64 PlaceholderImage/BadTexture). Then step 6.

**Step 6. Fix texture filename case** (`tools/pipeline/casefix_full.py`, `reports/texture-casefix-full.md`). iOS `Resources.Load` is case-sensitive; extract wrote lowercase names.
```
python3 -I tools/pipeline/casefix_full.py probes/bootstrap/Assets/Resources/Textures            # dry run
python3 -I tools/pipeline/casefix_full.py probes/bootstrap/Assets/Resources/Textures --apply   # expect 5430 files, 836 dirs, 0 collisions
```
Idempotent; second run renames nothing. It needs step 1's decompiled source. Cache goes to `/tmp/casefix_names_cache.json` (`--rebuild-map` to refresh). Texture import rules (ASTC sizes) come from `Assets/Editor/TextureImportOverrides.cs` (in git).

**Step 7. Audio.** (`reports/audio-import.md`, `reports/audio-ready.md`)
```
python3 -I tools/pipeline/gen_audio_import.py --staging $W/rw-pipeline/stage-audio
python3 -I tools/pipeline/apply_audio.py probes/bootstrap            # dry run
python3 -I tools/pipeline/apply_audio.py probes/bootstrap --apply --import
```
Result: 6125 WAVs, 3.7 GB, in `Assets/Resources/Sounds/`; Unity converts to Vorbis (quality 0.7) using `Assets/Editor/AudioImportOverrides.cs` + `AudioImportSpec.tsv`. Verify: `Unity -batchmode -nographics -quit -projectPath probes/bootstrap -buildTarget iOS -executeMethod AudioResourcesVerify.Run` (expect 477 def clipPath hits, 753 folder hits). Run time: unverified. Known: 2 wild boar sounds miss on device (Def spelling `Wild_boar` vs `Wild_Boar`).

**Step 8. Text, backstories, fonts.** `python3 probes/bootstrap/tools/extract_resources.py` writes name lists, backstories and `Calibri_tiny.ttf`/`Arial_tiny.ttf` into `Assets/Resources/{Text,Backstories,Fonts}` (checked, paths hardcoded to `<repo>`). Checked on disk: Backstories 2.6 MB, Fonts 2.3 MB, Text 56 KB.

**Step 9. Shaders and materials** (`reports/shader-path.md`, `reports/shaders-real.md`, `reports/shader-muse-wave.md`, `reports/materials*` data in `rw-matpush`). Retail shaders cannot be reused (macOS-built, no source), so they are rewritten by hand in ShaderLab.
 a. Stubs for every shader path a Def mentions: `python3 probes/bootstrap/tools/gen_shader_stubs.py probes/bootstrap/tools/shaderpaths.txt probes/bootstrap/Assets/Resources/Materials` (109 paths, checked file exists).
 b. Real rewrites replace stubs in place under `Assets/Resources/Materials/{Custom,Map,World,Misc,Lighting,Weather}/*.shader`. Today 130 `.shader` files: 65 real (named `Shader "Custom/..."` plus `GrayscaleGUITexture`), 64 still stubs. Helpers in git: `tools/shaders/rewrite-template.shader`, `tools/shaders/rewrite-batch/{extract_state,emit_boilerplate,diff_serialization}.py` (read retail shader state with UnityPy). The shader sources (130 `.shader`, 1 `.cginc`) and their `.meta` GUIDs are in git (the Resources ignore rule now excepts `Materials/`).
 c. Material assets: `python3 gen_mats.py <repo>` writes 95 `.mat` files from JSON dumps. The 95 `.mat` outputs are in git, so this step is only needed to regenerate them. `tools/materials/gen_mats.py` is in git; its inputs (`materials.json`, `allprops.json`, `shaders.json`, `texnames.json`, `gen_targets.json`, game-derived, in `rw-matpush/`) are not, and the scripts that produced them were not saved (closest: `tools/shaders/analysis/dump_*.py`, unverified). The materials are loaded by `MatLoader.LoadMat`; some texture links are null and filled at run time by `MatFixProbe.cs`/`MatFixEmbark.cs`.

**Step 10. Stage the game's XML data for the device.** The patched game reads `Documents/iOSGameData/Data/<Pack>/` (transform T4). The source is `<app>/Data/<Pack>/{About,Defs,Languages,Patches}` (note: `Data/` at the app root, not `Contents/Resources/Data`), English only (no `Languages/*.tar`):
```
cd probes/bootstrap && BOOT_TMP=$W/rw-bootstrap ./build_and_run.sh stage     # GAME_APP= to override the app path
```
Checked: output is identical (`diff -r`) to the data used on the devices today: Anomaly 216 files, Biotech 241, Core 655, Ideology 226, Odyssey 251, Royalty 164; 33 MB.

**Step 11. Build the player.** From `probes/bootstrap/` (`build_and_run.sh`, `repatch_ios.sh`, `reports/bootstrap.md`).
```
export BOOT_TMP=$W/rw-bootstrap UDID=<DEVICE_UDID>   # iPad; script default is the iPhone
mkdir -p $BOOT_TMP
./build_and_run.sh unity      # Unity batch build + repatch_ios.sh, writes build/ios
./build_and_run.sh xcode      # xcodebuild Release for the device, writes build/DerivedData
```
- `unity`: runs `BootstrapBuilder.BuildIOS` (IL2CPP, arm64, iOS 15.0 min, team <TEAM_ID>, creates `Entry` and `Play` scenes). Duration: unverified (long; IL2CPP of 16k types plus 4 GB assets). Log in `$BOOT_TMP/unity-build.log`; success line `BUILD RESULT: Succeeded errors=0`.
- `repatch_ios.sh` runs automatically and re-applies (a) the UIScene delegate shim, (b) Info.plist scene manifest and `UIApplicationSupportsIndirectInputEvents`, (c) team/bundle id in the Xcode project. Unity regenerates `build/ios` every time, so never run it twice on the same export (it asserts).
- `xcode`: log in `$BOOT_TMP/xcode-build.log`, expect `BUILD SUCCEEDED`. Uses `-destination id=<UDID>` on purpose: a generic destination makes a profile that fails install with `0xe8008012`.

**Step 12. Install, push data, launch.**
```
./build_and_run.sh install data launch
```
`data` copies `$BOOT_TMP/device/iOSGameData` into `Documents/iOSGameData` in the app container. It is required after every fresh install (`launch` fails without it). It once timed out at 10 minutes; retry works. Unlock and wake the device first: a locked device suspends the app in 3 to 5 s.
Live log: `xcrun devicectl device process launch --device $UDID --terminate-existing --console com.example.rimworldios.bootstrap` (`HANDOFF.md`). macOS has no `timeout`; use `perl -e 'alarm N; exec @ARGV'`.

**Step 13. Verify.**
1. Menu shows (Tutorial / New colony / Options / DLC icons).
2. `MatFixEmbark.cs` auto-runs new colony, embark, colonists land, save, load. Look for `BOOT GATE: SAVE/LOAD ROUND TRIP OK` in the console log and a save in `Documents/Saves/matfix-boot.rws` (7 to 10 MB).
3. Touch test (finger drag pan, pinch zoom, tap select, long-press orders). iPad: trackpad click, pinch, two-finger scroll, WASD/arrow keys.
4. Optional benchmark: write `bench.flag` (content = crowd size, e.g. `100`) into `Documents/` and relaunch; results in the log. Reference iPad Pro M5: 100 colonists, 60/60 tps at 1x, 360/360 at 3x, 120 fps, about 720 MB.
5. Screenshot: `xcrun devicectl device capture screenshot --device $UDID <file>` (per `HANDOFF.md`).

## 3. Pitfalls (from reports)

- iOS file lookups are case-sensitive, macOS is not. Always run steps 6 and 7 before building.
- Unity regenerates `build/ios`; always go through `build_and_run.sh unity` so `repatch_ios.sh` runs.
- Use a dedicated bundle ID; reusing one caused scene-session failures. Build with the device ID as destination.
- `devicectl device info files` hangs on the app container; `copy from` fails past about 300 MB with socket error 60. Have the app log to stdout (`--console`); BootLog rolls at 8 MB. Fix for a huge log: uninstall, reinstall, re-push data.
- Map generation hung once because only the Entry scene existed; the `Play` scene is created by `BootstrapBuilder.MakePlayScene`. Do not remove it.
- Two sessions edited `probes/bootstrap/` at once and collided; keep a single owner.
- The Track A style experiment (run the Mac build as-is) moved to its own repo, `github.com/zorrobyte/macos-on-ios`; not part of this pipeline.
- JIT/StikDebug is not needed (IL2CPP). Do not use the Track A Mac player.
- ProMotion 120 fps works on iPad without extra keys; iPhone needs `CADisableMinimumFrameDurationOnPhone` (not set, so 60 fps).
- Known visual gaps: mote shader effects (steam/gas clouds), mountain edge stair-step, `UI/Memes/TreeConnection` missing, 3 plant collections absent.
- Free developer account: profile expiry and device limits not tested (unverified).

## 4. Hardcoded paths to change on another machine

`<repo>` appears in `tools/pipeline/{extract,casefix_full}.py`, `probes/bootstrap/tools/extract_resources.py`, `tools/shaders/rewrite-batch/extract_state.py`, `tools/transforms/patchtool.csproj` (Cecil path `~/.nuget/...`). The temp dir `$RW_WORK/` appears in `probes/bootstrap/build_and_run.sh` (overridable with `BOOT_TMP`), `tools/pipeline/{apply_audio,gen_audio_import,odyssey_fill}.py` (`PIPE`), `casefix_full.py` (`SRC_DIR`), `tools/transforms/aot_seed.py` (env `RW_MANAGED_SRC`), `probes/bootstrap/tools/fixseed.py`, `tools/audit/audit.py`. Team ID `<TEAM_ID>` is in `BootstrapBuilder.cs`, `repatch_ios.sh`, and the default UDID in `build_and_run.sh`.

## 5. Not in the repo (must be preserved)

Today `git status` is clean, so everything below is outside git. The temp root is
`$RW_WORK/` ("T/" below). It is under `/var/folders`, which macOS can clear.
`T/rimworldios-git-backup` (1.7 MB) is only a copy of the repo on the same disk, not a real backup.

### 5a. Source code or hand-made work (now in git, verified)

| What | Where now |
|---|---|
| 130 shaders + 1 cginc (65 real rewrites, 64 stubs) + 95 generated `.mat` + `.meta` GUIDs | `probes/bootstrap/Assets/Resources/Materials/` (tracked; the Resources ignore rule excepts it) |
| `gen_mats.py` | `tools/materials/` (its JSON inputs are game-derived and stay out of git) |
| `mkmanifest.py` | `tools/pipeline/` |
| Shader state dump helpers (`dump_*.py`, `compare_bundles.py`, `check_ours.py`) | `tools/shaders/analysis/` |
| `scan_generics.py`, `Dump2.cs` | `tools/managed/` |
| Texture copy (step 5), previously lost | `tools/pipeline/copy_textures.py` + `texture_extras.tsv` + `generated_textures/` |
| Device data staging (step 10), previously manual | `probes/bootstrap/build_and_run.sh stage` |

Copied scripts still contain the owner's temp paths (see section 4); edit them for your work dir.

### 5b. Derived game content: regenerate from scripts, never commit

| Path | What | Size (checked) | How to regenerate |
|---|---|---|---|
| `probes/bootstrap/Assets/Plugins/Game/*.dll` | 14 game DLLs; `Assembly-CSharp.dll` patched (sha `9796eba2...09bbe6c09`) | 18 MB | Steps 2 and 3. Reproducible with `--only=T1..T8` (checked). |
| `probes/bootstrap/Assets/Resources/Textures` | 8683 PNGs, true case | 309 MB | Steps 4 to 6 (step 5 script missing). |
| `probes/bootstrap/Assets/Resources/Sounds` | 6125 WAVs | 3.8 GB | Step 7. |
| `probes/bootstrap/Assets/Resources/{Text,Backstories,Fonts}` | name lists, backstories, 2 TTFs | 5 MB | Step 8. |
| `probes/bootstrap/Assets/Resources/Materials/**/*.mat` | 95 materials | in the 1.8 MB | Step 9c (needs gen_mats.py and its JSONs). |
| `T/rw-pipeline/full` (+ `import_manifest.json` 9 MB, `meta/` 7.5 MB) | Extracted PNG/WAV intermediates and metadata | 4.0 GB (core 1.7, dlc 2.3) | Step 4. |
| `T/rw-pipeline/stage-audio` | Audio staging set | 3.8 GB | Step 7 `gen_audio_import.py`. |
| `T/rw-managed/src/{acs,fp,steam}` | Decompiled C# | 54 MB | Step 1. |
| `T/rw-bootstrap/device/iOSGameData/Data` | XML data to push to the device | 33 MB | Step 10. |
| `T/rw-bootstrap/Assembly-CSharp*.dll` | Retail copies (sha `6d06b881...`) | 15.8 MB | Copy from the app. |
| `probes/bootstrap/Library` | Unity cache | 3.3 GB | Rebuilt by Unity. |
| `probes/bootstrap/build/{ios,DerivedData}` | Xcode project and build, contains the app | 12 GB | Step 11. |
| `probes/ios-control/{Library,build}` | M1 control project outputs | not measured | Optional: `reports/ios-control.md`. |
| `/tmp/copies.pkl`, `/tmp/casefix_names_cache.json` | Volatile scratch from steps 5, 6 | small | Cache regenerates (`--rebuild-map`); copies.pkl is lost on reboot. |

### 5c. Tools and accounts outside git (install, not copy)

- Unity Editor 2022.3.35f1 + iOS module: `/Applications/Unity/Hub/Editor/2022.3.35f1` (checked, 9.3 GB per. Unity Hub login (also a 6000.6.0f1 editor exists; unused).
- Xcode 27.1, signing certs in the login keychain (checked: two "Apple Development" identities), Xcode-managed provisioning profiles in `~/Library/Developer/Xcode/UserData/Provisioning Profiles/`. Not copyable; sign in again and let Xcode recreate them.
- `~/.nuget/packages/mono.cecil/0.11.5`, `~/.dotnet/tools/ilspycmd`, global pip packages (section 0).
- Device pairing and Developer Mode (manual, on the device).
- Environment variables used: `UDID`, `BOOT_TMP` (build_and_run.sh), `RW_MANAGED_SRC` (aot_seed.py), `RW_NO_SEEDS` (A/B test only). No secrets are used.
- Old session folders in `T/` unrelated to this pipeline (Hollerback and OpenCode files) and `T/macos-on-ios` (2.7 GB, Track A experiment) can be ignored.
- Game install: `RimWorldMac-nosteam.app` (repo root, gitignored). Back it up separately (the Mac's own backup); never modify it.

### 5d. Git hygiene (done 7 Oct 2026)

- `probes/bootstrap/.gitignore`: `Assets/Resources/*` ignored except `Materials/`.
- `build_and_run.sh`: `mkdir -p "$BOOT_TMP"` and a `stage` step.
- `tools/transforms/patchtool.csproj`: Mono.Cecil as a PackageReference.
