# Managed-code analysis for Track B (IL2CPP rehost)

Target: RimWorld 1.6.4871 rev595, Unity 2022.3.35f1, Mono build, `RimWorldMac-nosteam.app` (read-only analysis).
Date: 2026-10-07. Nothing in the bundle was modified; decompiled source lives only in
`$RW_WORK/rw-managed/` (not in this repo).

Labels: **measured** = read directly from the DLLs / decompiled code / files on disk.
**reported** = from Unity docs fetched this session. **inferred** = reasoning from the above. **not tested** = no execution.

## Method (measured)
- `ilspycmd 11.1.0.9782` (dotnet 10.0.400) project-decompiled `Assembly-CSharp.dll` (16,152 types, 90,779 methods, ~9.7k `.cs`
  files), `Assembly-CSharp-firstpass.dll` (75 types) and `com.rlabrecque.steamworks.net.dll` (497 types).
- `System.Reflection.Metadata` script listed assembly refs and P/Invoke imports (`ModuleRef` per `MethodDef`).
- grep counts below are over decompiled text, so they include comments/strings; sites were hand-checked where it matters.
- Caveat: decompiled output was never recompiled; the Burst/Jobs ILPP output is shown as the post-processed form.

## Summary verdict

Track B is plausible but needs real patching of the managed code. There are no JIT-only blockers outside two
`DynamicMethod` areas, and a legacy fallback already exists for the biggest one. The bigger risks are content
(Mac-built resources and bundles) and IL2CPP generic and stripping hazards, not the managed IL itself.

| # | Item | Severity | Effort |
|---|------|----------|--------|
| 1 | `DirectXmlToObjectNew` emits IL (15 `DynamicMethod`s) for def parsing | **blocker** | medium. Legacy `DirectXmlLoader` path exists but has its own generic hazards |
| 2 | Steam init quits the app if `steam_api` can't load | **blocker** (trivial patch) | small |
| 3 | Core art/audio live in Mac-built `resources.assets` and 5 DLC AssetBundles | **blocker** (content, not managed) | large |
| 4 | Reflection-heavy generics: `MakeGenericType`/`MakeGenericMethod` over value types, `GenTypes.AllTypes` | high | medium: `link.xml`, AOT seed method |
| 5 | Official/Mods folder logic collides with iOS `dataPath` | medium | small |
| 6 | Data load runs on a raw `new Thread` plus `Parallel.ForEach`, memory-mapped file reads for every XML | medium | small to medium |
| 7 | Burst/Jobs: compiled output is already ILPP'd, with managed fallbacks | medium | not tested |

## 1. Entry / bootstrap

### Scenes (measured)
- `Data/globalgamemanagers` lists `Assets/Scenes/Entry.unity` and `Assets/Scenes/Play.unity`. `GenScene` constants: `EntrySceneName="Entry"`, `PlaySceneName="Play"`. So `level0`=Entry, `level1`=Play (inferred from order and sizes).
- Scenes are tiny: `level0` 1,776 bytes, `level1` 3,496 bytes. Strings in `level0`: `GameRoot`, `Camera`. Strings in `level1`: `GameRoot`, `Camera`, `Subcameras`, `ReverbZoneDummy`, `ScreenFixerDummy`. They can be recreated by hand in an iOS project (inferred).
- `globalgamemanagers.assets` contains MonoScript names `Root_Entry`, `Root_Play`, `UIRoot`, `UIRoot_Entry`, `UIRoot_Play`, `SoundRoot` (measured). The binding of `Root_*` to `GameRoot` was not parsed out of the scenes (not tested).

### Classes (measured, all in `Assembly-CSharp.dll`, namespace `Verse`)
- `public abstract class Root : MonoBehaviour`. It has `Start()`, `Update()` and `OnGUI()` (IMGUI drives the whole UI), and static `Shutdown()`.
- `public class Root_Entry : Root` (main menu) and `public class Root_Play : Root` (in-game). Both override `Start()` and `Update()` and call `base` first.
- Unity-level static initializers (`ScriptingAssemblies`/`RuntimeInitializeOnLoads.json`): `__JobReflectionRegistrationOutput__5402059739157906423.EarlyInit` and `$BurstDirectCallInitializer.Initialize` (both Assembly-CSharp), the same pair in `Unity.Collections`, and `Unity.MemoryProfiler.MetadataInjector.PlayerInitMetadata`. These are all `AfterAssembliesLoaded`.

### Init order (measured, from `Root.cs`, `PlayDataLoader.cs`, `LoadedModManager.cs`, `StaticConstructorOnStartupUtility.cs`)
1. `Root.Start()`:
   `CultureInfoUtility.EnsureEnglish` → `Current.Notify_LoadedSceneChanged` → `GlobalTextureAtlasManager.FreeAllRuntimeAtlases` → `CheckGlobalInit()` (once per process):
   `Environment.GetCommandLineArgs` log → `UnityDataInitializer.CopyUnityData` (fills `UnityData.dataPath/platform/persistentDataPath`, **hard-sets `ComputeShadersSupported=false`**) → `SteamManager.InitIfNeeded` → `VersionControl.LogVersionNumber` → `Prefs.Init` → hook `Application.logMessageReceivedThreaded` → queue long event `StaticConstructorOnStartupUtility.CallAll` (sync, main thread).
