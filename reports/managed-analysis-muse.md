# Managed-code analysis for Track B (IL2CPP on iOS) — muse

Target: `<repo>/RimWorldMac-nosteam.app` (read-only).
Assemblies: `Contents/Resources/Data/Managed/Assembly-CSharp.dll` (15 MB),
`Assembly-CSharp-firstpass.dll` (80 KB), `com.rlabrecque.steamworks.net.dll`.
Tools: Mono.Cecil 0.11.5 scan of all 16,227 types / 89,993 method bodies
(full memberref census, reports in temp dir only), plus ilspycmd decompilation
of ~30 key types. Decompiled source stays under
`$RW_WORK/rw-managed-muse/`
— NOT in this repo. Each finding is labeled measured / inferred / not tested.

## 1. Entry / bootstrap (measured)

- `Verse.Root : UnityEngine.MonoBehaviour` (abstract, 9 methods); `Verse.Root_Entry : Root`
  (3 methods), `Verse.Root_Play : Root` (4 methods). All in namespace `Verse`.
- Scenes: `Data/` contains only `level0` + `level1` (measured dir listing).
  `Root.Start()` branches on `GenScene.InPlayScene` → `new UIRoot_Play()`,
  `GenScene.InEntryScene` → `new UIRoot_Entry()`. So level0=entry, level1=play.
- `Root.Start()` order: `CultureInfoUtility.EnsureEnglish()` →
  `CheckGlobalInit()` → if `!PlayDataLoader.Loaded`, queue async
  `PlayDataLoader.LoadAllPlayData()` + sync `action` (`new SoundRoot()`,
  `new UIRoot_*`, `uiRoot.Init()`). `Root_Entry.Start()` additionally loads the
  autostart save; `Root_Play.Start()` queues map-gen / save-load long events.
- `CheckGlobalInit()` (once): logs cmdline args, disables
  `PerformanceReporting`, sets `targetFrameRate`, `UnityDataInitializer.CopyUnityData()`,
  **`SteamManager.InitIfNeeded()`**, `VersionControl.LogVersionNumber()`,
  `Prefs.Init()`, hooks `Application.logMessageReceivedThreaded`, queues
  `StaticConstructorOnStartupUtility.CallAll`.
- `PlayDataLoader` (static, 7 methods): `LoadAllPlayData(recovering)` →
  `DoPlayLoad()`: `GraphicDatabase.Clear()` → `LoadedModManager.LoadAllActiveMods()`
  → `LanguageDatabase.InitAllMetadata()` → `Parallel.ForEach` over
  `DefDatabase<>.AddAllInMods` via `GenGeneric.InvokeStaticMethodOnGenericType`
  → cross-ref resolve → `DefOfHelper.RebindAllDefOfs` (×2) →
  `DefGenerator.GenerateImpliedDefs_PreResolve/PostResolve` →
  `ResetStaticDataPre/Post` (~70 static resets) → `KeyPrefs.Init`,
  `ShortHashGiver`, then `ExecuteWhenFinished`: bios, language inject,
  `StaticConstructorOnStartupUtility.CallAll()`, atlas bake,
  `GC.Collect` + `Resources.UnloadUnusedAssets()`.
- `LoadedModManager` (static, 21 methods, incl. `LoadAllActiveMods`,
  `InitializeMods`, `LoadModContent`, `CreateModClasses`, `LoadModXML`,
  `ApplyPatches`, `CombineIntoUnifiedXML`, `ParseAndProcessXML`). XML pipeline
  uses `System.Xml.XmlDocument` + `System.IO` file reads.
- `StaticConstructorOnStartup`: attribute (`Verse`, 1 ctor) + utility
  `StaticConstructorOnStartupUtility.CallAll()` =
  `RuntimeHelpers.RunClassConstructor` over
  `GenTypes.AllTypesWithAttribute<StaticConstructorOnStartup>()`. This is how
  `ShaderDatabase`'s ~60 static `Shader` fields and other static assets load —
  on the main thread, guarded by `UnityData.IsInMainThread` checks in
  `ContentFinder<T>` (logs error + returns null off-thread).

## 2. IL2CPP-hostile code (measured counts over game assemblies)

