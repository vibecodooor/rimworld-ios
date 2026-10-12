# Track A kill test: Mac Unity player + Mono on iOS

Date: 2026-10-07. Scope: read-only. The bundle `RimWorldMac-nosteam.app` was never modified.
Everything below is derived from arm64 slices thinned into
`$RW_WORK/rw-tracka/`.

Labels: **[measured]** = produced by a tool run on the binaries or SDK. **[inferred]** = reasoned from measurements.
**[not tested]** = not tried.

Tools: `lipo -thin`, `otool`, `nm`, `strings`, `objdump --macho`, `xcrun dyld_info -imports/-exports/-objc`,
`codesign`, and a throwaway iOS-Simulator `dlopen` probe (see section 4).
SDKs: iPhoneOS27.1.sdk (iOS target) and MacOSX27.0.sdk (headers only, used to classify selectors).

## 0. Bundle facts [measured]

| item | value |
|---|---|
| Unity player | 2022.3.35f1 (`CFBundleGetInfoString`) |
| `UnityPlayer.dylib` arm64 slice | 26.4 MB, `LC_BUILD_VERSION` platform 1 (macOS), minos 11.0, sdk 11.1, MH_DYLIB, two-level namespace |
| `libmonobdwgc-2.0.dylib` | 3.46 MB, platform 1, minos 11.0, **flat namespace** (no `MH_TWOLEVEL`), install name `@executable_path/../Frameworks/MonoEmbedRuntime/osx/...` |
| `libmono-native.dylib`, `libMonoPosixHelper.dylib` | platform 1, minos 11.0. native is flat-namespace; PosixHelper is two-level |
| `lib_burst_generated.bundle` | MH_DYLIB (not MH_BUNDLE), platform 1, 0 undefined symbols, 0 dependencies |
| `steam_api.bundle/.../libsteam_api.dylib` | MH_DYLIB, platform 1, minos 27.0, deps = libc++ and libSystem only |
| Main exe `RimWorld by Ludeon Studios` | 49 KB, links only `UnityPlayer.dylib`, libc++, libSystem. It is a stub that calls `PlayerMain` |
| Signing | ad-hoc, no entitlements, no hardened runtime flag |

The Mono libs sit in `Contents/Frameworks/` here, but their install names and `UnityPlayer` strings reference `Frameworks/MonoEmbedRuntime/osx`.
`MonoBleedingEdge/etc/mono` is at `Contents/MonoBleedingEdge`. Whether this layout loads on macOS was not tested; it does not affect the verdict.

## 1. Frameworks UnityPlayer links vs iOS SDK [measured]

The iOS SDK check lists `System/Library/Frameworks/*.framework` in iPhoneOS27.1.sdk.

| result | frameworks |
|---|---|
| **Absent on iOS (6 of 23)** | **AppKit, Cocoa, Carbon, OpenGL, Quartz, SecurityFoundation** |
| Present on iOS (17) | Foundation, CoreFoundation, CoreGraphics, QuartzCore, Metal, CoreVideo, CoreMedia, CoreAudio, AudioUnit, AVFoundation, Security, CFNetwork, SystemConfiguration, CoreServices, GameController, IOKit, IOSurface |

Notes:
- The "present" frameworks are only partly equivalent. IOKit, CoreServices, CoreGraphics, CoreVideo and Security
  exist on iOS but lack many macOS symbols (section 2).
- On the iOS 27.0 simulator runtime, the `AudioUnit` binary is not present even though an SDK stub exists.
  It was the first dependency to fail after the other install names were rewritten. It needs repointing to AudioToolbox, which is trivial.
- All install names use macOS-style `Versions/A/<Name>` paths. iOS frameworks are flat, so every load command would have to be rewritten.
  This was proven in the probe: CoreFoundation `Versions/A` failed for `libmonobdwgc`.

## 2. Undefined symbols and ObjC classes in UnityPlayer.dylib [measured]

Method: `dyld_info -imports` gives 916 imports with their source library. Each was checked against the union of all exports
(symbols plus `objc-classes`) of the 749 `.tbd` files in the iPhoneOS SDK.
The SDK stubs are iOS-target only, so "absent" means the symbol is not exported by any iOS system library.

