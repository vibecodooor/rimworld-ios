# Patchtool upgrades: T9 (CallAll open-generic skip) + T10 (Steam-dialog skip)

Date: 7 Oct 2026. Owner files: `tools/transforms/emit_patch.cs` (added T9+T10
only; T1-T8 untouched), this report. Game bundle read-only throughout; all runs
on copies under `$RW_WORK/rw-patches/`
(input sha `6d06b881…f1e5d2148`, matches bundle). Labels: **measured** /
**inferred** / **not tested**.

## 1. T9 — skip open generic type definitions in `CallAll`

**Problem (measured):** on-device run shows 1 `ExecutionEngineException` per
`CallAll` (bootstrap.md §3 item 11). Cause: `StaticConstructorOnStartupUtility.CallAll`
(measured decompile, rw-managed copy) iterates
`GenTypes.AllTypesWithAttribute<StaticConstructorOnStartup>()` and calls
`RuntimeHelpers.RunClassConstructor(type.TypeHandle)` on each. The attributed
set contains the OPEN generic definition
`RimWorld.PawnRoleSelectionWidgetBase<RoleType>` (measured: attribute on line 12
of `PawnRoleSelectionWidgetBase.cs`, `public abstract class
PawnRoleSelectionWidgetBase<RoleType>`; only its closed subclasses
`PawnRitualRoleSelectionWidget` / `PawnPsychicRitualRoleSelectionWidget` have
runnable cctors). `RunClassConstructor` on an open definition throws on IL2CPP;
the game's own `catch (Exception) -> Log.Error` contains it, so it is noise —
but it masks real static-ctor errors in the log.

**Patch (measured IL dump of 1.6.4871):** original loop body is
`stloc.1; ldloc.1; callvirt get_TypeHandle; call RunClassConstructor` inside a
`catch(Exception)` try (0x1F-0x2C) nested in the enumerator `finally`. T9
injects between the store and the handle load:
`ldloc.1; callvirt Type.get_IsGenericTypeDefinition; brfalse.s <run>; br <MoveNext>`.
One subtlety found by the DLL-level verifier (not by inspection): the insertion
point sits exactly on the old `TryStart`, so the guard initially landed OUTSIDE
the try; the transform re-points the catch's `TryStart` at the guard, so a guard
failure logs as a static-ctor error instead of escaping `CallAll`. Patched IL
verified by dump: `001E stloc.1 / 001F ldloc.1 / 0020 callvirt
get_IsGenericTypeDefinition / 0025 brfalse.s 0029 / 0027 br MoveNext-call`.

**Identity checks (fail closed):** `AllTypesWithAttribute` + `RunClassConstructor`
(System.Runtime.CompilerServices.RuntimeHelpers) + `catch(System.Exception)`
all required; `stloc.1; ldloc.1; get_TypeHandle` anchor required; enumerator
`MoveNext` (over `Enumerator<System.Type>`) required as the skip target.
Idempotence: presence of any `get_IsGenericTypeDefinition` call in the method
=> `ok-noop`. `--force` re-run from pristine input is byte-identical to the
first run (sha `84241059…fdd2e`, measured).

## 2. T10 — skip the SteamClientMissing dialog (Init-branch patch chosen)

**Decision: option 2 of steam_dialog_skip.md (NOP the dialog branch in
`UIRoot_Entry.Init`), NOT option 1 (`initializedInt=true` in the T2 stub).**

**Why (source audit, measured against the rw-managed decompile of 1.6.4871 —
this is the §2 verification the task required):** `Initialized=true` with no
native `steam_api` activates UNGUARDED native calls on hot paths, not just the
dialog:

