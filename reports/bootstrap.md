# Bootstrap probe: owned `Assembly-CSharp` on a physical iPhone

Date: 7 Oct 2026. Device: <device>, iPhone Air (iPhone18,4, A19 Pro), iOS 27.0.1.
Unity 2022.3.35f1 IL2CPP ARM64, Xcode 27.1 (`libGameAssembly.a` 2.6 GB), bundle `com.example.rimworldios.bootstrap`.
Project: `probes/bootstrap/`. Labels: **measured** / **inferred** / **not tested**.

Rebuild note (8 Oct 2026, reconcile session): the fixed `tools/transforms` patchtool output
(sha `9796eba2...`, all 8 `ok-patched`, 0 `System.Private.CoreLib` bytes, deterministic across
runs) was installed as `Assets/Plugins/Game/Assembly-CSharp.dll`, `tools/fixref/` deleted as
redundant, and rung (e) re-confirmed on-device with that DLL **without any post-fix step**.
The AotSeeds A/B was also run: seeds are **not needed**. Details §3 items 10-11, §4, §5.

## 1. Verdict

**All five rungs (a)-(e) reached on-device with the current build: the owned game assembly loads,
`Root_Entry.Start` runs, `CheckGlobalInit` completes, `PlayDataLoader` starts def loading via the
legacy deserializer, and def loading completes.**
Launched detached via `devicectl` (no debugger). All measured on the iPhone Air.

| Rung | Result | Evidence (device log `Documents/bootstrap.log`, retrieved with devicectl) |
|---|---|---|
| (a) assembly loads, no TypeLoad | PASS | `Assembly-CSharp, Version=1.6.9676.17924 types=16153` via `GetTypes()` without `ReflectionTypeLoadException`; `AotSeeds.Touch()` ok |
| (b) `Root_Entry.Start` | PASS | `musicManagerEntry` set at +0.2 s (that field is assigned at the end of `Root_Entry.Start`) |
| (c) `CheckGlobalInit` (Steam stub, Prefs) | PASS | `globalInitDone=true` at +0.2 s; no Steam quit; `Prefs.Init` ran |
| (d) `PlayDataLoader` starts, which deserializer | PASS | async long event at +1.2 s; device stacks show `DirectXmlLoader.DefFromNode -> DirectXmlToObject.ObjectFromXmlReflection -> ObjectFromXml<T>` (1,846 `DefFromNode` hits in the log); **0** frames of `DirectXmlToObjectNew` in any log => T1 legacy path is the one that runs |
| (e) def loading completes | PASS (re-confirmed 8 Oct with fixed-tool DLL sha `9796eba2...`, no fixref; full corpus 1,672 XML, `ThingDefs=3415`, 0 `Exception loading def`) | `PlayDataLoader.Loaded==true` at +4.3 s (seeds build) and +4.4/+4.6 s (no-seeds A/B builds); `StatDef/TerrainDef=244/384`, heap ~200-225 MB |