| imported from | imports | absent on iOS |
|---|---|---|
| libSystem | 373 | 0 |
| libc++ | 86 | 0 |
| CoreFoundation | 84 | 0 |
| IOKit | 50 | 1 (`IODisplayCreateInfoDictionary`) |
| CoreVideo | 47 | 15 (10 `CVDisplayLink*`, 5 `CVOpenGLTexture*`) |
| libobjc | 34 | 0 |
| CoreGraphics | 33 | 25 (display enumeration, mode switching, `CGWarpMouseCursorPosition`, `CGEventCreateMouseEvent`, etc.) |
| AVFoundation | 28 | 2 (two `AVCaptureSessionPreset` constants) |
| AppKit | 26 | 25 (7 constants/functions plus 18 class/metaclass symbols) |
| Foundation | 25 | 1 (`NSAppleEventManager`) |
| CoreMedia | 21 | 0 |
| Metal | 21 | 0 |
| OpenGL | 19 | 15 (`CGLChoosePixelFormat`, `CGLCreateContext`, ...) |
| Security | 16 | 11 (`SecKeychain*`, `SecTrustSettings*`, X509 OIDs) |
| Carbon | 11 | 11 (`TISCopy*`/`TISGetInputSourceProperty` keyboard input sources, `LMGetKbdType`, `GetCurrentEventTime`) |
| AudioUnit / CoreAudio / CFNetwork / IOSurface / GameController / QuartzCore / SystemConfiguration | 10 / 6 / 6 / 5 / 3 / 2 / 2 | 0 |
| CoreServices | 8 | 3 (`Gestalt`, `UCKeyTranslate`, `UpdateSystemActivity`) |
| **Total** | **916** | **109 (11.9%)** |

Absent 109 = 90 C functions or constants + 19 ObjC class/metaclass symbols.
The 109 does not include macOS-only ObjC selectors, which dyld cannot see (below).

### ObjC classes

72 `_OBJC_CLASS_$_` imports. Of these:
- **15 are absent on iOS** (14 AppKit, 1 Foundation): `NSApplication`, `NSWindow`, `NSView`, `NSViewController`, `NSScreen`, `NSEvent`, `NSCursor`,
  `NSOpenGLContext`, `NSPasteboard`, `NSTrackingArea`, `NSBitmapImageRep`, `NSImage`, `NSWorkspace`, `NSInputManager`, `NSAppleEventManager`.
- `NSColor` resolves against a symbol token in `UIKit.tbd`. That is presence only; API compatibility was not tested.
- Rendering classes present on iOS: `CAMetalLayer` plus 25 `MTL*Descriptor` classes, `GCController`, `AV*`.

**UnityPlayer subclasses AppKit** (`dyld_info -objc`, 363 ObjC methods defined in the dylib):
- `PlayerApplication : NSApplication` (overrides `sendEvent:` and `isActive`)
- `PlayerWindow : NSWindow`
- `UnicodeInputView : NSView <NSTextInputClient>`, with `PlayerWindowView : UnicodeInputView`
- `AchievementWrapper`, `LeaderboardWrapper : NSViewController`
- `PlayerWindowDelegate <NSWindowDelegate>` with about 16 window callbacks
- `PlayerAppDelegate` with about 22 methods, including `applicationDidFinishLaunching:`, `ToggleFullscreen:`, occlusion state and the timer-driven `UpdatePlayer`
- 20-plus `UnityPLCrash*` classes (PLCrashReporter). These are portable except for Mach exception ports.

The player's main loop and entry point are AppKit-based: `PlayerMain(int,const char**)`, then `PlayerApplication` as the principal class.
The main exe is only the stub that calls it. That loop would have to be replaced or emulated.

### Selectors

`__objc_selrefs` has 1017 unique selectors. Classification by identifier presence in headers is heuristic [inferred]:

| class | count |
|---|---|
| appear in iOS SDK headers (Foundation, UIKit, QuartzCore, Metal, ...) | 580 |
| appear only in macOS AppKit headers | **120** |
| appear in neither (Unity-defined, PLCrashReporter, C++ interop) | 317 |

