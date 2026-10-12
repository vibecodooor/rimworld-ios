# Menu unblock: first real textures on-device, dialog NRE root-caused

Date: 2026-10-07 (UTC ~09:20-09:45 runs). Device: iPhone Air UDID
<DEVICE_UDID>, iOS 27.0.1, detached devicectl launch, bundle
`com.example.rimworldios.bootstrap`. Unity 2022.3.35f1 IL2CPP ARM64.
Labels: **measured** / **inferred** / **not tested**.
I own ONLY `probes/bootstrap/Assets/Resources/Textures/` (real PNGs added),
no `MenuFix*` code (none needed), and this report. No commit per brief.

## 1. Verdict

**The main-menu background now renders on-device** (Odyssey hero art:
planet + survivor + raven, starfield sky, terrain at bottom — screenshots
`shot-menu1/3/4/5.png` in `$BOOT_TMP`). The per-frame
`Verse.Dialog_MessageBox` NRE from `reports/shaders-real.md` §4 is **gone**:
0 `Exception filling window`, 0 `Root level exception in OnGUI`, 0
`DrawAtlas` NRE in the retrieved new-run log tails. Root cause confirmed
**texture-gated null atlas** (details §2). **The main menu itself is still
not visible/interactive**: the auto-opened debug-log window (audio-grain
spam, `Auto-open is ON`) covers the screen center, and the log tail shows
def loading never reaches rung (e) in the observed window — only 16
`post-long-event` NREs from the atlas-bake path (also texture-gated,
§4). No probe-side null-guard was added: with the NRE gone, a guard would
mask the remaining missing-content errors rather than fix anything.
No taps were possible: agent-device `press` fails on this unsigned-runner
setup (`xcodebuild build-for-testing failed`, no provisioning profile),
and devicectl/idb expose no touch injection (measured).

## 2. Dialog NRE root cause (measured, from prior build's fully-retrieved log)

Step 1 of the brief needed no fresh pull: `bootstrap-shaders3.log`
(280 MB, fully local) contains the FIRST `Exception filling window for
Verse.Dialog_MessageBox` stack at line 4425372:

```
at Verse.Widgets.DrawAtlas (Rect, Texture2D atlas, bool drawTop)   <- NRE here
at Verse.Widgets.ButtonTextWorker (...)
at Verse.Widgets.ButtonText (...)
at Verse.Dialog_MessageBox.DoWindowContents (...)
```

Decompiled `Verse.Widgets` (ilspycmd 11.0, from the shipped
`Assembly-CSharp.dll`): `ButtonTextWorker` unconditionally calls
`DrawButtonGraphic` → `DrawAtlas(rect, ButtonBGAtlas[-Mouseover/-Click])`
when `drawBackground` is true. The static ctor loads those fields via
`ContentFinder<Texture2D>.Get("UI/Widgets/ButtonBG[Mouseover|Click]")`,
which returns **null** when the texture is absent (logs `Could not load`
but does not throw), and `DrawAtlas` dereferences `atlas.width`
(`(float)((Texture)atlas).width * 0.25f`) with no null check → NRE.
The same shape explains the `WindowStackOnGUI` frame (window shadow
border atlas) and the `Root level exception` frames. **All three NRE
sites are null-atlas dereferences, i.e. texture-gated, not code bugs.**
`UI_BackgroundMain.BackgroundOnGUI` additionally logged `null texture
passed to GUI.DrawTexture` (planet texture missing → `GUI.DrawTexture`
warning path, non-fatal).

## 3. Textures shipped (measured)

58 real PNGs copied from `.../rw-pipeline/full/` intermediates
(`import_manifest.json`-resolved, all `source=core`, zero collisions in
this set — every `container` matched exactly one manifest record) to
`Assets/Resources/Textures/<ContentFinder path>.png`, preserving
`Resources.Load` names with exact case:

- Widgets cctor (the NRE fix): `UI/Widgets/ButtonBG`,
  `ButtonBGMouseover`, `ButtonBGClick`, `ButtonSubtleAtlas`, `DropShadow`
  (all 64×64), `UI/Buttons/SliderRail` + `SliderHandle` (24×24).
- Widgets remainder: `CheckOn/Off/Partial`, `RadioButOn/Off`,
  `HSVColorWheel` (128²), `ColorTemperatureExp`, `RangeSlider`,
  `FillChangeArrowLeft/Right`, `RotLeft/Right`, `ArrowLeft/Right`,
  `ConcaveArrowLeft/Right`, `WinExpandWidget`, `TextBGBlack`,
  `FloatMenuOptionBG`, `UI/Overlays/TargetHighlight_Square`,
  `DotHighlight`, `SelectionBracketWhole`, `HighlightAtlas`, `Arrow`,
  `MouseoverBracketTex`, `UI/Misc/AlertFlashArrow`, `Flash`,
  `ScreenCornerShadow`, `UI/Icons/MenuOptionNoIcon`, `Guilty`,
  `UI/Buttons/Copy/Dismiss/Rename/MakeDefault`,
  `UI/Icons/SteamDeck/button_a`, `Things/Mote/InteractionArrow`.