2. If `!PlayDataLoader.Loaded`: set `Application.runInBackground=true`, queue long event `PlayDataLoader.LoadAllPlayData` (**async, runs on a raw `new Thread`** in `LongEventHandler.UpdateCurrentAsynchronousEvent`), then queue sync event `InitializingInterface` (`new SoundRoot`, `UIRoot_Entry`/`UIRoot_Play`, `uiRoot.Init`).
   Note `CallAll` is queued first, so it runs before defs load. It is called again at the end of `LoadAllPlayData` (`RuntimeHelpers.RunClassConstructor` is idempotent, so the second call covers nothing already run).
3. `PlayDataLoader.DoPlayLoad()`:
   - `GraphicDatabase.Clear`.
   - `LoadedModManager.LoadAllActiveMods`:
     - `XmlInheritance.Clear`.
     - `InitializeMods`: for each `ModsConfig.ActiveModsInLoadOrder`, `new ModContentPack(rootDir…)`.
     - `LoadModContent`: per mod `ModContentPack.ReloadContent`. This **queues `ReloadContentInt` (audio, textures, strings, AssetBundles) via `ExecuteWhenFinished` for the main thread**, and runs `assemblies.ReloadAll()` immediately.
     - `CreateModClasses`: `typeof(Mod).InstantiableDescendantsAndSelf()` then `Activator.CreateInstance`.
     - `LoadModXML`: `DirectXmlLoader.XmlAssetsInModFolder`, 2 helper `Thread`s plus the caller.
     - `CombineIntoUnifiedXML`, `TKeySystem.Parse`, `ErrorCheckPatches`, `ApplyPatches`.
     - `ParseAndProcessXML`: `XmlInheritance.TryRegister/Resolve`, then per node `DirectXmlToObjectNew.DefFromNodeNew` (default) or `DirectXmlLoader.DefFromNode` if the `legacy-xml-deserializer` command-line arg is passed.
     - `ClearCachedPatches`.
   - `LanguageDatabase.InitAllMetadata`.
   - `Parallel.ForEach(typeof(Def).AllSubclasses(), … DefDatabase<>.AddAllInMods)` via `GenGeneric.InvokeStaticMethodOnGenericType`.
   - `DirectXmlCrossRefLoader.ResolveAllWantedCrossReferences`, `DefOfHelper.RebindAllDefOfs` (early), `TKeySystem.BuildMappings`, backstory and language injection.
   - `DefGenerator.GenerateImpliedDefs_PreResolve`, cross-refs, `RebindAllDefOfs` (final), `ResetStaticDataPre`.
   - `ResolveAllReferences` for all `DefDatabase<T>` (`ThingCategoryDef` and `RecipeDef` parallel), `GenerateImpliedDefs_PostResolve`, `ResetStaticDataPost`.
   - `KeyPrefs.Init`, `ShortHashGiver.GiveAllShortHashes`.
   - `ExecuteWhenFinished` (main thread): `SolidBioDatabase.LoadAllBios`, language injection after implied defs, `StaticConstructorOnStartupUtility.CallAll` (this is what loads textures/materials and bakes atlases), `FloatMenuMakerMap.Init`, `GlobalTextureAtlasManager.BakeStaticAtlases`, `AbstractFilesystem.ClearAllCache`, `GC.Collect`, `Resources.UnloadUnusedAssets`.
4. `Root_Entry.Start` then creates `MusicManagerEntry`. `Root_Play.Start` queues `SavedGameLoaderNow.LoadGameFromSaveFileNow` or `Game.InitNewGame`.

`StaticConstructorOnStartupUtility.CallAll` works by `GenTypes.AllTypesWithAttribute<StaticConstructorOnStartup>()` then `RuntimeHelpers.RunClassConstructor(type.TypeHandle)`. This is a reflection scan of every type in Assembly-CSharp (and mod assemblies) and needs attributes plus all those types to survive IL2CPP stripping (see §2). inferred.

## 2. IL2CPP-hostile code (Assembly-CSharp unless noted; firstpass has none)

The `System.Reflection.Emit` restriction is reported: "An AOT platform cannot implement any of the methods in the System.Reflection.Emit namespace" (Unity 2022.3 *Scripting restrictions*, fetched). The same page lists `Process` and `dynamic` as unsupported and the generic-at-runtime cases below.

