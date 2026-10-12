# Emit-patch prototype: design + results

Target: RimWorld 1.6.4871 rev595, Unity 2022.3.35f1, Mono build, read-only
`RimWorldMac-nosteam.app`. Date: 2026-10-07. Bundle never modified; all work on
copies under `$RW_WORK/rw-emit/`.
Tool sources owned by this task: `tools/transforms/` (`emit_patch.cs` +
`patchtool.csproj`, `aot_seed.py`, `verify_harness.cs`). No other repo files touched.

Labels: **measured** = executed/read directly. **inferred** = reasoning.
**not tested** = no execution (esp. anything needing Unity iOS or a device).

## 1. Salvage: what the previous agent actually finished (measured)

The prior session left usable legwork but no tool and no report:

- `Assembly-CSharp.dll` copy: sha256 `6d06b881…f1e5d2148` — **matches the bundle
  original** (re-hashed both sides this session). `Assembly-CSharp-firstpass.dll`
  copy likewise matches (`e6cbebb5…77e858`).
- 9 decompiled `.cs` files (ilspycmd 11.0.0.9375; current is 11.1.0.9782, noted in
  `ilserr.txt`): `LoadedModManager`, `Verse_DirectXmlLoader`, `Verse_GenCommandLine`,
  `Verse_GenFilePaths`, `Verse_LoadableXmlAsset`, `Verse_Steam_SteamManager`,
  `Verse_GenericConverter`, `LudeonTK_NativeArrayUtility` — all verified non-empty
  and consistent with the canonical `rw-managed/src/acs` decompile. Salvaged as
  reference (the patch tool resolves members from metadata, not from these files).
- `ParseAndProcessXML.cs`: **empty (0 bytes)** — re-read the method from
  `rw-managed/src/acs/Verse/LoadedModManager.cs` (`ParseAndProcessXML`, line 329;
  `flag = !GenCommandLine.CommandLineArgPassed("legacy-xml-deserializer")` at line 389).
- No `tools/transforms/` files existed; no report was written. Nothing was committed.

## 2. Decision: legacy+seeding vs full rewrite of DirectXmlToObjectNew

**Decision: legacy+seeding (force the shipped legacy deserializer + AOT-seed its
generic surface). No rewrite of `DirectXmlToObjectNew`.**

Reasons (measured unless noted):

1. A shipped, tested fallback exists: `DirectXmlLoader.DefFromNode` →
   `DirectXmlToObject.ObjectFromXml<T>` (pure reflection + `MakeGenericMethod` +
   `Delegate.CreateDelegate`; `Verse/DirectXmlToObject.cs`, 399 lines, zero
   `DynamicMethod`/`ILGenerator` references — grep count 0, measured). It is the
   exact code path the game used before the Emit-based optimizer, selected by the
   `legacy-xml-deserializer` command-line flag.
2. The Emit optimizer is large: `DirectXmlToObjectNew.cs` is 1,477 lines with ~505
   `Emit` lines across 15 `DynamicMethod` factories plus `EmitIlTo*` helpers, with
   delegate caches (`parseMethods`, `parseListItemMethods`, `parseDefMethods`) and
   a shared-body specialization (`TypeCanBeDeserializedWithSharedBody`). A rewrite
   means re-implementing subtle semantics (cross-ref registration, `Class=`
   overrides, MayRequire filtering, `SlateRef`/flags-enum/custom-loadable field
   kinds) with no Unity-side debugger to diff behavior — high regression risk.
3. Dead-code proof (measured via Cecil memberref scan of the patched DLL): the
   **only** caller of any `DirectXmlToObjectNew` member outside the type itself is
   `LoadedModManager.ParseAndProcessXML -> DefFromNodeNew`. Forcing the legacy flag
   therefore quarantines 100% of the Emit surface for def loading with a 2-instruction
   patch (T1). The remaining `Create*` factories stay in the assembly but are never
   invoked through the def pipeline.
