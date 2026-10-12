# HANDOFF — RimWorld on iOS: current progress

Date: 7 Oct 2026 (late session, ~12:25 UTC). Goal: keep going until the game boots.
Device: <device>, iPhone Air (iPhone18,4), UDID <DEVICE_UDID>, iOS 27.0.1,
connected via devicectl. Unity 2022.3.35f1 + iOS module installed. Bundle IDs in use:
`com.example.rimworldios.control` (M1), `com.example.rimworldios.bootstrap` (game probe).

## LATEST (7 Oct 2026, ~13:30 UTC): GAME BOOTS ON IPHONE

- **Boot gate PASS (x2, detached launch):** menu -> new colony -> world -> map -> colonists land and
  walk -> save (`Documents/Saves/matfix-boot.rws`, 7-10 MB) -> load -> colony back, ticking. MatFixEmbark
  drives it and logs `BOOT GATE: SAVE/LOAD ROUND TRIP OK`. Owner confirmed in-game visuals "look good".
- Map-gen "hang" root cause: GenScene loads scene "Play"; build only had Entry. Fixed by recreating
  retail level1 (UnityPy dump) in BootstrapBuilder.MakePlayScene + PlayLauncher (`2b40f6e`).
- Textures: `tools/pipeline/casefix_full.py` restored true case (5430 files, 836 dirs); wall print
  errors 1136 -> 0, pawns render. Backup of pre-fix tree in $RW_WORK/rw-casefix/Textures.prefix-backup.
- Logging: use `xcrun devicectl device process launch --console ...` (stdout stream) instead of file
  pulls; BootLog echoes to stdout and rolls at 8 MB. macOS has no `timeout`; use `perl -e 'alarm N; exec @ARGV'`.
  `devicectl device info files` on the app container hangs (too many files); have the app log instead.
- Touch: drag pan, pinch zoom, tap select, long-press orders (TouchInput.cs), owner-confirmed working.
- Audio: 6125 clips via tools/pipeline/apply_audio.py; 0 missing clips on device (2 wild boar sounds need a Def spelling patch).
- Benchmark (Bench.cs, runs once when Documents/bench.flag exists): iPhone Air, 53 colonists/81 pawns:
  60 fps + full tps at 1x/2x/3x (360 tps at 3x), zoomed out too, mem ~660 MB. The one 2 s frame
  was the owner pulling down Notification Center (app resign-active), not the game.
- Benchmark 100 colonists (158 pawns): 1x 60/60 tps, 2x 179/180, 3x 326/360 (91%), 3x zoomed out
  128/360 (36%, a wildfire was spreading during that phase, confounded). fps 60 throughout, mem ~730 MB.
  Flag content sets crowd size (e.g. `echo 100 > bench.flag`, push to Documents/).
- iPad Pro 13" M5 (iPad17,4, UDID <DEVICE_UDID>): boots, save/load OK, 120 fps native
  (iPad allows ProMotion without plist key). 100 colonists: 1x 60/60, 2x 180/180, 3x 360/360,
  3x zoomed out 360/360; fps 93-120, mem ~720 MB. Build: `UDID=<ipad> ./build_and_run.sh xcode install data launch`.
- iPad input (owner-confirmed): finger-only touch gestures; trackpad click-drag = normal clicks
  (walls, box select); trackpad pinch + two-finger scroll zoom via Plugins/iOS/RWGestures.mm
  (needs UIApplicationSupportsIndirectInputEvents, set in repatch_ios.sh); WASD/arrows read from
  GCKeyboard because Unity's iOS key-up arrives late (camera glided); camera stops dead on release.
- 60 fps cap: game targets 120 but needs Info.plist CADisableMinimumFrameDurationOnPhone for ProMotion.
- Known visual gaps: mote shaders (geyser steam/gas clouds look odd), mountain-edge stair-step at fog
  boundary (minor), `UI/Memes/TreeConnection` texture missing, 3 plant collections absent.
- Next: real finger touch input (last part of M-gate), audio import, mote shaders, iPad Pro M5 perf.

## Where we are (verified, committed unless noted)

- **M1 control: PASS.** Unity IL2CPP app renders/touch/saves on the iPhone Air, detached launch.
  Scene-session lesson: use a dedicated bundle ID from day one.
- **Track A: KILLED** (two agents + orchestrator spot-checks). Mac UnityPlayer cannot load on iOS.
- **Bootstrap rung (e) x3:** owned Assembly-CSharp loads, Root_Entry.Start, CheckGlobalInit,
  PlayDataLoader legacy deserializer, 3415 ThingDefs (vanilla + 5 DLC) in ~4s, 0 def exceptions.