| Construct | Count | Key sites |
|---|---|---|
| `DynamicMethod` ctor / `GetILGenerator` | 17 / 17 | `Verse.DirectXmlToObjectNew.Create{DefParser,FieldSetter,ListItemAdder}For*` (16 creators + `EmitIlTo*` helpers), `LudeonTK.NativeArrayUtility/ArrayAccessor`1..cctor` |
| `ILGenerator.Emit` (+ OpCodes.*) | 555 + ~500 | same as above — the whole XML-def deserializer is runtime IL |
| `Expression<Func>.Compile()` | 1 | `Verse.GenericConverter.GenerateFunc` |
| `XPathExpression.Compile` | 1 | `Verse.MathEvaluator.Evaluate` (System.Xml XPath — interpreted, IL2CPP-safe; not LINQ codegen) |
| `Assembly.LoadFrom` | 1 | `Verse.ModAssemblyHandler.ReloadAll` (mod `Assemblies/*.dll`) |
| `AppDomain.CurrentDomain` + `add_AssemblyResolve` | 1 + 1 | same method |
| `Type.GetType(string)` | 1 direct (`GenTypes.GetTypeInAnyAssemblyRaw`) + `Assembly.GetType(name)` loops over active assemblies; string→Type resolution is pervasive via XML `class=` attributes but goes through `GenTypes` caches |
| `MakeGenericMethod` / `MakeGenericType` | 12 / 8 | `Verse.GenGeneric.{MethodOnGenericType,PropertyOnGenericType,InvokeGenericMethod,InvokeStaticGenericMethod,InvokeStaticMethodOnGenericType}` — called per-def-type in `DoPlayLoad` (`AddAllInMods`, `ResolveAllReferences`, `ErrorCheckAllDefs`, `Clear`); `TryGetMixedAssemblyGenericType` parses `List<Foo>`-style strings from XML and calls `MakeGenericType` |
| `Activator.CreateInstance` | 182 | `ParseHelper.FromString`, pools, `DeathActionProperties.Worker`, hot-reload comp matching |
| `MethodInfo/Delegate.CreateDelegate` | 30 | `ParseHelper`, `GenDefDatabase.GetDef`, `DirectXmlToObject.GetObjectFromXmlMethod`, debug menus |
| `MethodBase.Invoke` (reflection invoke) | 1213 | mostly LudeonTK debug UI + `GenGeneric` |
| `Marshal.GetDelegateForFunctionPointer` / `GetFunctionPointerForDelegate` | **0** | measured zero |
| `[MonoPInvokeCallback]` | **0** | measured zero |
| `TypeBuilder/AssemblyBuilder/ModuleBuilder` | **0** | measured zero |
| `Assembly.Load/LoadFile/ReflectionOnly` | **0** | measured zero |

Assessment (inferred): the single biggest code risk is
`Verse.DirectXmlToObjectNew` — it JITs a parser per def-field type at startup
(IL2CPP has no `Reflection.Emit`; it throws). There is an older
reflection-based `DirectXmlToObject` (`GetObjectFromXmlMethod`,
`MakeGenericMethod` + `CreateDelegate`) that may serve as a fallback pattern,
but which path is live needs a runtime check (not tested). Everything else in
the table works on IL2CPP provided types aren't stripped: requires a broad
`link.xml` / `[Preserve]` because XML `class=` strings resolve hundreds of
types only at runtime. `MakeGenericType` on value-type combos unseen by AOT
can throw `ExecutionEngineException`-style failures — needs a startup run to
enumerate (not tested).

## 3. Steam coupling (measured)

- `Verse.Steam.SteamManager` (static, 6 methods, 2 fields):
  `Active => true` always; `InitIfNeeded` runs `Packsize.Test`,
  `DllCheck.Test`, then `SteamAPI.RestartAppIfNecessary(AppId_t.Invalid)` —
  **`catch (DllNotFoundException)` logs + `Application.Quit()` + return**.
  `SteamAPI.Init()==false` → warning + return (game continues uninitialized).
  Success → `Workshop.Init()` + `SteamDeck.Init()`. `Update`/`ShutdownSteam`
  are `initializedInt`-guarded.
- Steamworks memberrefs from game code: ~50 distinct members. All real call
  sites are guarded by `SteamManager.Initialized` (measured):
  `SteamUtility.SteamPersonaName` → `"???"`, `OpenUrl` → `Application.OpenURL`
  fallback, `LanguageDatabase.SystemLanguageFolderName` → `Application.systemLanguage`
  fallback, `ModLister.TryAddMod` skips the `BIsDlcInstalled` ownership check
  when uninitialized (so DLC loads), `ScreenshotTaker`, workshop UI.
- Bundle state (measured): real `steam_api.bundle` present (1047 exported
  symbols incl. `_SteamAPI_Init`) + `steam_appid.txt` = `294100` at app root.
- Can it be stubbed? Yes (inferred, high confidence): force
  `Initialized=false` (skip `InitIfNeeded` / replace
  `com.rlabrecque.steamworks.net.dll` with stubs) and every measured call site
  degrades gracefully. iOS *requires* this — there is no iOS `steam_api` lib.
  Caution (measured): if the native lib is merely *absent* but init is still
  attempted, the `DllNotFoundException` path calls `Application.Quit()` — so
  stub at the managed layer, don't just delete the dylib. `SteamDeck`
  touch/keyboard code paths are plain C# behind the same guard; usable as
  reference for iOS touch work later.

## 4. Content loading (measured)

- `ContentFinder<T>.Get`: (1) each running mod's content holder (loose files),
  (2) `Resources.Load<Texture2D>("Textures/"+path)` /
  `Resources.Load<AudioClip>("Sounds/"+path)`, (3) `AssetBundle.LoadAsset` via
  `TryFindAssetInModBundles` (`Assets/Data/<FolderName|PackageId>/AssetBundles/…`
  + extension loop). Shaders skip (1): `Resources.Load("Materials/"+path)`
  first, mod bundles second, else warning + `DefaultShader` (Cutout).
- `ShaderDatabase`: ~60 `static readonly Shader` fields (`Map/*`, `World/*`,
  `Misc/*`) loaded through the above path during `CallAll()`.
- `ModAssetBundlesHandler.ReloadAll`: loads `AssetBundles/*` files whose name
  matches `BundleSuffixForCurrentOs` (`_linux`/`_mac`/`_win` from
  `Application.platform`) via `AssetBundle.LoadFromFile` (1 site). **The
  `default:` branch throws `NotSupportedException`** — an iOS platform value
  needs a code change (add suffix) and iOS-built (or readable) bundles.
- XML defs: `System.IO` reads (`File.ReadAllText` ×6 sites, `GetFiles`
  enumeration) from `<mod>/Defs`, `<mod>/Patches`, languages; unified in
  `CombineIntoUnifiedXML`/`ApplyPatches`.
- Data location: `GenFilePaths.OfficialModsFolderPath` = `GetOrCreateModsFolder("Data")`
  = **parent of `UnityData.dataPath`** (= `Application.dataPath` snapshot);
  `ModsFolderPath` = sibling `Mods/`. So the shipped `Data/` (Core + DLC) must
  sit next to the player data dir, same layout as Mac.
- Platform checks: `Application.platform` read at 17 sites
  (`UnityData.CopyUnityData`, bundle suffix, `UnityGUIBugsFixer`,
  `Dialog_Options`, `Page_ModsConfig`). `RuntimePlatform` refs are
  OSX/Linux/Windows/Editor only — **no iOS/ANDROID enum refs in game code**
  (measured). No `UNITY_IPHONE`/`UNITY_IOS` define-dependent game code found.
  `UnityData` snapshots `isEditor/dataPath/platform/persistentDataPath` once.

## 5. Native P/Invokes (measured)

- **Zero `[DllImport]` in `Assembly-CSharp` and `Assembly-CSharp-firstpass`**
  (Cecil `HasPInvokeInfo` census over all types + strings check — the only
  "dll" strings are DotNetZip/Zlib source paths).
- All native interop lives in `com.rlabrecque.steamworks.net.dll`:
  `Steamworks.NativeMethods`, module `[steam_api]`, hundreds of entries
  (`SteamAPI_*`, `SteamGameServer_*`, `SteamInternal_*`, networking-addr
  helpers). This whole assembly gets stubbed/replaced for iOS (see §3).
- `Assembly-CSharp-firstpass.dll`: 46 top-level types, **all
  `UnityStandardAssets.ImageEffects`** (legacy postfx: Bloom, MotionBlur,
  DepthOfField, GlobalFog, SSAO, …). No game logic; stripping candidate
  (inferred — verify no camera references them; not tested).

## 6. Burst / Jobs (measured + inferred)

- 47 `[BurstCompile]` attribute sites (measured): `DynamicDrawManager/CullJob`,
  `ComputeSilhouetteMatricesJob`, `PathFinderJob`, `PathGridJob`,
  `GlowGrid/CombineColorsJob`, `Glow.ComputeGlowGridsJob`,
  `FastTileFinder/ComputeQueryJob`, `PlanetLayer` tile math, `MapGenUtility`
  rect fns (each with a `$BurstManaged` twin), `ColorInt`, `GlowGrid`,
  `PawnRenderTree.ComputeMatrix`, `GenTicks`.
- ~29 job types: `IJob`/`IJobParallelFor`/`IJobFor` (`PathFinderJob`,
  `PathGridJob`, `CullJob`, `ComputeGlowGridsJob`, …) plus
  `Gilzoide.ManagedJobs.*` managed shims. `BurstCompiler.GetILPPMethodFunctionPointer2`
  at 6 `$BurstDirectCall` sites. `RuntimeInitializeOnLoads.json` registers
  `$BurstDirectCallInitializer.Initialize` + job-reflection EarlyInit;
  `lib_burst_generated.bundle` ships Mac-compiled Burst code (useless on iOS).
- Inferred: standard Unity trailer — include `com.unity.burst` (+ Collections,
  Mathematics, Jobs) in the iOS Unity project and it recompiles for arm64.
  The `$BurstManaged` twins suggest managed fallbacks. Risk is low but nonzero:
  if any job uses Burst-unsupported constructs it fails the iOS player build
  (not tested — needs the actual 2022.3.35f1 iOS build).

## 7. Threading / IO / Environment / Process (measured)

- Threads: `LongEventHandler` runs async load events on a dedicated `Thread`
  (`new Thread`, `Start`, `IsAlive` check) — this is what runs
  `LoadAllPlayData` async. `DirectXmlLoader.XmlAssetsInModFolder` also
  spawns/joins a named thread. `ThreadPool.QueueUserWorkItem` ×4
  (`GenThreading.ParallelFor/ParallelForEach`, flecks, zlib).
  `Parallel.ForEach/For` ×~10 (`DoPlayLoad`, `ShortHashGiver`,
  `PathFinderMapData.GatherData`, `DefOfHelper`). `Task.Run/Wait` only in
  `Dialog_SaveFileList`. iOS supports all of this (inferred); the game already
  confines Unity API to main thread (`IsInMainThread` guards).
- `System.IO`: pervasive (`Path.Combine` ×76, `DirectoryInfo` ×38, `GetFiles`
  ×21, `File.Exists` ×17, `Stream.Read/Write`, `ReadAllText/WriteAllText`) but
  confined to game/save folders. `Environment.SpecialFolder`: **1 site**,
  dev-only (`LanguageReportGenerator`). No absolute `/tmp`/`/etc` hardcodes
  found. `Environment.GetCommandLineArgs` ×5 — returns minimal args on iOS;
  `TryGetCommandLineArg` handles absence.
- `Process`: only `GenCommandLine.Restart` (spawn self) — dead on iOS, needs
  the restart UI path disabled (inferred, trivial).
- 304 sequential + 26 explicit value types (measured) — relevant only for
  Burst blittability review (not tested).

## 8. Save / config paths (measured)

- `Verse.GenFilePaths` (static, 44 members): `SaveDataFolderPath` = `-savedatafolder`
  override, else OSX special-case (parent of `persistentDataPath` + `/RimWorld`),
  **else `Application.persistentDataPath`** — iOS takes the else branch
  (sandbox-safe, inferred). Subfolders auto-created (`FolderUnderSaveData` +
  `DirectoryInfo.Create`): `Config Screenshots Saves Scenarios ModLists Ideos
  Xenotypes Xenogerms CameraConfigs External DevOutput`. Extensions:
  `.rws .rsc .rml .rid .xtp .xgm .ccg .rwh`. `TempFolderPath` =
  `Application.temporaryCachePath`; `Root.Shutdown` wipes it.
- iOS notes (inferred): paths are sandbox-clean; consider
  `NSURLIsExcludedFromBackup` for `Saves/` so iCloud backup doesn't bloat, and
  confirm `Application.persistentDataPath` on iOS is writable from background
  threads used by the saver (not tested).