4. The legacy path's own risk — `MakeGenericMethod` over value types
   (`ObjectFromXml<float>`, `<IntVec3>`, `List<IntVec3>`, `Dictionary<ThingDef,float>`
   shape) — is addressable declaratively: `aot_seed.py` enumerates the concrete
   instantiations from source (382 distinct collection instantiations, 297 structs,
   398 enums, 218 `Def` subclasses; top: `List<IntVec3>` 209 fields, `List<int>` 72,
   `HashSet<IntVec3>` 64) and emits `link.xml` (preserve-all, vanilla-first per
 plus `AotSeeds.cs` with explicit `Touch()` instantiations. IL2CPP
   supports `MakeGenericMethod` at runtime for already-generated instantiations;
   the seed file + `link.xml` is the standard mechanism to force codegen.
5. Performance is explicitly deferred (inferred): the Emit path is a startup
   optimizer; legacy reflection is slower but correct. Def loading happens once per
   launch on a background thread; per-frame game code does not touch this path.
   If profiling on the iPad target later shows load-time pain, a rewrite can
   revisit this — with a working game to A/B against.

## 3. Transform tool (`tools/transforms/emit_patch.cs`, C# + Mono.Cecil 0.11.5)

Build: `dotnet build patchtool.csproj --source <nuget-cache>` (offline; Cecil via
direct `Reference`/`HintPath`, no PackageReference). Runs on dotnet 10 at
`/opt/homebrew/bin/dotnet` (measured: build + all runs this session).
Usage: `patchtool <input.dll> <output.dll> [--only T1,..] [--force] [--skip-hash]`.

| ID | Target | Edit | Identity check |
|----|--------|------|----------------|
| T1 | `LoadedModManager.ParseAndProcessXML` | `ldstr "legacy-xml-deserializer"; call CommandLineArgPassed` → `nop; ldc.i4.1`, so `flag=false` → legacy `DefFromNode` branch always | exact ldstr+call pattern must match; else fail (or idempotent-skip if already patched) |
| T2 | `Verse.Steam.SteamManager.InitIfNeeded` | body → bare `ret` (`initializedInt` stays false; `Update`/`ShutdownSteam` already guard) | body must reference `Steamworks.SteamAPI`; stale EH/locals cleared |
| T3 | `LoadableXmlAsset..ctor(FileInfo,ModContentPack)` | whole body rebuilt: `File.ReadAllBytes` + UTF-8 BOM strip + `XmlReader` parse (same `XmlReaderSettings`, same catch-log-null shape) | ctor must reference `MemoryMappedFileSpanWrapper`; framework members resolved from game's own `mscorlib`/`System.Xml` |
| T4 | `GenFilePaths.GetOrCreateModsFolder` | head-injected short-circuit via `$$iOSModsRedirect`: non-editor `"Data"`/`"Mods"` → `persistentDataPath/iOSGameData/<name>` (created); else original path | method + `UnityData` fields must exist |
| T5 | `GenCommandLine.Restart` | body → bare `ret` | body must reference `System.Diagnostics.Process` |
| T6 | `GenericConverter.GenerateFunc<In,Out>` | rebuilt without `Expression.Compile`; new `$$ConvertBoxed` helper (`Enum.ToObject` for enum targets, `Convert.ChangeType` otherwise), bound via `Delegate.CreateDelegate`+`MakeGenericMethod` | body must call `Expression.Compile` |
| T7 | `PlanetLayer.GetOrCreateTileFactoryMethod` | rebuilt on cached `ConstructorInfo` via injected `$$TileFactoryClosure` (same `tileCreatorFunc` field, same missing-ctor throw) | body must use `Reflection.Emit` |
| T8 | `NativeArrayUtility.ArrayAccessor<T>.cctor` | `Getter` = open delegate to `List<T>.ToArray` (copies; same values) | cctor must use `Reflection.Emit` |

Cross-cutting: input sha256 validated against the measured bundle hash
(`6d06b881…f1e5d2148`; `--skip-hash` override); idempotence via marker type
`Verse.iOSPatch/iOSPatchAppliedAttribute` (re-run skips all 8 — measured);
per-run JSON sidecar (`.patchlog.json`); `--only` for single-transform runs.

Known limitation (measured): T3 resolves `FileInfo.FullName`/`DirectoryInfo.FullName`
through base-class `FileSystemInfo` — the naive `Properties.First` lookup fails on
the game's legacy `mscorlib` surface; the tool walks base types (`PropGet`,
`FindMethodBase`). Same pattern applied to `Dispose`/`ToString`.

