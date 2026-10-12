# Menu-init probe: WHY MainMenuDrawer.Init never ran (solved on-device)

Date: 2026-10-07 (~12:30-12:40 UTC). Device: iPhone Air UDID
<DEVICE_UDID>, iOS 27.0.1, detached devicectl launch, bundle
`com.example.rimworldios.bootstrap`, build via `probes/bootstrap/build_and_run.sh`
(unity → repatch → xcode → install → data → launch → pull).
I own ONLY `probes/bootstrap/Assets/Scripts/Diag*`, and this report.
No commit per brief. Labels: **measured** / **inferred** / **not tested**.

## 1. Verdict

**`MainMenuDrawer.Init` DID run all along — it was never the stall.**
The buttons were gated by a `Dialog_MessageBox` (the `UIRoot_Entry.Init`
"SteamClientMissing" Quit/Ignore dialog) sitting on the Dialog layer:
`UIRoot_Entry.ShouldDoMainMenu` returns false while any Dialog-layer
non-debug window is open, so `MainMenuOnGUI` never ran. The T2 steam-stub
(`SteamManager.InitIfNeeded` → `ret`) leaves `Initialized=false` forever,
so this dialog opens on EVERY launch. Dismissing it probe-side (= Ignore)
draws the full main menu: **Tutorial / New colony / Options / Mods /
Credits / Quit to OS + weblinks + language button + expansion icons all
render** (`/tmp/shot-diag3.png`, 12:40 UTC). The prior brief's "0 frames"
marker (`MainMenuDrawer:Init` log string) does not exist in the game code —
`Init()` logs nothing; the correct signal is `MainMenuOnGUI` frames, which
were suppressed by design while the dialog was up.

## 2. Diagnostics added (measured)

`probes/bootstrap/Assets/Scripts/DiagMenu.cs` (new; `BootstrapLauncher`
attaches it at Awake; editor builds get an empty stub because the game
assembly is an iOS-only plugin). Polls 1/s after `PlayDataLoader.Loaded`,
writes `[DIAG]` lines to `Documents/bootstrap.log`:

- `LongEventHandler`: `currentEvent` (text/key/async/displayed/hasAction/level),
  queue count, event thread state, `toExecuteWhenFinished` count+flag,
  `AnyEventNowOrWaiting`, `ShouldWaitForEvent` (all via reflection on privates).
- `UIRoot_Entry`: `root.uiRoot` type; `Find.WindowStack` contents (type+layer).
- `MainMenuDrawer` cctor check: read private static `anyMapFiles`; readable ⇒
  static constructor (which runs `ContentFinder` texture loads) completed.
- `StaticConstructorOnStartupUtility.coreStaticAssetsLoaded`,
  `KeyBindingDefOf.Cancel` null check, `SongDefOf.EntrySong.clip`,
  `UIMenuBackgroundManager.background` type.
- Fixes: **F1** sets `EditWindow_Log.canAutoOpen/wantsToOpen=false` and closes
  any open log window; **F2** (per-poll) logs + dismisses `Dialog_MessageBox`
  via `WindowStack.TryRemove` (= pressing Ignore).

## 3. Stall evidence (measured, `/tmp/bootstrap-diag2.log` pre-fix run)

| Poll | `currentEvent` | queue | `uiRoot` | windows | `mm` cctor | `callAllDone` |
|---|---|---|---|---|---|---|
| #1 | `InitializingInterface` sync, `hasAction=True` | 0 | null | none | ok | True |
| #2+ | null | 0 | `UIRoot_Entry` | **1× `Dialog_MessageBox/Dialog`** | ok | True |

`AnyEventNowOrWaiting=False`, `ShouldWaitForEvent=False`,
`KeyBindingDefOf.Cancel` bound, `EntrySong.clip=null` (no audio shipped —
causes only log spam + silent music path, not a block), `background=
UI_BackgroundMain`. So: the `InitializingInterface` sync event RAN
(`uiRoot` constructed, `uiRoot.Init()` executed: bg set, `MainMenuDrawer`
cctor ok); nothing is stuck in any queue. The single open window is the
gate. Its open stack (fixed3 log): `Window.PostOpen ← Root.<Start>b__10_0
← UpdateCurrentSynchronousEvent` = inside the InitializingInterface action,
matching the two `UIRoot_Entry.Init` candidates (Steam dialog, version-
update dialog). Steam dialog confirmed by elimination: T2 forces
`Initialized=false`; `LastPlayedVersion` file absent on fresh install ⇒
`Version==null` ⇒ version dialog skipped (`CreateVersionUpdateDialogIfNecessary`
requires `Version != null`). Dialog text was unread (`<nullmsg>` — probe
read field `message`; actual field is public `text`; fixed after the run).