| Site | Guard under `Initialized=true` | Verdict |
|---|---|---|
| `Prefs.Init` → `LanguageDatabase.SystemLanguageFolderName` → `SteamApps.GetCurrentGameLanguage()` | unguarded once inside the branch; runs on EVERY fresh-install launch | **unsafe** |
| `ModLister.RebuildModList` → `WorkshopItems.EnsureInit/RebuildItemsList` → `SteamUGC.GetNumSubscribedItems/GetSubscribedItems` | no try/catch at `RebuildItemsList` level; runs during mod list build | **unsafe** |
| `VersionControl` per-frame overlay → `SteamUtility.SteamPersonaName` → `SteamFriends.GetPersonaName()` | unguarded once inside `Initialized`; per-frame | **unsafe** |
| `SteamUtility.OpenUrl` → `SteamUtils.IsOverlayEnabled` + `ActivateGameOverlayToWebPage` | `IsOverlayEnabled` false without native init ⇒ falls back to `Application.OpenURL`; workshop-page buttons degrade to browser URLs | safe either way |
| `ScreenshotTaker.TakeShot` → `SteamUtils.IsOverlayEnabled` | same `IsOverlayEnabled` gate; falls back to `TakeNonSteamShot`, and the Steam path itself is try/catch'd | safe either way |
| `ModLister.TryAddMod` DLC check → `SteamApps.BIsDlcInstalled` | try/catch(Exception)→Log.Error, keeps row on throw — correct outcome only by accident, plus log spam per official mod | undesirable |
| `WorkshopItemHook.SendSteamDetailsQuery`, `Page_ScenarioEditor/ModsConfig` workshop UI | button-gated or early-return | safe either way |

`Initialized=false` (T2 as-is) is the behavior verified on-device through menu
draw; the branch patch preserves it at every site above and skips only the
dialog. Blast radius is 2 instructions.

**Patch (measured IL):** `UIRoot_Entry.Init` confirmed exactly per
steam_dialog_skip.md (`call get_Initialized; brtrue.s ->IL_008F(ret)`;
`ldstr "SteamClientMissing"` follows; `VersionUpdateDialogIfNecessary` call
precedes). T10 NOPs the `get_Initialized` call and rewrites `brtrue.s→br.s` to
the same ret epilogue. Dialog-construction IL is retained but unreachable — the
identical shape the game takes when Steam IS present. Patched dump verified:
`0020 nop / 0021 br.s ->IL_008B / 0023 ldstr "SteamClientMissing" … 008B ret`.
T2 confirmed unchanged (still bare `ret`). Identity checks: `get_Initialized`
immediately followed by `brtrue(.s)` targeting a `ret`; `VersionUpdateDialog`
call before + `"SteamClientMissing"` ldstr after required. Idempotence: no
`get_Initialized` call + unconditional `br` to `ret` => `ok-noop`.

**T1-T8 status:** no changes needed; all 8 still report `ok-patched` from
pristine input alongside T9+T10. Nothing in T1-T8 blocked or interacted with
the new transforms.

## 3. DLL-level validation (all measured, no Unity/device)

- patchtool builds clean (0 errors; 8 pre-existing nullable warnings, none new).
- Fresh bundle copy → all 10 `ok-patched`; output sha `84241059…fdd2e`
  (15,765,504 bytes); `.patchlog.json` has all 10 entries.
- Cecil re-read: 89,791 method bodies, **0 bad**; EH tables parse (incl. the
  re-pointed T9 try).
- `System.Private.CoreLib`: 0 assembly refs + 0 raw bytes (existing scrub).
- Idempotence: re-run on patched DLL skips all 10 (`already applied`), output
  byte-identical (`cmp` clean); `--force` from pristine input reproduces the
  same sha.
- Desktop harness (`verify_harness.cs`, H1-H4, run from a scratch csproj —
  `harness.csproj` does not exist in-repo): **ALL PASSED**. Plus a T9 guard
  truth-table sim (`IsGenericTypeDefinition`: open def skipped, closed generic
  + plain type run; `ran=2 skipped=1`).

## 4. Device-test plan (for the probe session — not tested)

1. Build the 10-transform DLL (sha above) into the bootstrap project; Unity
   export + Xcode build must succeed with no new IL2CPP/linker complaints
   (T9 adds only a `callvirt` on `System.Type`; T10 removes a call).
2. Detached launch, full corpus: expect rung (e) unchanged, `ThingDefs=3415`,
   0 `Exception loading def`, and the known `ExecutionEngineException` count
   dropping from 1 to **0** per `CallAll` (grep `bootstrap.log`).
3. Fresh install (`Documents/iOSGameData` + prefs wiped): expect **no**
   `Dialog_MessageBox` on `WindowStack` in any diag poll with DiagMenu F2
   disabled/removed, and main menu rendering without probe-side dismissal.
4. Positive control per steam_dialog_skip.md acceptance: raise a deliberate
   test `Dialog_MessageBox` and confirm it still displays (T10 only bypasses
   the Steam branch; F2's global swallow must be gone).
5. Regression: `Prefs.Init` language selection, ModLister DLC rows, version
   overlay — all should behave exactly as the T2-verified build (Initialized
   false path), since T10 changes none of those call sites.