Of the 120 AppKit-only selectors, 54 are Unity-defined overrides and delegate callbacks that the shim has to *drive*.
The other ~66 are calls the shim has to *answer*. Key examples:
- Window: `initWithContentRect:styleMask:backing:defer:`, `makeKeyAndOrderFront:`, `toggleFullScreen:`, `setPresentationOptions:`, `frameRectForContentRect:styleMask:`, `convertRectToBacking:`, `occlusionState`
- Events: `mouseDown:` ... `otherMouseDragged:`, `scrollWheel:`, `scrollingDeltaX`, `hasPreciseScrollingDeltas`, `keyDown:`, `flagsChanged:`, `interpretKeyEvents:`, `eventWithCGEvent:`, `pointingDeviceType`
- Cursor and tracking: `addCursorRect:cursor:`, `initWithImage:hotSpot:`, `addTrackingArea:`, `invalidateCursorRectsForView:`
- Text input: `firstRectForCharacterRange:actualRange:`, `markedRange`, `validAttributesForMarkedText`, `currentInputManager`
- GL: `initWithCGLContextObj:`, `lockFocus`
- Workspace and file: `sharedWorkspace`, `launchApplicationAtURL:options:configuration:error:`, `openFile:withApplication:`
- Pasteboard: `declareTypes:owner:`, `setString:forType:`

Total shim surface [inferred, rounded]: **~109 missing C symbols + 19 classes + ~120 selectors + 4 subclassed bases + 2 protocols.**
Together with the CoreGraphics display and event APIs, CGL, CVDisplayLink and Carbon TIS, that is a re-implementation of the AppKit windowing, event, cursor and IME layer.
It is not a thin shim.

### Metal view integration

- `CAMetalLayer` is imported. `MTKView` is **not** referenced [measured].
- It is a layer-backed `NSView` (`UnicodeInputView`), not an MTKView. Selectors found: `makeBackingLayer`, `setWantsLayer:`, `setLayer:`,
  `setDevice:`, `setPixelFormat:`, `setFramebufferOnly:`, `setDrawableSize:`, `setContentsScale:`, `nextDrawable`, `setColorspace:`,
  `setWantsExtendedDynamicRangeContent:`.
- `setDisplaySyncEnabled:` is macOS-only on CAMetalLayer [inferred from API knowledge, not checked in headers].
- The Metal side is therefore the portable part: all 21 Metal imports and `CAMetalLayer` exist on iOS.
  A UIView with `+layerClass = CAMetalLayer` could host it, but only via a fake NSView or NSWindow object model.
- macOS-only Metal usage [measured selectors, semantics inferred]: `synchronizeResource:`, `didModifyRange:`, `setStorageMode:`, `supportsFeatureSet:`, `isRemovable`.
  There are about 5 of these. They imply MTLStorageModeManaged paths that iOS lacks.
- GL is also linked: `GfxDeviceGLES.cpp` strings exist, plus 15 CGL and 5 CVOpenGL imports and `NSOpenGLContext`.
  These can be stubbed if Metal is forced, but the symbols must exist to load the dylib [inferred].
- Textures: UnityPlayer string table lists BC1/BC3/BC4/BC5/BC6H/BC7 and DXT. iOS Apple GPUs do not support BCn textures [inferred, not tested].
  The macOS-built `resources.assets` almost certainly contains BCn, so a transcode would be needed. That is a Track B risk too.

## 3. Mono runtime (`libmonobdwgc-2.0.dylib`)

- **Unity fork, Mono 6.13.0 [measured].** Strings show `/Users/bokken/build/output/Unity-Technologies/mono/...`, `Mono JIT compiler version %s`,
  `6.13.0`, and 75 exported `mono_unity_*` symbols.
- Exports: 2141 external symbols (`nm -gU`); `dyld_info -exports` lists 2144 names [measured].
- Boehm GC; strings show `--gc=[sgen,boehm]` text and the lib name is `bdwgc` [measured].
- **JIT, AArch64** [measured]: `exceptions-arm64.c`, `mono-codeman.c`, `mono_compile_method`, `mono_jit_init_version`,
  `mono_jit_thread_attach`, `sys_icache_invalidate` (8 call sites).
- **Interpreter is present** [measured strings, enabled status inferred]:
  - `interp/interp.c`, `interp/transform.c`, `interp_exec_method`, `interp_create_method_pointer`, `interp_runtime_invoke`
  - the option strings `--interp`, `--interpreter`, `--full-aot-interp`, `--llvmonly-interp`, `interp-only=`
  - the feature string `Interpreter:   yes`
  - the exported `mono_ee_interp_init`
  - `interp-stubs.c` also appears. This is normal for upstream Mono, which compiles both stubs and real code.
