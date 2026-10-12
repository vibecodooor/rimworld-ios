# Full texture set shipped to the iOS bootstrap probe

Date: 2026-10-07 (UTC ~09:45-12:20). Device: iPhone Air UDID
<DEVICE_UDID>, iOS 27.0.1, detached devicectl launch, bundle
`com.example.rimworldios.bootstrap`. Unity 2022.3.35f1 IL2CPP ARM64.
I own ONLY `probes/bootstrap/Assets/Resources/Textures/` (PNGs added/renamed),
`probes/bootstrap/Assets/Editor/TextureImportOverrides.cs` (new), and this
report. No commit per brief. Labels: **measured** / **inferred** / **not tested**.

## 1. Verdict

**All 8790 texture intermediates are now in the probe: 0 `Could not load
Texture2D`, 0 `Failed to find any textures`, 0 atlas-bake `TryInsertStatic`
NREs, 0 dialog/DrawAtlas/Root-level NREs in the fresh full-texture run**
(`11:59:13Z` segment of `/tmp/bootstrap-fixed3.log`, 6.9 MB, fully
retrieved). `PlayDataLoader.Loaded==true` at +4.1 s, `ThingDefs=3415`,
heap ~195-216 MB. **Menu buttons still do not draw**: `MainMenuDrawer.Init`
never runs (0 frames), `MainMenuOnGUI`/`DoMainMenuControls` never run, and
screenshots show only the Odyssey menu background + the auto-opened debug-log
window (100 % audio-grain spam). Taps: not tested (no touch path —
agent-device runner unsigned, devicectl screenshot-only; same as menu-unblock
§1). The debug-log window cannot be dismissed without a touch path or a
probe-code change (both outside my ownership; see §6).

The headline mechanism found this session: **iOS `Resources.Load` is
case-sensitive, and 2691 shipped files had the wrong filename case.**

## 2. What was shipped (measured)

- `Assets/Resources/Textures/`: 58 PNGs (prior session) + 1615 wave-1 copies
  (exact ContentFinder paths for the 1676 missing-path set) + 7008 wave-2
  copies (every remaining manifest texture at its ContentFinder path) =
  **8683 PNGs, 278 MB on disk**. App `RWBootstrap.app` grew 312 MB → 489 MB.
- `Assets/Editor/TextureImportOverrides.cs` (new, `AssetPostprocessor`):
  iPhone `ASTC_8x8` cap-2048 for `UI/HeroArt`, `RGBA32` cap-128 for tiny-UI
  roots (`UI/Widgets|Buttons|Icons|Cursors|Commands|Abilities|CodexEntries|
  Overlays|Misc|Developer`, `Designations/`, `Damage/`, `Other/`,
  `Things/Mote/`), `ASTC_6x6` cap-1024 default; readable preserved for the 7
  `readable_true` entries by name hint. Verified in `.meta`s: HeroArt
  `iPhone format 51 (=ASTC_8x8)`, Widgets `format 4 (=RGBA32)`,
  Things/Terrain `format 50 (=ASTC_6x6)`. `OnPreprocessTexture` fired for
  1675+7858 imports; Unity `BUILD RESULT: Succeeded errors=0`, Xcode
  `BUILD SUCCEEDED` for all three builds (wave-1 24 s import, wave-2 full
  import, casefix rename-only rebuild).
- Case fix: **2691 case-only renames** (`lowercase_stem` →
  game-requested `PascalCase_stem`, suffixes `_north/_east/_south/_west/_m*`
  preserved), 0 clobbers. Example: `.../Checkpoint/ancientbarrierlong_east.png`
  → `AncientBarrierLong_east.png`; `.../Door/animalflap_mover.png` →
  `AnimalFlap_Mover.png`.

## 3. The case-sensitivity finding (measured)

- Symptom: wave-2 build (all bytes present, lowercase names) still logged 397
  distinct missing texture paths; `Graphic_Multi.Init` tried
  `<path>_{north,east,south,west}` + bare `<path>` with `reportFailure:false`
  and failed even though `animalflap_mover.png` sat in the right folder.
- Proof it is case, not bytes: for all 397 missing paths the
  exact-case-suffixed file was absent while a case-differing sibling existed
  (397/397 file-case-diff, 0 exact-present, 0 dir-absent). Wave-1's 58
  exact-case files (e.g. `ButtonBGClick.png`) resolved on-device; lowercase
  files never did. iOS app-container APFS is case-sensitive; macOS editor
  import is not — so the bug is invisible until device run.
- Cause chain: `extract.py`'s stem-matching wrote intermediates under the
  lowercased container stem (`reimport-pipeline.md` §5); wave-2 copied that
  casing to `Resources/`. `Resources.Load` on device does exact-name lookup.
- After the rename pass + reinstall + `data` re-push + relaunch, the fresh
  run logs **0 missing texture paths of any kind**.

## 4. Collision resolution (measured, no silent last-writer-wins)

- 10/11 same-path multi-PathID groups share ONE disk file (verified same
  file, hence byte-identical by construction) → copied once, dup PathIDs
  recorded in the copy plan (`/tmp/copies.pkl` notes).