Expected content-gated failures after (e) (logged, no crash; counts from run 9, ~260 k log lines): no textures/real shaders/audio yet —
`Could not load Texture2D/Material` errors, `MatFrom with null sourceTex` (1.8 k), static-ctor cascades
(`TexUI`, `Widgets`, `GenUI`, `MatBases`, `GenDraw` via `MaterialAllocator.Create(null)`), ~3.8 k
`Could not execute post-long-event action` NREs in `Graphic_*/TryInsertIntoAtlas` + `BuildableDef.ResolveIcon`,
`Collection cannot init` (no textures at path), `MusicManagerEntry.StartPlaying` NRE (no audio). Screenshot shows clear colour only. Per brief, content
work was out of scope: these were logged, not fixed. Notably: **0 `Exception loading def`** in run 9 — the 109 stub shaders on disk
(`Assets/Resources/Materials/`, sibling session's work) resolve `ShaderDatabase.LoadShader` lookups, so the
`BaseContent`/`GenUI` static ctors survive def construction; the UI-path static-ctor failures (`TexUI`,
`Widgets` from `OnGUI`) are the separate missing-material cascade in item 9.

## 2. Biggest finding

**The T6 `$$ConvertBoxed` helper design was unshippable three times over, and each failure surfaced at a
different stage of the Unity pipeline** (API updater NRE -> UnityLinker NRE -> Xcode link `Undefined symbols`
`_gshared`). The previous session's `fixref` post-fix masked this by rewriting the DLL outside the tool.
The durable fix was to redesign T6 inside `tools/transforms/emit_patch.cs` (no `MakeGenericMethod`, no
generic-instance `ldtoken`, no `GenericInstanceMethod`, no static generic field — details §3 items 4-7), plus
two hygiene fixes the build exposed (T7 nested-type duplicate key; `typeof()` binding `System.Private.CoreLib`).
With those in, the stock tool output builds end-to-end (Unity export PASS, Xcode `BUILD SUCCEEDED`, install +
detached launch PASS) and the legacy deserializer runs the whole vanilla+DLC def set on-device.

## 3. Every exception / failure and its fix (in order encountered)

Build chain for reference: patchtool (all 8 transforms from pristine DLL) -> Unity export (`unity-build*.log`)
-> `repatch_ios.sh` -> xcodebuild (`xcode*.log`) -> devicectl install/launch (`run1.log` console) ->
`bootstrap.log` retrieved from app container.

| # | Stage | Failure (measured) | Root cause | Fix |
|---|---|---|---|---|
| 1 | Unity compile | `error CS0234: 'StatDef' does not exist in namespace 'Verse'` (prior session's leftover) | `BootstrapLauncher.SafeCount` used `Verse.StatDef`; the type is `RimWorld.StatDef` (measured in decompiled sources) | one-line namespace fix in owned `Assets/Scripts/BootstrapLauncher.cs` |
| 2 | Xcode link | `Undefined symbols ... GenericConverter_$$ConvertBoxed<Enum,Int32>..._gshared` x4 | T6 `GenerateFunc` bound `$$ConvertBoxed<In,Out>` via `MethodBase.GetMethodFromHandle + MakeGenericMethod + Delegate.CreateDelegate`. IL2CPP emits the shared method bodies but the Xcode link can't resolve the 4 enum/int `gshared` instantiations when reachable only by reflection | T6 redesign #1: `ConverterCache<In,Out>` nested type + `Boxed(object)->object` wrapper, `GenerateFunc` returns cached delegate via `ldftn/newobj` |
| 3 | Unity import (API updater) | `Unable to update Assembly-CSharp.dll (Error=131)`, `SignatureReader.GetGenericParameter` NRE | new T6 `impl` static field `Func<InType,OutType>` on the generic `ConverterCache` — field signature over the nested type's own generic params, which Cecil 0.11.5-era readers can't resolve | T6 redesign #2: field-free cache (no static field; result cached in pre-existing `StaticGenericCache<>.cachedFunc`), lazy init inside `GenerateFunc` |
| 4 | UnityLinker | `Fatal error ... LinkerFatalError ... GetGenericParameter NRE` at `ResolveFromAssemblyStep.MarkType -> ReadField` | remaining generic-context hazards: `GenericInstanceMethod Boxed<In,Out>` call inside `Boxed`, generic `ldftn Boxed<,>` in `GenerateFunc` | T6 redesign #3: inline `Enum.ToObject/Convert.ChangeType` into non-generic `Boxed` (type-level `ldtoken` only); bind `ldftn` through instantiated declaring type, no `GenericInstanceMethod` anywhere |
| 5 | UnityLinker | `IL1005 ... GetOrCreateTileFactoryMethod ... Failed to resolve assembly System.Private.CoreLib 10.0.0.0` | T6/T7/T8 used `m.ImportReference(typeof(...))` under dotnet 10, binding member refs to the host `System.Private.CoreLib` instead of the game's `mscorlib` 4.0 | new `Program.FwType/FwMethod`: resolve ALL framework members from the game's referenced assemblies; removed every `typeof()`-based import from T6/T7/T8 (T3's `byte[]` local too) |
| 6 | IL2CPP conversion | `ArgumentException: duplicate key RimWorld.Planet.PlanetLayer/$$TileFactoryClosure` | T7 injected a nested closure type; Burst ILPP later injects its own nested types into `PlanetLayer`, shifting TypeDef RIDs so the closure reads back twice (verified: stripped DLL has 1 closure, IL2CPP sees 2) | T7 redesign: no nested type at all |
| 7 | IL2CPP conversion x3 | `InvalidOperationException: Stack empty` in `StackStateBuilder` for `GetOrCreateTileFactoryMethod`, three shapes in a row: (i) `ldnull; ldftn static; newobj Func<>`, (ii) `CreateDelegate + ldtoken Func<concrete>`, (iii) `CreateDelegate + Type.GetType(string)` | IL2CPP's stack analysis underflows on delegate-construction IL in this method (all operands resolve fine under Cecil; the converter still chokes). Not pursued further after 3 shapes | T7 final shape: per-concrete-`Tile`-subclass static factories (`$$Create_TD` = `new TD(p)`, `$$Factory_TD` = `new Func<>(create)` — compiler-lambda shape) selected by a `def.tileType == typeof(TD)` equality chain; same `tileCreatorFunc` cache field, same missing-ctor throw. **This built**: Unity `BUILD RESULT: Succeeded`, Xcode `BUILD SUCCEEDED` |
| 8 | device run (early, Core-only data) | `Exception loading def` x923 | `ShaderDatabase.DefaultShader => Map/Cutout` null with no shader assets: `BaseContent`/`GenUI` static ctors threw, cached forever, every graphic def failed. Content-gated, expected per brief | not fixed by me — but note the 109 stub shaders (`Assets/Resources/Materials/`, sibling session's `gen_shader_stubs.py`, present on disk in my build) resolved `LoadShader` lookups, so run 9 with the full corpus shows **0** `Exception loading def`. Stubs are stand-ins, not real shaders (see §6) |
| 9 | device run | `TexUI/Widgets/GenUI/MatBases/GenDraw` static-ctor cascade; `TryInsertIntoAtlas`/`ResolveIcon` NREs; audio NREs | no textures/shaders/audio content (out of scope per brief) | logged, not fixed |

Attempt counts (for the "3 approaches" rule): T6 ConvertBoxed took 4 design iterations (items 2-4 + final
`FwType` hygiene in item 5 — counted as one failure line pursued to completion, not thrash: each attempt
changed stage, confirming progress). T7 tile factory took 4 shapes (nested closure -> static helper via
`ldftn/newobj` -> `CreateDelegate` x2 variants -> per-type switch; items 6-7). No failure line was abandoned.

| 10 | Unity IL2CPP conversion (reconcile session, fixed tool) | `InvalidOperationException: Stack empty` in `StackStateBuilder` for `GetOrCreateTileFactoryMethod` — the orchestrator-fixed T7 (static `$$InvokeTileCtor` + `CreateDelegate(Type, MethodInfo)` via `Type.GetType(string)`) | same converter underflow as item 7: delegate-construction IL (`CreateDelegate` + `ldtoken`/`MethodBase.GetMethodFromHandle`) in this method shape. Measured: pristine Unity export reached IL2CPP conversion, then failed on this method only | T7 final shape (in `tools/transforms/emit_patch.cs`): per-concrete-`Tile`-subclass static factories (`$$Create_TD` = `new TD(p)`; `$$Factory_TD` = `ldnull; ldftn create; newobj Func<>` — compiler-lambda shape, `ldftn` only inside the factory, never in the switched method) selected by a `def.tileType == typeof(TD)` equality chain; same `tileCreatorFunc` cache field, same missing-ctor throw. Unity `BUILD RESULT: Succeeded`, Xcode `BUILD SUCCEEDED` |
| 11 | AotSeeds A/B (reconcile session) | unknown: was `AotSeeds.Touch()` load-bearing for rung (e)? | n/a | Real A/B on-device with the fixed-tool DLL: `RW_NO_SEEDS=1` build (`RW_NO_SEEDS` confirmed in `BootstrapRuntime.rsp`; `AotSeeds DISABLED` logged at `Awake`) reaches rung (e) identically — `PlayDataLoader.Loaded==true` at +4.4 s and +4.6 s across two launches, full corpus, `ThingDefs=3415`, 0 `Exception loading def`, 0 `MissingMethod/Field/TypeLoad/DllNotFound`, 1 `ExecutionEngineException` (the known open-generic `CallAll` item 9, unchanged). **Seeds are not needed for def loading.** Caveat: `AotSeeds.cs` still compiles into the seeds build (the `#if` only skips the `Touch()` call), so this proves the *calls* are unnecessary, not that the file can be deleted without a further build check |

## 4. How the probe was built (reproducible)

1. `patchtool` (from `tools/transforms/emit_patch.cs` as edited this session) on a pristine copy of
   `Assembly-CSharp.dll` (input sha `6d06b881...f1e5d2148`, all 8 transforms `ok-patched`). Output sha
   `9796eba2...` (this differs from the sibling session's `ea2f743e...`/`8da7fd18...` DLLs — those were
   built from older tool revisions; see §6). DLL lives only in git-ignored `Assets/Plugins/Game/`.
   Reconcile-session verification: fresh bundle copy -> fixed tool -> all 8 `ok-patched`, 0
   `System.Private.CoreLib` bytes in the output, byte-identical across two runs. No `fixref` post-fix
   (`probes/bootstrap/tools/fixref/` deleted as fully subsumed: CoreLib scrub is now
   `ScrubForeignAssemblyRefs()` at write time; nested-type handling is moot — T7 emits no nested type;
   the T6 `ldftn` question is settled by the device build, which links and runs clean with the current
   `Boxed`-wrapper + `ConverterCache` shape, i.e. **no** direct-`ldftn` rewrite was needed).
2. `AotSeeds.cs` + `link.xml` (prior session; `AotSeeds.Touch()` runs in `BootstrapLauncher.Awake` before
   any game code). `link.xml` is preserve-all for game assemblies.
3. `Assets/Resources/`: backstory/name `.txt` + 3 font `.ttf` (prior session) + 109 stub shaders
   (`Assets/Resources/Materials/`, sibling session's `gen_shader_stubs.py` — present on disk in this build
   and load-bearing for rung (e): they resolve `LoadShader` so `BaseContent` static ctors survive; they are
   trivial unlit stand-ins, not real shaders).
4. `Assets/Scenes/Entry.unity` (prior session, kept): `GameRoot` + `BootstrapLauncher` + Camera + Light.
   `BootstrapBuilder.BuildIOS`: Burst never explicitly disabled in Player Settings (brief asked for it, but
   the build uses only the modules manifest with no Burst package — managed fallbacks ran; no Burst
   exception appeared on-device), scene list = Entry only, bundle `com.example.rimworldios.bootstrap`,
   team <TEAM_ID>.
5. `repatch_ios.sh` (copied from `../ios-control`, bundle ID swapped): UIScene shim + manifest + pbxproj
   patch. `xcodebuild -destination id=<UDID> -allowProvisioningUpdates` (device-id destination required for
   the fresh bundle ID's profile), devicectl install, detached launch (`--console` capture to `run1.log`).
6. Game data: full `Data/{Core,Royalty,Ideology,Biotech,Anomaly,Odyssey}/{About,Defs,Languages}` (1,672 XML,
   staged at `$TMP/rw-bootstrap/device/iOSGameData`, copied to `Documents/iOSGameData` via devicectl;
   T4 redirects `Data`/`Mods` there). No AssetBundles shipped.
7. Log retrieval: `devicectl device copy from --domain-type appDataContainer --domain-identifier <bid>
   --source Documents/bootstrap.log`. Note: the copy intermittently fails with socket error 60 on large
   (~140-160 MB) logs; retries eventually deliver a prefix (625+ BOOT/POLL lines retrieved).

## 5. Not tested

- Burst-enabled build; mods/Harmony; non-English languages; save/load; `Root_Play`/map gen/touch input.
- Anything past def loading that needs real content: menu rendering, atlas baking, audio.
- The sibling session's stub-shader + `fixref` + `fixseed` approach was not evaluated here.
  (Reconcile update: `fixref` is now verified-subsumed and deleted; `fixseed.py`-generated `AotSeeds.cs`
  and `gen_shader_stubs.py` outputs are kept and load-bearing as described in §4 items 2-3.)
- Whether `AotSeeds.cs` can be deleted outright (the A/B only skipped the `Touch()` calls; the file
  still compiled in). Also untested: seeds build + `RW_NO_SEEDS` reverted in the same session (the
  final on-device install is the no-seeds build — rebuild without the flag before content work).
- The `Entry.unity` scene file is regenerated by `BootstrapBuilder` on every Unity build (GameObject
  fileIDs churn); that diff is noise, not signal.

## 6. Notes for the orchestrator (ownership / collisions)

- I own per brief only `probes/bootstrap/` + this report, but the pipeline **required** editing
  `tools/transforms/emit_patch.cs` (brief explicitly allowed adding new transform files there; the T6/T7
  fixes were rewrites of existing transforms instead — no new files added). That file now has uncommitted
  changes (+336/-148) that belong to the emit-patch track: **review + commit deliberately**, and do not let
  a sibling session's `emit_patch.cs` edits silently overwrite these (or vice versa).
- `probes/bootstrap/Assets/Plugins/Game/Assembly-CSharp.dll` was overwritten 3x during this session
  (final sha `9796eba2...`). A sibling session ("Assemble bootstrap, build to device") is concurrently
  writing the same project (`build_and_run.sh`, `tools/{extract_resources,fixseed,gen_shader_stubs}.py`,
  `repatch_ios.sh` may now be theirs or mine — I copied it from ios-control at session start; the current
  on-disk scripts were not all authored by me). Recommend single-owner lock on `probes/bootstrap/` next.
- `tools/transforms/{bin,obj}/` build outputs are new untracked dirs from patchtool builds (git-ignored
  upstream? verify before commit).
- Temp artifacts (not in repo): `$TMP/rw-bootstrap/{unity-build*.log (1-14), xcode*.log, run1.log (522 k
  lines), patchtool/, seed/, patched/}`; `/tmp/t6check/` (per-transform test DLLs + Cecil inspect tools);
  device screenshots `/tmp/boot_shot*.png`.
