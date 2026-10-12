# New Colony drive: main menu → world-gen complete on iPhone (TapDriver)

Date: 2026-10-07 (~12:53-13:03 UTC). Device: iPhone Air UDID
<DEVICE_UDID>, iOS 27.0.1, detached devicectl launch, bundle
`com.example.rimworldios.bootstrap`, build via `probes/bootstrap/`
(unity → repatch_ios → xcode → install → data → launch → pull).
I own ONLY `probes/bootstrap/Assets/Scripts/TapDriver*`,
`tools/transforms/steam_dialog_skip.md`, and this report. Game bundle
READ-ONLY. No commit per brief. Labels: **measured** / **inferred** /
**not tested**.

## 1. Verdict

**Farthest rung: (d) world-gen completes** — `Find.World` is a real
`RimWorld.Planet.World` with 295,732 tiles, and the post-gen
`Page_SelectStartingSite` opens on the WindowStack. **Top blocker for (e):
the 3D world view renders BLACK — screenshots after world-gen are a uniform
(26,26,31) field**, and the log is dominated by a per-frame
`WorldComponent_GravshipController` static-constructor failure
(`MatLoader.LoadMat("Misc/IndoorMaskGravship")` → null → NRE in
`MaterialAllocator.Create`), which also breaks the post-gen long-event
chain and spams ~9k Root-level exceptions. Screenshots are the ground
truth: the planet is simulated but not visible, so tile selection / embark
(rung e) was not attempted.

## 2. TapDriver design (measured, `TapDriver.cs`)

No external touch path exists (agent-device unsigned, devicectl
screenshot-only), so taps come from INSIDE the app. RimWorld's UI is all
OnGUI; Unity has no Input simulation on device and `Event.current`
injection is impossible headless. Approach (a) — call the button ACTION
methods directly — is both primary and fallback. All call chains verified
by IL dump (Mono.Cecil) of the shipped 1.6.4871 Assembly-CSharp:

- New Colony button = `MainMenuDrawer/<>c.<DoMainMenuControls>b__24_8` =
  `WindowStack.Add(new Page_SelectScenario())`. Driver does exactly this.
- Page flow = the Next-button path `if (CanDoNext()) DoNext()` per page.
  `CanDoNext`/`DoNext` are Family (protected) on `RimWorld.Page` → invoked
  via reflection (`BindingFlags.Instance|NonPublic|Public`).
- Scenario Next: `Page_SelectScenario.CanDoNext` calls static
  `BeginScenarioConfiguration(scen, page)` (verified IL): `Game.ClearCaches`,
  `new Game`, `new GameInitData`, `Game.Scenario=scen`, `PreConfigure`,
  `startedFromEntry=true`, `GetFirstConfigPage()` → builds
  `[SelectStoryteller, CreateWorldParams, (+SelectStartingSite if no
  surface-layer scenpart), (+ChooseIdeoPreset if Ideology), ...scenpart
  pages]`, `PageUtility.StitchedPages`, sets last page's
  `nextAct=InitGameStart`. Then `DoNext` (base, verified IL) pushes `.next`
  and closes self.
- Storyteller Next: driver fills defaults probe-side
  (storyteller=Cassandra/PreOpen default kept, difficulty null→Rough +
  `new Difficulty(Rough)`, `permadeathChosen=true, permadeath=false`),
  then `CanDoNext` (commits `Game.storyteller=new Storyteller(...)`,
  verified IL) + `DoNext`.
- World-params Next: `Page_CreateWorldParams.CanDoNext` **queues the
  `GeneratingWorld` long event and returns FALSE** (verified IL), so the
  real Next button does nothing on first press — the queued action calls
  `WorldGenerator.GenerateWorld(...)`, then `ExecuteWhenFinished(b__20_1)`
  opens the next page (`Page_SelectStartingSite`) + `RegenerateAllLayersNow`
  (verified IL). Driver calls `CanDoNext` once, does NOT call `DoNext`
  (nothing to push — the event opens it), and polls `AnyEventNowOrWaiting`
  + `Find.World`.
- Attempts per failure: scenario-stall 2 (v1 called `CanDoNext` without
  `DoNext` — pages link but never open, caught from log `wins` stuck at
  `[Page_SelectScenario,ImmediateWindow]`; v2 adds `DoNext`), build errors 2
  (editor-stub namespace CS0246, Family-access CS0122 → reflection; both
  device-irrelevant). Approaches (b) Verse-level mouse/Event injection and
  (c) rect-based synthetic clicks capped at 0 attempts each: (b) impossible
  headless, (c) strictly more fragile than (a) for identical coverage.

## 3. Device evidence (measured)

Run 12:57:41Z (`tapdriver.log`, full pull; `bootstrap.log` only partial —
30 MB socket-60 truncation per full-textures §6 recipe):