- DevGUI cctor: all 6 `UI/Developer/*` (`Pin`, `Pin-Outline`, `Close`,
  `InspectModeToggle`, `CheckOn`, `CheckOff`).
- Menu art: all 5 `MenuBG_*` (3840×2160 / 4096×2304, ~8-13 MB PNG each),
  `BGPlanet` (4096×2560), `GameTitle`, `LudeonLogoSmall`.
- Pre-existing: `PlaceholderImage.png`, `UI/Misc/BadTexture.png` (kept).

Import: Unity auto-generated `.meta`s (DefaultTexturePlatform + iPhone
override, `textureFormat: -1` = platform default; **RGBA32/ASTC override
from the brief was NOT applied — out of scope for this pass, recorded
in §6**). Unity `BUILD RESULT: Succeeded errors=0`, Xcode
`BUILD SUCCEEDED`, install + detached launch PASS (builds at 05:19 and
05:37 UTC; `Assets/Scenes/Entry.unity` + `ProjectSettings.asset`
fileID churn reverted, working tree clean).

## 4. Device evidence (measured)

- Screenshot `shot-menu1.png` (~90 s after first texture-build launch):
  full-bleed Odyssey menu background + debug-log window (audio-grain
  rows only — zero `MenuBG`/NRE rows). `shot-menu2` (same session,
  later) is md5-identical → frame frozen behind the log window, app
  alive (pid 1298/1304 across runs).
- Screenshot `shot-menu3/4/5`: menu background + styled window chrome
  (drop shadow, button atlases now resolve). `shot-menu4 == shot-menu5`
  md5 (frozen frame again); `shot-menu3` differs from `shot-menu4`
  (log scrolled / second build with +10 GenUI/DevGUI textures).
- Log tail (partial pull, socket-60 flake; 94 k lines of the newest run):
  rungs (a)-(d) hold, `ThingDefs=3415`, **0 `MenuBG_*` errors** (was
  ~18 k each/run), **0 `UI/Widgets/ButtonBG*` errors** (atlas fields
  resolve), 0 Dialog_MessageBox / DrawAtlas / Root-level NRE.
  Remaining: 16 `Could not execute post-long-event action` NREs, all at
  `GlobalTextureAtlasManager.TryInsertStatic(group, texture, mask)` —
  the atlas-bake path inserting still-missing game art (null texture).
  `GenUI`/`TexUI` cctors now **survive** (no `TypeInitializationException`
  for them; missing-texture logs only). Still-failing cctors
  (`GenDraw`, `MatBases`, ...) throw `ArgumentNullException` on missing
  art — expected, content-gated. Unique missing textures in new run:
  1614 paths (WebIcons, Storytellers/Highlight, abilities, codex,
  designators, Things/Terrain game art — the full-import backlog).
- Log-pull flakiness: 4 attempts total (1 pre-build socket-60 with
  partial 290 MB file, 2–3 mid-session timeouts on the 300 MB file).
  Per brief this counts as unretrievable-tail; the analysis above uses
  the 09:20-run prefix + newest-run prefix (both retrieved) — the
  **steady-state frames**, not the tail, carry the NRE verdict either way.

## 5. Farthest point (measured)

`UIRoot_Entry` main-menu background render with styled UI chrome.
`MainMenuDrawer.Init` still throws inside the long event (caught as
`Exception from long event` only in the old build; in the new builds no
`MainMenuDrawer:Init` frame appears at all in the retrieved prefix —
rung (e) `PlayDataLoader.Loaded==true` not observed), so menu buttons
(New Game / Load) never drew and could not be tapped. Taps: not tested
(no touch path — agent-device runner unsigned, devicectl screenshot-only).

## 6. Not tested / next steps

- ASTC/iOS import overrides (brief §2 asked ASTC 6×6/8×8 for MenuBG,
  RGBA32/4×4 for icons): PNGs shipped with Unity-default import;
  MenuBG PNGs are 8–13 MB each on disk. App `Data/` is 34 MB — compressed
  in build, but runtime VRAM for five 4K RGBA textures (~130 MB) risks
  jetsam on the way to New Game. Next: per-folder `TextureImporter`
  platform overrides (iPhone ASTC 8×8 for MenuBG/BGPlanet, 6×6 or
  RGBA32 for ≤128 px UI) + on-device memory measurement.
- Full 8790-texture import (menu-only by design; 1614 missing paths logged).
- Audio (debug-log spam is 100 % `no resolvedGrains`; menu music/SFX absent).
- Closing the debug-log window (needs `EditWindow_Log`/auto-open pref or a
  touch path) to expose the menu buttons; then New Game → world-gen.
- `Tools/`-owned probe code untouched; `tools/transforms/`,
  `tools/shaders/rewrite-batch/` untouched per brief.