## 4. Fixes applied probe-side (measured)

- F1 (log window): `canAutoOpen=false` + `wantsToOpen=false` + close-open.
  Measured: **no `EditWindow_Log` in any post-fix screenshot**; log-window
  spam no longer covers the screen. Audio-grain `Log.Error` spam itself is
  unchanged (game-code `AudioGrain_Clip.GetResolvedGrains` error path; cannot
  be stubbed probe-side without touching the patched assembly — out of scope).
- F2 (dialog dismiss, first attempt in `ApplyFixes`): **failed** — `ApplyFixes`
  runs once on the first post-`Loaded` poll, but the dialog opens one second
  later inside the still-running `InitializingInterface` sync event. Moved F2
  to the per-poll path: measured `F2 dismissing Dialog_MessageBox` at
  12:38:14, `wins=count=0 []` on every poll after.
- Attempt counts per failure line: dialog-gate 2 (once-only fix → per-poll
  fix); log-window 1; build errors 3 (all editor-visibility `#if` shaping,
  not device behavior).

## 5. Device result after fix (measured, `/tmp/bootstrap-diag3.log` + `/tmp/shot-diag3.png`)

- New run 12:38: dialog dismissed, `wins=0`, **zero `Root level exception`
  in OnGUI/Update, zero `Exception filling/ticking window`** in the whole
  segment (24 k lines) — the OnGUI path is clean.
- `MainMenuDrawer: 3` hits are only the diag cctor lines; `MainMenuOnGUI`/
  `DoMainMenuControls` log strings still 0 because **the game never logs
  those method names** (the brief's marker does not exist in decompiled
  `MainMenuDrawer.cs` — verified: methods `Init`, `MainMenuOnGUI`,
  `DoMainMenuControls` contain no `Log` calls). The ground truth is the
  screenshot: **all menu buttons, weblinks, English button, expansion icons
  (Royalty/Ideology/Biotech/Anomaly/Odyssey), title art, menu BG, and version
  corner text render**. Farthest point: interactive main menu (visual;
  taps not tested — no touch path, same constraint as before).
- Remaining (not blocking menu): 7 `BuildableDef.ResolveIcon` NREs
  (`Graphic_Appearances`/`Graphic_Linked.MatSingle` nulls; def identities
  still unlogged — needs patchtool-side requester logging, out of scope);
  ~40 `Error in static constructor` material/weather/overlay lines (missing
  `Resources/Materials/*.mat` — materials session's scope); `EntrySong.clip=
  null` (no audio shipped); 1262 audio-grain errors (cosmetic now that F1
  keeps the log window shut).

## 6. Notes / follow-ups (inferred unless noted)

- Durable fix belongs in the patchtool (owns: transforms session), not the
  probe: skip the Steam-missing dialog when Steam was deliberately stubbed
  (e.g. patch `UIRoot_Entry.Init`'s `if (!SteamManager.Initialized)` or make
  the stub set `initializedInt=true`). The probe F2 dismissal is a
  diagnostic workaround — it also auto-dismisses any future real
  `Dialog_MessageBox`, which would hide signal.
- `MainMenuDrawer.Init` sets `BackgroundMain.overrideBGImage` from
  `Prefs.BackgroundImageExpansion` — worked (Odyssey BG rendered).
- Reverted unrelated build churn before finishing (`Entry.unity`,
  `ProjectSettings.asset` iPhone defines); working tree now holds only
  `BootstrapLauncher.cs` (M), `DiagMenu.cs` (+meta) (??).
- Not tested: taps / New colony flow, `Root_Play`, save/load, audio, real
  materials/shaders, why `SongDefOf.EntrySong.clip` is null vs `SongDef`
  `ExecuteWhenFinished` audio path (expected: no audio content shipped).
