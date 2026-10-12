# Steam-dialog skip (durable patchtool design — NOT implemented)

Date: 2026-10-07. Status: design only; `tools/transforms/emit_patch.cs` is
owned by another session — do NOT implement there.

## Why probe-side dismissal is temporary

`DiagMenu.cs` F2 dismisses `Dialog_MessageBox` per-poll via
`WindowStack.TryRemove` (= pressing Ignore). Measured side effect: it
auto-dismisses **any** future real `Dialog_MessageBox`, hiding signal. The
dialog reopens on EVERY launch because the T2 steam stub
(`SteamManager.InitIfNeeded` → bare `ret`, verified by IL dump: method body
is a single `ret`) leaves `initializedInt=false` forever.

## What to patch (verified by IL dump of 1.6.4871 Assembly-CSharp)

Method: `Verse.UIRoot_Entry.Init()` — exact IL shape:

```
IL_0000: ldarg.0
IL_0001: call System.Void Verse.UIRoot::Init()
IL_0006: newobj System.Void RimWorld.UI_BackgroundMain::.ctor()
IL_000b: stsfld ... UIMenuBackgroundManager::background
IL_0010: call System.Void RimWorld.MainMenuDrawer::Init()
IL_0015: call System.Boolean Verse.QuickStarter::CheckQuickStart()
IL_001a: pop
IL_001b: call ... VersionUpdateDialogMaker::CreateVersionUpdateDialogIfNecessary()
IL_0020: call System.Boolean Verse.Steam.SteamManager::get_Initialized()
IL_0025: brtrue.s IL_008f            <-- branch to patch target region
IL_0027: ldstr "SteamClientMissing"  <-- dialog construction starts
... Translator/Quit-action/Ignore-label/Dialog_MessageBox ctor ...
IL_0084: call ... WindowStack::Add ...
IL_008f: ret
```

`get_Initialized()` is a trivial getter over static bool
`initializedInt` (`ldsfld ...; ret`). The Quit button action
(`UIRoot_Entry/<>c.<Init>b__2_0`) is just `Application.Quit()`.

## Options (preferred first)

1. **Make the T2 steam stub set `initializedInt=true`.** One-field store at
   the end of the existing `InitIfNeeded → ret` stub body. Effect: game
   believes Steam is present; dialog branch never taken; `get_Initialized()`
   true everywhere else too (workshop calls etc. — audit those call sites
   before choosing this; e.g. `SteamUtility.OpenSteamWorkshopPage` from the
   scenario page button would then attempt real Steam API calls through the
   stubbed `libsteam_api` — currently a stub dylib, so calls fail soft or
   throw; verify).
2. **NOP the dialog branch in `UIRoot_Entry.Init`.** Replace
   `IL_0020..IL_0025` (`call get_Initialized; brtrue.s IL_008f`) with
   `br.s IL_008f`, or delete `IL_0027..IL_008a` (dialog construction + Add)
   leaving a direct fall-through to `ret`. Narrower blast radius than (1)
   — only the dialog is skipped, `Initialized` stays false elsewhere — but
   touches a branch target shared with the method epilogue; verify offsets.
3. **Guard on a probe-set flag** (e.g. skip only when a marker file/API says
   Steam was deliberately stubbed). Most machinery, least risk of masking a
   genuine Steam failure on other builds.

## Acceptance

Fresh install → launch → no `Dialog_MessageBox` on `WindowStack` in any
diag poll, main menu draws, and (unlike F2) a *deliberately raised* test
`Dialog_MessageBox` still displays.