## 4. AOT-seed analysis (`tools/transforms/aot_seed.py`, stdlib-only)

`python3 aot_seed.py --src <decompiled-acs> --out <dir>` → `link.xml`,
`AotSeeds.cs`, `seed-report.txt`. Measured on 9,213 files:

- 382 distinct `List<>/Dictionary<,>/HashSet<>` field instantiations with
  value-type args; 297 structs, 398 enums, 218 `Def` subclasses
  (`DefDatabase<>` reference-type targets, covered by preserve-all).
- Top: `List<IntVec3>` 209, `List<int>` 72, `HashSet<IntVec3>` 64,
  `List<PlanetTile>` 48, `List<float>` 40.
- `AotSeeds.cs`: 172 `TouchList_X/TouchDict_X` pairs with fully qualified names
  (`ApparelUtility.LayerGroupPair`, `PositionData.Data`, `GenThreading.Slice`,
  …); all 172 short names verified present in source as struct/enum (0 missing).
- `link.xml`: preserve-all for `Assembly-CSharp`, `firstpass`, Steamworks.NET stub
  note. `AotSeeds.Touch()` must run before `PlayDataLoader` (not tested — needs
  the Unity iOS project, which does not exist yet).

## 5. Test results (measured, no Unity iOS / no device)

- **Cecil re-read**: patched DLL (15,765,504 bytes, 90,785 methods) re-reads with
  **0 bad method bodies** (all 90,785 IL bodies + EH tables parse). Two real bugs
  found and fixed by this check: (a) missing `ExceptionHandler.HandlerEnd` in the
  rebuilt T3 ctor, (b) stale `ExceptionHandlers`/locals left after T2/T5 body
  clearing — both corrupted the output until fixed.
- **Per-transform checks** (all PASS): T1 no `CommandLineArgPassed` remains +
  legacy `DefFromNode` call present; T2/T5 bare `ret`; T3 `File::ReadAllBytes`
  present, zero `MemoryMappedFile` refs in ctor, single catch handler kept; T4
  helper present + wired; T6 no `Expression.Compile`, helper present; T7
  `ConstructorInfo.Invoke` inside injected closure; T8 `ToArray` present.
- **Global Emit scan**: zero `DynamicMethod`/`ILGenerator` references in any
  method body **outside** the quarantined `DirectXmlToObjectNew` (whose only
  external caller, `ParseAndProcessXML`, now always takes the legacy branch).
- **Idempotence**: re-running the tool on the patched DLL skips all 8 transforms
  and copies input→output byte-identical (measured).
- **Desktop behavior harness** (`tools/transforms/verify_harness.cs`, all PASS):
  H1 BOM-strip/UTF-8 decode byte-identical to the original span semantics across 8
  cases incl. a 5 MB file; H2 `$$ConvertBoxed` parity with `Expression.Convert`
  for the exact `AnyEnum` call shapes (`int↔enum`, byte-backed, negative,
  `int.MaxValue`); H3 T4 redirect truth table (incl. editor + case-sensitivity);
  H4 T1 flag truth table (forced `Passed()=true` ⇒ legacy; documents original iOS
  behavior would take the Emit path). One harness expectation corrected during the
  run (lone `EF BB` bytes decode to a single U+FFFD — harness bug, not patch bug).
- **Not tested**: patched DLL execution (needs Unity player + iOS content);
  `AotSeeds` codegen under IL2CPP; `MemoryMappedFile`-free load of real 1,672-XML
  corpus; `persistentDataPath` writability; save/load on device.

## 6. Risks / next steps

1. Legacy-path performance on device (load time) — measure on the iPad target;
   rewrite `DirectXmlToObjectNew` only with A/B data.