- **Patch tool** `tools/transforms/emit_patch.cs`: T1-T10 verified (legacy-xml, steam-stub, MMF->ReadAllBytes,
  iOS paths, restart-stub, enum-convert, tile-factory, list-array, open-generic skip, steam-dialog skip).
  AotSeeds proven unnecessary (A/B). Fixref deleted (subsumed).
- **Menu: DRAWS.** Full menu (Tutorial/New colony/Options/Mods/Credits/Quit, weblinks, DLC icons)
  screenshot-verified. Steam-dialog gate found + patched (T10). Dialog NRE was null atlas (fixed).
- **World-gen: COMPLETES.** 295,732-tile World, starting-site page opens. Scenario UI renders fully.
- **Textures: 8683 PNGs shipped**, case-fix (iOS Resources.Load is case-sensitive), ASTC/RGBA32 overrides.
  0 missing textures, 0 atlas NREs. Audio: 6170/6170 WAVs staged, Vorbis import spec ready (not imported).
- **Shaders: 11 real rewrites render** + 34 more transcribed (terrain/cutout/mote, import-clean).
  Transplant path killed (float-vs-half). ~85 named stubs scaffold LoadMat. GrabPass hard ones deferred.
- **RIGHT NOW (uncommitted, screenshots prove it):** the probe is PAST world-gen — latest device
  screenshot shows **"Generating map."** with the DLC panel (Core/Royalty/Ideology/Biotech/Anomaly/Odyssey
  + Mods: None). The paid-model materials session was driving TapDriver -> starting-site -> embark when
  its session was cancelled. MatFixEmbark.cs + MatFixProbe.cs exist on disk (see below).

## Uncommitted working tree (as of handoff)

- `M probes/bootstrap/Assets/{Scenes/Entry.unity, Scripts/TapDriver.cs, ProjectSettings/*}`
  — scene fileID churn (noise, revert unless meaningful) + TapDriver wiring for MatFix files.
- `?? probes/bootstrap/Assets/Scripts/MatFixProbe.cs(.meta)` — prior materials-session probe code.
- `?? probes/bootstrap/Assets/Scripts/MatFixEmbark.cs(.meta)` — paid-model session's embark closer:
  auto-accepts non-Steam dialogs, drives Page_ChooseIdeoPreset/Page_ConfigureStartingPawns after 6s,
  logs map/colonist state + attempts save once a home map exists. READ THIS FIRST on resume.
- `?? tools/shaders/rewrite-batch/state/` — batch state JSONs (keep or gitignore).
- Reports all committed through `shader-muse-wave.md` (`cea823e`). No `materials-push.md` yet
  (paid-model session cancelled before writing it).

## Immediate next steps (in order)

1. **Reconcile + commit:** review MatFixEmbark.cs/MatFixProbe.cs, revert scene-churn noise,
   commit what's good. Single-owner lock on `probes/bootstrap/` going forward (two sessions
   collided there twice; cost us iterations).
2. **Map state:** rebuild (build_and_run.sh: unity|xcode|install|data|launch|pull), wake phone first
   (locked device suspends app in ~3-5s), screenshot: did "Generating map." finish? Root_Play? map render?
3. **If map renders:** colonist state from logs, save attempt (MatFixEmbark tries this), save/load round-trip.
   That is BOOT.
4. **Known gaps after boot:** audio import (staging ready), ~40 Mote variants + Gravship/Ritual/Vacuum
   shader families, GrabPass hard ones, touch mapping for real fingers (no touch path: agent-device
   runner unsigned), iPad Pro M5 16GB perf/memory target, 30-min stability.
   to re-auth if wanted.
6. **OpenChamber request filed:** issue #4518 (session.abort for subagents) — no more UI-kills needed
   if implemented. probes/bootstrap/.gitignore covers Plugins/Game/ + Resources/ (owned game material
   never commits). NEVER distribute app/assets/ipa (Ludeon EULA).

## Key recipes (measured, repeatedly used)

- Build: `probes/bootstrap/build_and_run.sh unity|xcode|install|data|launch|pull`; repatch_ios.sh
  (UIScene shim); xcodebuild with NO signing overrides; team <TEAM_ID>.
- Log pull: `devicectl device copy from --domain-type appDataContainer` (socket-60 flake past ~300MB;
  uninstall+reinstall+data-push for small logs). Screenshots: `devicectl device capture screenshot`.
- Patch tool: `dotnet run --project tools/transforms/patchtool.csproj -- in.dll out.dll` (input sha
  `6d06b881...f1e5d2148`); harness + aot_seed.py alongside. Test: fresh copy, 0 CoreLib strings,
  idempotent re-run byte-identical.