- **AOT runtime** [measured]: `aot-runtime.c`, `aot-compiler.c`, `mono_aot_register_module`, `mono_install_load_aot_data_hook`, and the error text
  "Attempting to JIT compile method '%s' while running in aot-only mode".
  Exports `mono_jit_set_aot_mode` and `mono_jit_set_aot_only`.
  There is no LLVM in this build: "--llvm not enabled in this runtime".
- So a no-JIT configuration exists in code, either interp-only or AOT plus interp.
  Unity's embedding would have to call `mono_jit_set_aot_mode(MONO_AOT_MODE_INTERP_ONLY)` before `mono_jit_init`.
  Whether UnityPlayer does this or can be made to via flat-namespace interposition was **not tested**.
- UnityPlayer's Mono usage [measured]: it has **0 Mono imports**. It resolves Mono by `dlopen` and `dlsym` of `libmonobdwgc-2.0.dylib`.
  289 distinct `mono_*` names appear as strings. 287 exist in the exports; the 2 missing are the optional
  `mono_gc_set_heap_validate_frequency` and `mono_gc_set_heap_verifier_callback`. 56 of them are `mono_unity_*`.
  So the Mono API contract is internally consistent.
- Unexercised on iOS [not tested]: the Unity-specific interpreter behaviours (`mono_unity_liveness`, `mono_unity_thread_fast_attach`) were not run.
  They may assume JIT frames.

## 4. Can these Mach-O files load in an iOS process? (dlopen probe)

Method [measured]. A real-device probe was impossible (no device attached). Instead:
1. Built a tiny iOS-Simulator arm64 C program that `dlopen`s each file.
2. Created a throwaway simulator `rw-tracka-scratch` (iPhone 17, iOS 27.0 runtime) and ran the probe with `simctl spawn`.
3. Deleted the simulator afterwards.

The simulator's dyld enforces the same platform and install-name logic as device dyld [inferred]. It does not enforce device AMFI, JIT or W^X, so those results are not covered.

| experiment | result |
|---|---|
| A. original binaries (platform 1) | **All six refused**: `mach-o file ..., but incompatible platform (have 'macOS', need 'iOS-simulator')` |
| B. `LC_BUILD_VERSION.platform` patched to 7 on copies, then ad-hoc re-signed | `UnityPlayer`: `Library not loaded: .../Carbon.framework/Versions/A/Carbon`.<br>`libmonobdwgc`: `Library not loaded: .../CoreFoundation.framework/Versions/A/CoreFoundation`.<br>`libmono-native`: `Library not loaded: .../GSS.framework/Versions/A/GSS`.<br>`libMonoPosixHelper`: `Symbol not found: _syslog$DARWIN_EXTSN`.<br>**`lib_burst_generated.bundle`: LOADED. `libsteam_api.dylib`: LOADED.** |
| C. install names flattened (`Versions/A/X` to `X`) on the Mono libs | `libmonobdwgc`: `symbol not found in flat namespace '_syslog$DARWIN_EXTSN'`.<br>`libmono-native`: `_mono_add_internal_call_with_flags` (only needs libmonobdwgc loaded first).<br>`libMonoPosixHelper`: `_syslog$DARWIN_EXTSN` |
| D. UnityPlayer with AppKit, Carbon, Cocoa, OpenGL, Quartz and SecurityFoundation repointed to libSystem and iOS paths flattened | next failure: `AudioUnit.framework/AudioUnit` (repointable). Further failures would be the 109 absent symbols and 15 classes (dyld reports one at a time) |

Conclusions:
- iOS dyld rejects macOS-platform Mach-O outright. Patching the platform field is a one-byte change.
  It is not a security barrier but means the binaries must be modified copies [measured].
- `libmonobdwgc` has only 2 undefined symbols absent on iOS, in the SDK stubs check: `syslog$DARWIN_EXTSN` (rebindable to `syslog`) and
  `pthread_jit_write_protect_np`. So the Mono runtime is **close to loadable** [measured].
- The two Mono libs and `libMonoPosixHelper` therefore need only load-command and import rebinding. The 109-symbol AppKit/Carbon/GL/CG gap sits entirely in UnityPlayer.
- Burst and Steam plugins load as-is after the platform patch. They are not the problem [measured].
  Whether Burst code is used by this build, or can run (Unity function-pointer ABI), was not tested.

### W^X / JIT [measured, then inferred]