| Pattern | Count (measured) | Key sites |
|---|---|---|
| `System.Reflection.Emit` / `DynamicMethod` / `ILGenerator` | 3 files, **17 `new DynamicMethod`** | `Verse/DirectXmlToObjectNew.cs` (15; 1,477 lines; ~505 IL `Emit` lines), `RimWorld.Planet/PlanetLayer.cs:1216` (`GetOrCreateTileFactoryMethod`, emits `ldarg.0; newobj ctor; ret`), `LudeonTK/NativeArrayUtility.cs:19` (`ArrayAccessor<T>`, emits `ldfld List<T>._items`, used by `GetInternalArray<T>`) |
| `Expression.Compile` (LINQ expression trees) | 1 | `Verse/GenericConverter.cs:20` (`Convert<In,Out>`), used only by `AnyEnum` (psychic ritual reason codes). A different `XPathExpression.Compile` in `MathEvaluator` is XPath, not codegen |
| `Assembly.Load*/LoadFrom` | 1 | `Verse/ModAssemblyHandler.cs:37` (`Assembly.LoadFrom` of `<mod>/Assemblies/*.dll`). No DLLs outside `Managed/` in the bundle (measured via `find`), so only third-party mods hit this. Mods are out of scope per |
| `AppDomain` | 1 | `ModAssemblyHandler.cs:28` (`AssemblyResolve` event, installed on first `ReloadAll`, harmless to keep) |
| `Assembly.GetExecutingAssembly` | 3 | `GenTypes.AllActiveAssemblies` (always yields Assembly-CSharp first), `VersionControl`, `ModAssemblyHandler` |
| `Type.GetType` by string | 2 | `GenTypes.GetTypeInAnyAssembly` fallback (`Type.GetType(typeName, false, ignoreCase:true)`); it first tries `Assembly.GetType(name,false,true)` on Assembly-CSharp and mod assemblies. `GetTypeInAnyAssembly` has 23 callers (XML `Class="…"` attribute resolution) |
| `MakeGenericType` | 8 lines / 5 files | `GenGeneric.MethodOnGenericType`/`PropertyOnGenericType` (`DefDatabase<>` over Def subclass; ref types), `ShortHashGiver`, `GenTypes:436`, `ConvertHelper:213,240,285` (`List<>` of any XML item type, including value types), `DirectXmlToObjectNew:958` (`KeyValuePair<,>`) |
| `MakeGenericMethod` | 12 lines / 7 files | `GenGeneric.InvokeStaticGenericMethod/InvokeGenericMethod`, `Scribe_Universal.LookInt` (value types likely: `LookInternalMisc<T>` for `Value` look mode), `Scribe_Collections.Look<T>` (`LookListOfLists<T>`), `ScribeExtractor.DefFromNodeUnsafe`, `GraphicDatabase.Get` (`GetInner<T>`, Graphic subclasses), `DirectXmlToObject.GetObjectFromXmlMethod`/`ListFromXmlReflection`/`DictionaryFromXmlReflection` (arbitrary XML field types, **value types included**: int/float/bool/enums/Vector/IntVec3…), `DirectXmlToObjectNew:921,1102` (`RegisterListWantsCrossRef<T>`, `RegisterDictionaryWantsCrossRef<K,V>`) |
| `GenGeneric.InvokeStaticMethodOnGenericType` callers | 15 lines | `PlayDataLoader` (5: `AddAllInMods`, `ResolveAllReferences`, `ErrorCheckAllDefs`, `Clear`), `WeatherWorker`, `DefInjectionPackage`, `Tale_*` |
| `Activator.CreateInstance` | 168 lines / 147 files | mostly Def/Comp/Worker classes created from XML `Class=`/`compClass`/`workerClass`. Reference types, fine if not stripped. `ConvertHelper` also creates `List<T>` over arbitrary item types |
| `Delegate.CreateDelegate` | 13 lines / 7 files | `ParseHelper:239,452` (string-named static method → `Action`/arbitrary delegate type from XML), `GenDefDatabase` (`DefDatabase<T>.GetNamed*`), `ScribeExtractor`, `GraphicDatabase`, `LudeonTK.DebugTabMenu_*` (dev only), `DirectXmlToObject` (3, MakeGenericMethod'd) |
| `Marshal.GetDelegateForFunctionPointer` | 0 | none |
| `[MonoPInvokeCallback]` | 0 in Assembly-CSharp and in Steamworks.NET | Steamworks.NET has marshalled `[UnmanagedFunctionPointer]` delegate types (`SteamAPIWarningMessageHook_t`, …). `SteamManager.SteamAPIDebugTextHook` is a private static without `MonoPInvokeCallback`. It would matter only if Steam initialised (never on iOS) |
| `Marshal.*` | only `MemoryMarshal.Read/Write/AsBytes/Cast` (4 lines: `MemoryMappedFileSpanWrapper`, `WaterInfo`); Steamworks.NET uses `AllocHGlobal/StructureToPtr/SizeOf` (160 lines) | fine |
| `unsafe` code | 11 files | `FastTileFinder`, `PlanetLayer`, `MapGenUtility`, `Unity.Collections/UnsafeHeap/HeapData` (game's own copies), `NativeArrayUtility`, `NativePriorityQueue`, `MemoryMappedFileSpanWrapper`, `ModDdsLoader`, `DdsHeader`. All AOT-compatible; the Burst ILPP files use `delegate* unmanaged[Cdecl]` calli |
| `XmlSerializer` | 2 sites | `Verse/LayerLoader.cs:22,37` (`DiaNodeMold`, `DiaNodeList`) from `DialogDatabase` (`Resources.LoadAll("Dialog", TextAsset)`) |
| `System.Diagnostics.Process` | 1 | `GenCommandLine.Restart` (new `Process`). Reported unsupported under IL2CPP; only on restart-from-menu, patch out |
| `StackTrace(fNeedFileInfo)` | 1 file | `Verse/ProfilerPairValidation` (dev only) |
| C# `dynamic` | 0 | no `Microsoft.CSharp` reference (measured via assembly refs) |
| `AppDomain`, `Thread.Abort`, `RemotingServices` | none beyond the above | |
| `BinaryFormatter` | 0 | |

### Hot spot: `DirectXmlToObjectNew` (measured)
- Default def deserializer (`LoadedModManager.ParseAndProcessXML`: `flag = !GenCommandLine.CommandLineArgPassed("legacy-xml-deserializer")`).
- Per def type it builds a `DynamicMethod` (`ParseAndReturnDef_*`, `ParseAndSetComplexTypeField_*`, `…ListField_*`, `…DictField_*`, `…FlagsEnumField_*`, `…CustomLoadableField_*`, `…SlateRefField_*`, string field/list item variants) via `il.Emit` on `XmlNode`, `FieldInfo.SetValue`, `ParseHelper.FromString(string,Type)`, `DirectXmlCrossRefLoader.RegisterObjectWantsCrossRef` etc. and caches the delegates in 3 dictionaries (`parseMethods`, `parseListItemMethods`, `parseDefMethods`). It's performance code replacing the older reflection path.
- Under IL2CPP these throw at runtime, so **every Def fails to load** unless this is replaced.
- Fallback already shipped in the game: `DirectXmlLoader.DefFromNode` → `DirectXmlToObject.ObjectFromXml<T>` (pure reflection plus `MakeGenericMethod` + `Delegate.CreateDelegate` into `Func<XmlNode,bool,object>`, `ListFromXmlReflection<T>`, `DictionaryFromXmlReflection<K,V>`). That removes all Emit use, but it needs `MakeGenericMethod` over value types (e.g. `ObjectFromXml<float>`, `<IntVec3>`, `<SomeEnum>`, `List<IntVec3>`, `Dictionary<ThingDef,float>`). Those are the IL2CPP "no ahead-of-time code was generated" cases (see §2 reported docs). Recommended patch order: (a) force the legacy flag by patching `LoadedModManager.ParseAndProcessXML` (command-line args aren't available on iOS), (b) add an AOT-seed method, or (c) rewrite `DirectXmlToObjectNew` as a pure-reflection interpreter. (c) is the most robust, and the existing IL gives a precise spec of the semantics. inferred.
- Approximate size of the AOT-seed problem (inferred, heuristic regex over decompiled field declarations): ~371 distinct `List<>/Dictionary<,>/HashSet<>` field instantiations with value-type arguments in Assembly-CSharp (most frequent: `List<IntVec3>` 209 fields, `List<int>` 72, `HashSet<IntVec3>` 64, `List<PlanetTile>` 48, `List<float>` 40). Struct types: 297, enums: 398 (regex counts, will include a few false positives).

### Stripping hazards (inferred)
The game relies on reflection over *its own* assembly for nearly everything: `Def` subclasses and their public fields (XML), `GenTypes.AllTypes`, `[StaticConstructorOnStartup]`, `[DefOf]`, `Mod` subclasses, `ThingComp`/`JobDriver`/`Worker` classes via `Activator`, `Scribe` look-through, `Graphic` classes. An IL2CPP build needs Managed Stripping = Disabled or a broad `link.xml` preserving `Assembly-CSharp` (matches the "vanilla first with broad `link.xml`" decision).

## 3. Steam coupling

- `Verse.Steam.SteamManager` is a **static class, not a MonoBehaviour** (measured): `InitIfNeeded`, `Update` (`SteamAPI.RunCallbacks`), `ShutdownSteam`. `Active => true` constant. `Initialized` flag defaults false.
- Call flow: `Root.CheckGlobalInit` → `SteamManager.InitIfNeeded`:
  1. `Packsize.Test()`, `DllCheck.Test()` (the latter just returns true; `Packsize` is managed marshal-size checks).
  2. `SteamAPI.RestartAppIfNecessary(AppId_t.Invalid)`: **wrapped in `try/catch (DllNotFoundException)` that calls `Application.Quit()`** (measured). If `steam_api` can't be loaded the process exits.
  3. `SteamAPI.Init()`. On failure it logs a warning and returns. The game continues.
  4. On success: warning hook, `Workshop.Init`, `SteamDeck.Init`.
- If Steam is present-but-not-running (Mac nosteam case): `Initialized=false`, game continues. `UIRoot_Entry.Init` shows a "SteamClientMissing" `Dialog_MessageBox` (Quit/Ignore). `steam_appid.txt` (contains `294100`) is only consulted by the native `steam_api` library, not by managed code (measured).
- Guarded uses (`SteamManager.Initialized` checks): `ModLister.TryAddMod` (DLC ownership via `SteamApps.BIsDlcInstalled`, **skipped when not initialised, so all folders in `Data/` count as installed**), `LanguageDatabase.SystemLanguageFolderName` (falls back to `Application.systemLanguage`), `ScreenshotTaker`, `SteamUtility.SteamPersonaName/OpenUrl` (falls back to `Application.OpenURL`/`"???"`), `WorkshopItems` (returns early), `VersionControl`, `Page_ModsConfig`, `Page_ScenarioEditor`.
- Unguarded: `SteamUtility.OpenSteamWorkshopPage` calls `SteamUtils.GetAppID()` (UI button only). Checked callers in `Page_ModsConfig`, `Page_SelectScenario`, `Scenario`, `ModSummaryWindow`, `ParseHelper`, `ModMetaData` only reference Steamworks *types* (e.g. `PublishedFileId_t`, managed structs) apart from Workshop calls.
- Steamworks.NET (`com.rlabrecque.steamworks.net.dll`): 941 `DllImport`s: 930 → `"steam_api"`, 11 → `"sdkencryptedappticket"`. No `GetFunctionPointerForDelegate`/`GetDelegateForFunctionPointer`. (measured)
- **Stubbing options** (all inferred, not tested):
  1. Patch `SteamManager.InitIfNeeded` to `return` before any native call (leaves `initializedInt=false`). A one-method IL edit; all other Steam calls are guarded or UI-only. Also drop/ignore `Workshop`/`SteamDeck`.
  2. Keep the DLL but ship no `steam_api` library. On IL2CPP the non-`__Internal` P/Invoke is resolved lazily; a missing library should raise `DllNotFoundException` (not tested) which the existing `catch` turns into `Application.Quit()`. So option 1 is required regardless.
  3. Replace the whole assembly with a stub of 497 types: not worth it.
- `steam_api.bundle` (in `Contents/PlugIns`) is macOS-only and irrelevant to iOS.
- Dialog "SteamClientMissing" can be skipped by patching `UIRoot_Entry.Init` (cosmetic).

## 4. Content loading

### Where the Data/ folder comes from (measured)
- `GenFilePaths.OfficialModsFolderPath` = `new DirectoryInfo(UnityData.dataPath).Parent` + `"Data"`; `ModsFolderPath` = same parent + `"Mods"`; both auto-created if missing (`GetOrCreateModsFolder`). `ScenarioPreviewImagePath` = `<parent>/ScenarioPreview.jpg`.
- `UnityData.dataPath = Application.dataPath`.
- Reported (Unity 2022.3 docs): Mac player `dataPath` = `<app>.app/Contents`, so parent = `<app>.app`, official content = `<app>.app/Data` and mods = `<app>.app/Mods`. This **matches the on-disk layout**: `RimWorldMac-nosteam.app/Data/{Core,Royalty,Ideology,Biotech,Anomaly,Odyssey}` and `.app/Mods`.
- Reported: iOS player `dataPath` = `<app>.app/Data` (read only). Then parent = `<app>.app`, so `OfficialModsFolderPath` = `<app>.app/Data` which is **Unity's own `Data` folder** (`Managed/Metadata`, `Resources`, `Raw`, …) (inferred collision). `ModLister.RebuildModList` enumerates every subdirectory of that folder as a candidate official mod (`new ModMetaData(dir, official:true)`), so Unity's internal folders would be treated as mods, and `Mods` would need to pre-exist (read-only bundle) or `Directory.Create` throws. Needs a patch to `GenFilePaths.OfficialModsFolderPath/ModsFolderPath` (small).
- Content inventory (measured): `Data/Core` = `About/`, `Defs/`, `Languages/` only (118 MB; no `Textures`/`Sounds` dirs). Across `Data/`: 1,672 `.xml`, 122 `.tar` (language packs), 75 `.txt`, 7 `.png`, 5 manifests. Each DLC has `Defs/` + `Languages/` + `AssetBundles/resources_<dlc>` (+`.manifest`); size 100 MB Anomaly, 67 MB Biotech, 55 MB Ideology, 91 MB Odyssey, 59 MB Royalty.
- No `.dll` outside `Managed/` (measured), so DLC code is all in `Assembly-CSharp`.

### Defs / XML
- `DirectXmlLoader.XmlAssetsInModFolder` enumerates `*.xml` under each load folder, then reads them with `LoadableXmlAsset(FileInfo, ModContentPack)`, which uses **`MemoryMappedFileSpanWrapper` (`System.IO.MemoryMappedFiles`) for every XML file** (measured). Whether IL2CPP's class libs implement `MemoryMappedFile` on iOS is not tested. Easy patch: `File.ReadAllBytes`.
- Language data: `.tar` via `RimWorld.IO.AbstractFilesystem` (managed). Text via `Resources.Load("Text/…")`.
- `TextAsset` content under Resources: `Dialog` (XmlSerializer), `Backstories/Solid`, `Text/*`.

### Textures / audio / shaders (measured)
- `ContentFinder<T>.Get`: (1) checks each running mod's `ModContentPack.GetContentHolder<T>()` (loose files from `<mod>/Textures`, `<mod>/Sounds`, `<mod>/Strings`: `ModContentLoader<T>`), (2) `Resources.Load<Texture2D>("Textures/"+path)` / `Resources.Load<AudioClip>("Sounds/"+path)`, (3) `TryFindAssetInModBundles` → `assetBundle.LoadAsset("Assets/Data/<ModFolder>/Textures/<path>.psd|png|jpg|jpeg")`. Also `GetAllInFolder` uses `Resources.LoadAll<>`.
- **Core art/audio therefore come from Unity `Resources` (`resources.assets`, `resources.assets.resS`, `resources.resource`)**, and DLC art/audio come from the five `resources_*` AssetBundles (`AssetBundle.LoadFromFile` in `ModAssetBundlesHandler.ReloadAll`, called from the main thread via `ExecuteWhenFinished`). Bundle manifests list `.psd` textures and `.wav` audio (e.g. `Assets/Data/Royalty/Textures/Things/Pawn/...psd`). Bundle header: `UnityFS`, `2022.3.35f1`. Total DLC bundle size ≈ 262 MB.
- Shaders: `ShaderDatabase.TryLoadShader` → `Resources.Load("Materials/"+path, typeof(Shader))` then bundle fallback; `Shader.Find("Custom/BlitExact")` in `StaticTextureAtlas` (needs the shader in "Always Included Shaders"); `MatLoader`/`MaterialLoader` use `Resources.Load("Materials/…")`. Fonts via `Resources.Load("Fonts/Calibri_tiny" | "Arial_small" | "Arial_medium")`. TMP prefab `Resources.Load<GameObject>("Prefabs/WorldText")`.
- Loose (user mod) textures: PNG/JPG/PSD/DDS loaded with `Texture2D.LoadImage` (`ModContentLoader`), DDS via `ModDdsLoader` (BC7/DXT1/DXT5 via `LoadRawTextureData`). On iOS GPUs BCn is not natively supported (reported general knowledge, not fetched; inferred).
- GPU-compression paths:
  - `Texture2D.Compress(highQuality)` is called when `Prefs.TextureCompression` (`ModContentLoader.LoadTextureViaImageConversion`).
  - `StaticTextureAtlas.ApplyTextureCompression` / `FastCompressDXT` use compute shaders `Materials/Misc/Mipmapper`, `EncodeBCn` (kernel `EncodeBC3_AMD`), but only when `UnityData.ComputeShadersSupported`, which `UnityData.CopyUnityData` **hard-codes to false**. The non-compute branch uses `Texture2D.Compress` and DXT1 dummy textures (`StaticTextureAtlas.CalcRectsForAtlas`). Whether `Compress()` behaves on iOS is not tested; likely needs `Prefs.TextureCompression=false` or an ASTC path.
- The `.app` retail resources/bundles are macOS-built (inferred from the Mac player layout; bundle target platform not parsed). Their serialized shaders/textures are very unlikely to load as-is on iOS. This is the dominant Track B risk and is outside managed code.

### Platform checks (measured)
| Where | Check |
|---|---|
| `ModAssetBundlesHandler.BundleSuffixForCurrentOs` | `switch(Application.platform)` Linux/OSX/Windows→`_linux/_mac/_win`, **default throws `NotSupportedException`**. Only evaluated when a bundle filename ends in `_linux/_mac/_win`; official `resources_*` bundles have no suffix so the throw isn't hit |
| `GenFilePaths.SaveDataFolderPath` | `UnityData.isEditor`; `OSXPlayer/OSXEditor` branch (Mac: `Directory.GetParent(persistentDataPath)/RimWorld`); else `Application.persistentDataPath` ← iOS lands here |
| `GUIEventFilterForOSX` | `platform != OSXPlayer` early-out |
| `UnityGUIBugsFixer` (Linux checks), `Page_ModsConfig` (3 `WindowsPlayer/Editor` checks around OpenURL buttons), `Dialog_Options:289` | Windows/Linux only branches; harmless on iOS |
| `UNITY_*` defines | 6 lines in 2 files, all `[Conditional("UNITY_EDITOR")]`/`[Conditional("ENABLE_UNITY_COLLECTIONS_CHECKS")]` |
- Input is legacy `UnityEngine.Input` (mouse/keyboard only: `GetMouseButton*` 38, `GetKey*` 22, `mousePosition` 3). There is **no touch code** (0 `Input.touch*`). The whole UI is IMGUI (`OnGUI` 218 files, `GUI.*` 1,609 lines). So touch needs synthesized mouse events; Unity iOS simulates mouse from the first touch by default (reported docs not re-fetched; inferred). Edge-scroll and hover behaviour won't translate.

## 5. Native P/Invokes (measured, via metadata `ModuleRef`)
| Assembly | DllImport targets |
|---|---|
| Assembly-CSharp | **none** |
| Assembly-CSharp-firstpass | **none** |
| com.rlabrecque.steamworks.net | `steam_api` ×930, `sdkencryptedappticket` ×11 |
| ISharpZipLib | none (managed) |

Native coupling is therefore Steam only, plus Unity internals and Burst (§6).

## 6. Burst / Jobs (measured unless noted)
- Burst use: `[BurstCompile]` in 12 files: `FastTileFinder`, `PlanetLayer`, `MapGenUtility`, `GlowGrid`, `Glow/ComputeGlowGridsJob`, `GlowLight`, `PathGridJob`, `PathFinderJob`, `DynamicDrawManager`, `PawnRenderTree`, `GenTicks`, `ColorInt`.
- Jobs: IJob/IJobParallelFor structs include `PathFinderJob`, `PathGridJob`, `PathGridDoorsBlockedJob`, `DynamicDrawManager.CullJob/ComputeSilhouetteMatricesJob/PreDrawThings`, `GlowGrid.CombineColorsJob`, `ComputeGlowGridsJob`, `FastTileFinder.ComputeQueryJob`, and the `Gilzoide.ManagedJobs.*` wrappers (GCHandle-based managed job trampolines). `__JobReflectionRegistrationOutput__5402059739157906423` registers 15 job types via `EarlyJobInit<…>` (value-type generic instantiations, AOT-friendly).
- **The shipped DLL is already ILPP-post-processed** (`$BurstDirectCallInitializer`, `*_$BurstDirectCall` classes with `BurstCompiler.CompileILPPMethod2/GetILPPMethodFunctionPointer2`). Each wrapper does `if (BurstCompiler.IsEnabled) { fnptr = GetFunctionPointer(); if (fnptr != 0) return ((delegate* unmanaged[Cdecl]<…>)fnptr)(…); } return …$BurstManaged(…)`. So **if Burst is disabled or returns no pointer, a managed fallback runs** (measured in `FastTileFinder`, `PlanetLayer`).
- `Plugins/lib_burst_generated.bundle` is the macOS AOT output of those methods (universal x86_64+arm64 per. It is useless on iOS.
- iOS risks (inferred, not tested):
  - Re-running Burst ILPP and AOT on an already-ILPP'd assembly during a Unity iOS build is untested. Duplicate `$BurstDirectCall` generation or "already processed" failures are possible. Try Burst disabled in Player Settings first (managed fallbacks), then re-enable.
  - Jobs use `[NativeSetThreadIndex]`, `NativeArray<Vector3>`, game-own `NativeHeap`/`UnsafeHeap` (`Unity.Collections` namespace inside Assembly-CSharp). These are plain C# and AOT-compatible.
  - Burst-compiled `delegate* unmanaged[Cdecl]` call sites compile under IL2CPP (calli supported).

## 7. Threading, IO, process (measured)
- Raw `Thread`: `LongEventHandler.UpdateCurrentAsynchronousEvent` runs **every async long event (including `LoadAllPlayData`, game load, map gen)** on `new Thread(...)` with default stack size; `DirectXmlLoader` spawns 2 helper threads per mod to read XML; `Thread.Sleep` in `SafeSaver`, `RealTime`, `ModContentLoader` audio polling.
- `Parallel.ForEach/For`: `PlayDataLoader` (2), `LoadedModManager` (hot reload), `ShortHashGiver`, `StaticConstructorOnStartupUtility.ReportProbablyMissingAttributes` (dev), `DefOfHelper.RebindAllDefOfs`, `PathFinderMapData` (2), `FastTileFinder`, `Dialog_SaveFileList`. `ThreadPool.QueueUserWorkItem` in `FleckSystemBase`, `GenThreading.ParallelForEach` (AutoResetEvent), `Ionic.Zlib.ParallelDeflateOutputStream`.
- Totals: 34 Assembly-CSharp files reference Thread/ThreadPool/Task/Parallel (67 lines).
- iOS: threads supported under IL2CPP (reported: "iOS (IL2CPP) … Supports threads: Yes"). Concerns (inferred, not tested): default secondary-thread stack size on iOS vs XML recursion depth (`XmlInheritance`, `DirectXmlToObject`), and `Environment.ProcessorCount`-driven parallelism degree (`GenThreading`, `FleckSystemBase`).
- Main-thread assertions: `UnityData.IsInMainThread`; `ContentFinder<T>.Get` refuses off-thread (`ManagedThreadId` compare).
- `Environment`: `ProcessorCount`, `GetCommandLineArgs` (`Root`, `GenCommandLine`, `ResolutionUtility`, flags seen: `savedatafolder`, `legacy-xml-deserializer`, `popupwindow`), `Environment.StackTrace` (`MaterialAllocator` debug only), `SpecialFolder.Desktop` (`LanguageReportGenerator`, dev). No `Process.Start` except `GenCommandLine.Restart` (unsupported under IL2CPP per docs).
- `Application.OpenURL` (`Dialog_Options` folder buttons, `LogSimple`, `ListableOption_WebLink`, soundtrack store links), `Application.Quit` (`SteamManager`, `UIRoot_Entry`, `Root.Shutdown`), `Application.runInBackground=true` during load (`Root`, `PrefsData`). Backgrounding on iOS will suspend the load threads (inferred).
- System.IO: heavy `DirectoryInfo/FileInfo` enumeration of `Data/**` (1.6k XMLs), `SafeSaver` (File.Move with `.new`/`.old` suffixes), `Directory.Delete` of temp folder at shutdown (`Root.Shutdown`). No `System.Net`/`HttpClient`/sockets; `UnityWebRequest` only for mod audio (`ModContentLoader` AudioClip). `System.Net` is imported in `Page_ModsConfig` only for a using.
- Memory: not measured. Def loading builds one combined `XmlDocument` of all active mods' defs plus resolved inheritance nodes; expect a large managed heap. Needs profiling on device (not tested).

## 8. Save / config paths (measured)
- Root = `GenFilePaths.SaveDataFolderPath`: command-line `-savedatafolder=<path>` override; else editor `<project>/SaveData`; else `OSXPlayer/OSXEditor`: `Directory.GetParent(persistentDataPath)/RimWorld` (reported: macOS player `persistentDataPath` = `~/Library/Application Support/unity.<company>.<product>`); else **`Application.persistentDataPath`**, so iOS (reported: `/var/mobile/Containers/Data/Application/<guid>/Documents`).
- Subfolders (auto-created by `FolderUnderSaveData`): `Config` (`Prefs.xml`, `KeyPrefs.xml`, `ModsConfig.xml`, `Knowledge.xml`, `LastPlayedVersion.txt`, `DevModeDisabled`, `Mod_<id>_<name>.xml` mod settings), `Saves` (`*.rws`), `Scenarios` (`.rsc`), `ModLists` (`.rml`), `Ideos` (`.rid`), `Xenotypes` (`.xtp`), `Xenogerms` (`.xgm`), `CameraConfigs` (`.ccg`), `External` (`.rwh`), `Screenshots`, `DevOutput`.
- `TempFolderPath` = `Application.temporaryCachePath`; `Root.Shutdown` deletes everything in it.
- Dev tools write to `Application.dataPath + "\\woundDump"` / `"\\atlasDump_*"` (`DebugToolsMisc`, `DebugActionsMisc`): dev-only, bad on iOS (read-only), safe to ignore.
- Mac-specific branch means iOS will not collide with it; no `Environment.SpecialFolder` use on the main path.
- Because saves live in `persistentDataPath`, app updates keep them (reported). Sideload/StikDebug re-sign changes the bundle id's GUID path unless the id is kept (inferred).

## Recommended minimal patch list for the probe (all inferred / not tested)
1. `SteamManager.InitIfNeeded` → no-op early return (and `SteamManager.Update/ShutdownSteam` already guard on `initializedInt`).
2. Replace `DirectXmlToObjectNew` with a non-emitting implementation (or route to `DirectXmlLoader` and seed AOT generics).
3. `PlanetLayer.GetOrCreateTileFactoryMethod`: use `ConstructorInfo.Invoke` or a switch factory. `NativeArrayUtility.ArrayAccessor<T>`: use `FieldInfo.GetValue` (slower), `ToArray()`, or a per-type cache.
4. `GenFilePaths.OfficialModsFolderPath/ModsFolderPath`: point at a bundled `Data/` copy (e.g. `<dataPath>/GameData` or `persistentDataPath/Data`), ship an empty `Mods`.
5. `LoadableXmlAsset(FileInfo, …)`: replace `MemoryMappedFileSpanWrapper` with `File.ReadAllBytes`.
6. `GenCommandLine.Restart`: stub. Add a preserve-everything `link.xml` for `Assembly-CSharp`.
7. `AnyEnum`/`GenericConverter`: replace `Expression.Compile` with `Convert.ChangeType` or an `Enum` cast.

## Top Track B risks (ranked)
1. Content: art/audio/shaders in macOS-built `resources.assets` + five `resources_*` AssetBundles (≈262 MB), not loose. Need an iOS re-export path. Custom shaders have no source.
2. `DirectXmlToObjectNew` IL emission (15 `DynamicMethod`s) = every def load. Needs a rewrite or the legacy path plus AOT seeding.
3. IL2CPP generics and stripping hazards: `MakeGenericMethod`/`MakeGenericType` over value types (`ObjectFromXml<T>`, `Scribe_Universal.LookInternalMisc<T>`, `ConvertHelper` `List<T>`), whole-assembly reflection (`GenTypes.AllTypes`, `StaticConstructorOnStartup`, Defs, Comps).
4. Steam init exits on missing native lib; patchable but fatal if missed.
5. Burst/ILPP: shipped DLL pre-processed, `lib_burst_generated.bundle` is Mac-only; iOS build and fallback behaviour untested. Plus IMGUI/mouse-only input (no touch code), `Data/` path collision with iOS `dataPath`, and the memory budget.