2. `DirectXmlToObject` legacy path still uses `MakeGenericMethod` +
   `CreateDelegate` over value types at runtime — covered by seed + `link.xml` in
   theory; first IL2CPP iOS build is the real test.
3. `ModDdsLoader` also uses `MemoryMappedFileSpanWrapper` (measured,
   `Verse/ModDdsLoader.cs:13`) — user-mods-only path, out of vanilla scope, left
   unpatched deliberately.
4. Content risk unchanged and dominant: macOS-built `resources.assets` + 5 DLC
   bundles + compiled `Custom/...` shaders need an iOS re-export path (not this task).
5. `SteamManager.Update/ShutdownSteam` untouched (guarded no-ops post-patch);
   `UIRoot_Entry` "SteamClientMissing" dialog cosmetic patch not attempted.

## 7. Post-commit re-verification (8 Oct 2026; this session's task resumed)

Other sessions had since committed on top of this track (T9 open-generic
`CallAll` skip + T10 Steam-dialog branch patch — see `reports/patch-upgrades.md`;
T6/T7 redesigned; `AotSeeds.cs` curated via `probes/bootstrap/tools/fixseed.py`;
on-device bootstrap rungs in `reports/bootstrap.md`, `reports/new-colony.md`).
This session re-verified the CURRENT committed tool end-to-end (measured, no
Unity/device):

- `patchtool` (committed `tools/transforms/emit_patch.cs` + csproj) builds clean
  on dotnet 10 (0 errors, 8 pre-existing nullable warnings). NOTE: the binary
  must run with `DOTNET_ROOT=/opt/homebrew/Cellar/dotnet/10.0.400/libexec`
  exported or the apphost refuses to start (missing runtime).
- Fresh bundle copy (input sha `6d06b881…f1e5d2148`, matches bundle) → all 10
  transforms `ok-patched`; output sha `84241059…fdd2e`, 15,765,504 bytes —
  byte-matches the sha recorded in `reports/patch-upgrades.md` §3.
- Idempotence: re-run on patched DLL skips all 10 (`already applied`), output
  byte-identical (`cmp` clean).
- Independent Cecil re-read of the fresh output (scratch checker in temp dir,
  not committed): 89,791 method bodies, **0 bad**, EH tables parse; global
  Emit scan: **0** `DynamicMethod`/`GetILGenerator`/`Emit` references outside
  `DirectXmlToObjectNew` (quarantined per §2); **0** `System.Private.CoreLib`
  assembly refs (scrub works).
- Desktop harness (committed `tools/transforms/verify_harness.cs`, H1–H4):
  **ALL PASSED**.
- `aot_seed.py` re-run on the 9,213-file decompile reproduces the §4 census
  (structs=297, enums=398, collection instantiations=382, defs=218). Drift vs
  the device-used `probes/bootstrap/Assets/Scripts/AotSeeds.cs` is EXPECTED and
  benign: raw `aot_seed.py` output emits 172 short-name `Touch` pairs (some
  names unresolvable without namespace qualification); `fixseed.py` curates it
  down to 91 fully-qualified pairs by resolving namespaces against the
  decompile and dropping unresolvable ones. Bootstrap A/B (reports/bootstrap.md
  §3 item 11) then showed `AotSeeds.Touch()` calls are NOT load-bearing for def
  loading on device (`RW_NO_SEEDS=1` reaches rung (e) identically) — so the
  legacy path's generics resolve under IL2CPP without seeds. Whether
  `AotSeeds.cs` can be deleted outright (vs just skipping `Touch()`) is still
  open — the A/B build still compiled the file in.
- `link.xml` drift is likewise expected: raw output preserves only the 3 game
  assemblies; the device build additionally preserves `ISharpZipLib`,
  `Unity.Collections/Mathematics/Burst/TextMeshPro/UI`, `System.Xml` (Unity
  facades needed at link time).
- Temp artifacts from this re-verification live only under
  `$RW_WORK/rw-emit/verify_work/`
  (build outputs, fresh/patched DLL copies, scratch Cecil checker, harness run,
  seed re-run). Nothing added to the repo by this session except this §7.
- Still not tested: anything requiring Unity iOS or a device (unchanged from §5).