- `libmonobdwgc` imports `pthread_jit_write_protect_np` (2 call sites, forming a nested enable/disable counter inside `mono-codeman.c`), `mmap` (9 sites),
  `mprotect` (2) and `sys_icache_invalidate` (8). The local symbol `_mono_setmmapjit` exists.
  The mmap flag translation ORs `0x800` (`MAP_JIT`) when bit 9 of Mono's flags is set. So it is the Apple-Silicon `MAP_JIT` path.
- **The iOS SDK header declares `pthread_jit_write_protect_np` `__API_UNAVAILABLE(ios, tvos, watchos, driverkit)`** (iPhoneOS27.1.sdk `usr/include/pthread/pthread.h`,
  line 586-588). It is not in any iOS `.tbd`. iOS offers `pthread_jit_write_with_callback_np` instead, from iOS 17.4, and it requires a JIT-write-allowlist entitlement.
  So the stock Mono code manager would need patching [measured for the header; interpreter workaround inferred].
- Per, JIT via StikDebug is permitted as a launch method. On TXM devices Mono's code manager would still need the `JIT26PrepareRegion`/`JIT26Detach` protocol.
  That is real runtime work [inferred, from].
- **If Mono is switched to interp-only, none of the JIT concerns apply.** The interpreter, Mono's AOT-interp mode and `mono_jit_set_aot_mode` are all in this binary (section 3).
  This is the one genuinely positive finding of the test.
- Entitlements: the bundle is ad-hoc signed with no entitlements and no hardened-runtime flag [measured].
  An iOS build would be dev-signed with `get-task-allow` anyway. No macOS entitlement (JIT, unsigned executable memory) is carried over.
- `dlopen` of `.dylib` and `.bundle`: iOS can `dlopen` embedded dylibs if they are in the app bundle's `Frameworks` and signed with the same team [inferred].
  The plugins here are MH_DYLIB, not MH_BUNDLE, so that point does not arise. MH_BUNDLE loading was not tested.

## 5. Verdict

**KILL Track A.**

**Single most decisive reason:** `UnityPlayer.dylib` is not a renderer that can be hosted. It is the macOS application.
`PlayerMain` runs `PlayerApplication : NSApplication`, whose `PlayerWindow : NSWindow` and `PlayerWindowView : UnicodeInputView : NSView <NSTextInputClient>`
own the Metal layer, display link, event queue, cursor, IME and fullscreen state.
Running it on iOS means writing a working AppKit + Carbon + CGL + CoreGraphics-display subset on top of UIKit:
about 109 missing C symbols, 19 classes, ~120 selectors, 4 subclassed base classes and 2 protocols, in addition to the Mono JIT/W^X rework and BCn texture transcoding.
Nothing in it would be reusable for Track B, and every part must be correct for the player to even finish initialising.
The hypothesis (AppKit/UIKit gap kills it before the runtime question matters) is confirmed by measurement.

Surprises, none of which change the verdict:
- Mono is closer than expected: only 2 iOS-absent imports, and an interpreter plus AOT-interp runtime is compiled in.
- Metal is the only renderer that matters: no MTKView, just a `CAMetalLayer` on a layer-backed view.
- The Burst and Steam plugins load after a one-field platform patch.

**Smallest next experiment (only if the user wants the last bit of doubt removed; not recommended):**
Build a stub dylib that exports the 109 symbols and 15 classes as no-ops, repoint UnityPlayer's six absent framework load commands to it,
and see how far `PlayerMain` gets on a simulator or device before it hits an unimplemented selector.
That measures the effort but does not make the game run.

**Reusable for Track B:** the Mono interpreter findings are relevant only if Track B ever needs the Mono backend (it is IL2CPP by decision, so no).
The BCn texture finding applies to Track B's asset pipeline.

## 6. Not tested

- Actual device launch, TXM or JIT26 behaviour, and any StikDebug interaction.
- Whether the as-installed bundle layout loads and runs on this Mac.
- Whether UnityPlayer can be made to call `mono_jit_set_aot_mode`, and whether the interpreter handles Unity's `mono_unity_*` APIs.
- BCn support on the target device's GPU; asset-side texture formats.
- `NSColor` and other symbols that are present on iOS under the same name but may have different semantics.
- MH_BUNDLE dlopen on iOS; Burst usage by RimWorld.
- Selector classification is header-token heuristic (120 AppKit-only selectors is approximate).