| Rung | Result + ref |
|---|---|
| (a) New Colony page opens | **yes** 12:57:50, `wins=[Page_SelectScenario]`, `curScen='Crashlanded'` (PreOpen `EnsureValidSelection` default; no probe choice needed) |
| (b) storyteller + defaults | **yes** 12:57:54–58: `Page_SelectStoryteller` opens; pre=`Cassandra/<null>`; filled Rough + permadeathChosen; `CanDoNext=True`, `Game.storyteller=Cassandra`; `Page_CreateWorldParams` opens, `seedString='sandal'` (Reset defaults) |
| (c) world-gen starts | **yes** 12:58:00: `CanDoNext=False, anyWait=True` (matches IL); `GeneratingWorld` async event runs ~6 s (mem 217→375 MB) |
| (d) world-gen completes | **yes** 12:58:06: `anyWait=False`, `Find.World=RimWorld.Planet.World`, `tiles=295732`, `wins=[Page_CreateWorldParams,Page_SelectStartingSite,ImmediateWindow]` |
| (e) embark/map-gen | **not attempted** — screen black (below), starting-site page state not driven |

Screenshots (ground truth):

- `/tmp/shot-tap1.png` (12:55, v1 build): **scenario select fully renders**
  — "Choose scenario" panel, Crashlanded/Lost Tribe/Rich Explorer/Naked
  Brutality/Mechanitor/Sanguophage/Anomaly/Gravship rows, Crashlanded info
  text right, Back/Scenario editor/Next buttons. Proves IMGUI pages draw on
  device. (v1 never advanced past this: no `DoNext`.)
- `/tmp/shot-tap2/3/4/5.png` (12:58–13:03, v2): **uniform (26,26,31),
  pixel-identical full-frame** — measured mean=max=(26,26,31) over sampled
  pixels, no status bar, no lock-screen clock. **Inferred**: not auto-lock
  (lock screen would show clock/date); the game is rendering *something*
  every frame (the exception spam is inside Root Update/OnGUI), but the
  world camera/planet layer outputs nothing visible. The menu background
  rendered fine 10 min earlier, so this is specific to the world/planet
  view, not a global present-path break.

## 4. Blocker detail: GravshipController material NRE (measured)

- First fault 12:58:00.638 on the world-gen worker thread (t39):
  `Could not instantiate a WorldComponent of type
  Verse.WorldComponent_GravshipController: TargetInvocationException ←
  TypeInitializationException ← ArgumentNullException(source)` at
  `MaterialAllocator.Create ← MatLoader.LoadMat ← cctor`.
- cctor IL: `LoadMat("Misc/IndoorMaskGravship" / "Misc/IndoorMaskTerrain-
  Curtain" / "Misc/GravshipMaskTerrainCurtain", -1)`. `LoadMat` IL:
  `Resources.Load("Materials/"+path)` → null → `Log.Warning("Could not
  load material ...")` → `MaterialAllocator.Create(null)` → NRE.
  `Misc/IndoorMaskGravship` is the FIRST of the three, so it throws first.
- `bootstrap.log` already shows 217× `Could not load material ...` warnings
  from boot (full-textures §6 materials gap: repo ships only `.shader`
  stubs, no `Resources/Materials/*.mat`). The world-gen thread hit is the
  first one that is FATAL-by-position (inside a cctor → poisons the type;
  every later use throws `TypeInitializationException`).
- Cascade (measured): `ExecuteWhenFinished` post-gen action fails with the
  same cctor exception (`Could not execute post-long-event action`,
  12:58:05) — yet the starting-site page still opened (driver-observed
  `wins` count=3 includes `Page_SelectStartingSite`); then **9040 further
  `Root level exception in Update/OnGUI`** with the identical cctor stack
  through end of log — i.e. **every frame throws before drawing the world**.
  That per-frame throw is the best-supported cause of the black screen
  (world view never gets to draw), though **not proven**: it could also be
  a missing planet shader/layer path that would stay black even with the
  NRE fixed.
- Fix what's fixable probe-side: **nothing further probe-side** — cctor
  static fields are `InitOnly`, `MaterialAllocator.Create` is game code, and
  swallowing per-frame Root exceptions is out of scope. Documented for the
  materials/shader session: ship `Misc/IndoorMaskGravship`,
  `Misc/IndoorMaskTerrainCurtain`, `Misc/GravshipMaskTerrainCurtain` (and
  the other 217 missing `Materials/*`) or null-guard `LoadMat`/`Create`.
  Odyssey content (gravships) makes this hit even a Crashlanded start.
- Exact missing-material paths: see §4 list + `bootstrap-tap.log`
  (30 MB partial pull; full log needs the uninstall/reinstall small-log
  recipe). Audio (`EntrySong.clip=null`, grain spam) confirmed cosmetic —
  world-gen completed through it.

## 5. Steam-dialog skip design (new file, not implemented)

`tools/transforms/steam_dialog_skip.md`: which `UIRoot_Entry.Init` branch
to patch (exact method + IL shape: `call get_Initialized / brtrue.s
IL_008f` + dialog construction `IL_0027..IL_008a`), why probe-side F2
dismissal is temporary (auto-dismisses any real future MessageBox; dialog
reopens every launch because the T2 `InitIfNeeded → ret` stub leaves
`initializedInt=false`). Preferred option: stub sets `initializedInt=true`;
alternatives + acceptance listed. `emit_patch.cs` untouched (other session
owns it).

## 6. Not tested

Rung (e) embark/map-gen, `Root_Play`, save/load, touch input on the new
pages (driver bypasses touch by construction — real touch still has no
path), audio, planet render after a materials fix, `Page_SelectStartingSite`
tile selection (a `SelectedTile` default may exist; not probed), ideo
preset page (Ideology active → `Page_ChooseIdeoPreset` is in the stitched
chain AFTER starting-site per `GetFirstConfigPage` IL; never reached).