- `Things/Mote/CombatCommandLinkLine`: two genuinely different files —
  Royalty md5 `2592ffa2` vs Ideology md5 `aa7cb8a0` (both 32×32 RGBA).
  Shipped **Ideology's** (later DLC wins RimWorld load order
  Core<Royalty<Ideology<Biotech<Anomaly<Odyssey>); Royalty's kept only in
  the pipeline intermediates. Both md5s recorded.
- 17 stem-fallback paths (game requests `UI/Abilities/Convert` etc., bundle
  holds only `Things/Mote/SpeechSymbols/Convert` and 16 siblings — the
  extract stem-match rule reproduces what the game itself resolves) placed at
  the REQUESTED path; source container recorded per path.
- 2 audio-kind texture rows (`UI/Abilities/WorkDrive`,
  `UI/Commands/CallMechanoids`: Texture2D assets living under `sounds/`
  containers, valid 64²/128² RGBA PNGs) placed at the requested UI paths.
- 18 non-ContentFinder containers skipped (font/sdf/unmapped/sounds real
  audio) — not texture lookups, out of scope.
- Open variant bug (measured, benign): `Skullspike` 128² main + 64² `_m` mask
  logs `dimensions ... not supported, excluded from atlas` ×4 (mask-size
  mismatch inside the source bundle, not our import). Non-fatal warning path.

## 5. Device evidence (measured)

Fresh casefix run (`11:59:13Z`, full 6.9 MB log retrieved, no truncation):

| Check | Result |
|---|---|
| `Could not load Texture2D` | **0** (was 1676 wave-0, 397 wave-2-lowercase) |
| `Failed to find any textures` | **0** (was 547 wave-0) |
| `TryInsertStatic` atlas-bake NRE | **0 NRE** (4 benign Skullspike mask-size warnings, §4) |
| `Exception filling window` / `DrawAtlas` / `Root level` NRE | **0** |
| `Could not execute post-long-event action` (ResolveIcon NRE) | **7** (6× `BuildableDef.ResolveIcon`, 1× via `Graphic_Linked.MatSingle`; def identities not logged — requester lines absent; see §6) |
| `PlayDataLoader.Loaded==true` | **yes, +4.1 s**, `ThingDefs=3415`, `StatDef/TerrainDef=244/384` |
| `MainMenuDrawer:Init` / `MainMenuOnGUI` frames | **0** — buttons never drew |
| Screenshot (`/tmp/shot-fixed3.png`) | menu BG + audio-spam log window, frozen frame |
| Taps / New Game | not tested (no touch path) |

- The 7 remaining `ResolveIcon` NREs are icon-graphic (`Graphic_Appearances`/
  `Graphic_Linked`) nulls on specific defs, NOT missing files (their textures
  now load). Which defs is unlogged — needs `ContentFinderRequester` context
  or a code-side guard, both outside my ownership.
- Farthest point: `PlayDataLoader.Loaded==true` + menu-background render
  (same as menu-unblock §5, but now with zero texture errors). `MainMenuDrawer`
  never initializes; world-gen/`Root_Play`/map not reached.
- Intermediate confusion avoided: the 09:38/09:58-run analysis (397 missing,
  7 NREs) describes the PRE-casefix wave-2 build; only the 11:59 run (fresh
  install + data push) validates the shipped state. Log-pull flakiness
  (socket-60 past ~300 MB) forced the uninstall/reinstall to get a small
  pullable log — recipe recorded in §6.

## 6. Not tested / next steps

- **Why `MainMenuDrawer.Init` never runs**: no `Init` frame and no exception
  anywhere — it is simply never called in the observed window (likely gated
  behind `LongEventHandler` completion + `UIRoot_Entry` state, or an earlier
  swallowed failure). Needs a code-side probe (owns: Tools/probe sessions).
- **The 7 `ResolveIcon` NRE def identities**: add requester logging or a
  null-guard in `BuildableDef.ResolveIcon` (owns: patchtool/probe sessions).
- **Dismissing the debug-log window**: no touch injection exists
  (agent-device runner fails `xcodebuild build-for-testing`, no provisioning
  profile; devicectl has no touch API — both re-verified this session).
  Options: `LudeonTK.EditWindow_Log` auto-open pref off + grain-verbosity
  trim (owns: probe-code session), or sign the agent-device runner (owns:
  orchestrator/user).
- **Audio** (log window is 100 % `no resolvedGrains` spam): ship WAV→Vorbis
  per `import_manifest.json` audio rows (Odyssey gap ~650 WAVs per
  reimport-pipeline §6 must be filled first); out of scope for this brief.
- **Materials**: `GenDraw`/`MatBases`/`VacuumComponent`/`GravshipController`
  static ctors still throw `ArgumentNullException(source)` — `MatLoader.LoadMat`
  needs `Resources/Materials/*.mat`, but the repo ships only `.shader` stubs
  (owns: materials/shader session). This is now the top content blocker for
  in-game rendering; textures are done.
- Log-pull recipe (measured): `devicectl copy from` fails past ~300 MB
  (socket-60); uninstall + reinstall + `data` re-push yields a <10 MB fresh
  log that pulls cleanly. NOTE: `build_and_run.sh data` timed out once
  (10 min) — retry succeeded; and `launch` after a bare `install` fails
  without the `data` step on fresh installs.
- Unity import of ~8700 textures completed in one pass (~24 s wave-1
  incremental, one full rebuild) — no tiering needed. Total `Textures/`
  footprint: 8683 PNGs / 278 MB on disk; app 489 MB.
