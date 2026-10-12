# Track A kill test (read-only) — muse subagent report

Date: 2026-10-07. Scope: `RimWorldMac-nosteam.app` audited **read-only** (source never
modified; arm64 slices thinned via `lipo` into `$RW_WORK/rw-tracka-muse/`).
Unity version in binary: **2022.3.35f1 (011206c7a712)** (measured). iOS SDK for comparison:
iPhoneOS27.1 (Xcode 27.1). Each finding labeled **measured / inferred / not tested**.

## 1. Frameworks UnityPlayer.dylib links vs iOS SDK (measured)

26 `LC_LOAD_DYLIB`, all `/System/Library/Frameworks/…`, `LC_BUILD_VERSION` **platform 1
(macOS), minos 11.0, sdk 11.1** (measured via `otool -l` on thinned arm64 slice).

| Linked framework | In iOS 27.1 SDK? | Imports bound (`dyld_info -imports`) |
|---|---|---|
| Carbon | **ABSENT** | 11 |
| Cocoa (umbrella) | **ABSENT** | 0 (link only, no symbols) |
| AppKit | **ABSENT** | 26 |
| OpenGL | **ABSENT** | 19 (15 CGL* + 4 gl*) |
| Quartz (umbrella) | **ABSENT** | 0 (link only, no symbols) |
| SecurityFoundation | **ABSENT** | 0 (link only, no symbols) |
| IOKit | present | 50 |
| IOSurface | present | 5 |
| QuartzCore | present | 2 |
| GameController | present | 3 |
| Metal | present | 21 |
| AudioUnit | present | 10 |
| Security | present | 16 |
| CoreGraphics | present (subset) | 33 |
| CoreServices | present (subset) | 8 |
| SystemConfiguration | present | 2 |
| CoreVideo | present (subset) | 47 |
| CoreAudio | present | 6 |
| AVFoundation | present (subset) | 28 |
| CoreMedia | present | 21 |
| Foundation | present | 25 |
| CFNetwork | present | 6 |
| libc++.1 / libSystem / libobjc | present | 86 / 375 / 34 |

6 linked frameworks are absent from iOS; 3 of them (Cocoa, Quartz, SecurityFoundation)
are pure umbrella links with zero actual imports. The other 3 (Carbon, AppKit, OpenGL)
carry 56 imports. `dyld` resolves `LC_LOAD_DYLIB` paths at load: a missing system
framework path alone is fatal (inferred — standard dyld behavior; not executed on device).

## 2. Undefined symbols: 918 total, 110 genuinely missing on iOS (measured)

Method: `nm -u` on arm64 slice = **918** undef symbols; cross-checked every name against an
index built from all 612 `.tbd` files in the iOS SDK (symbols + objc-classes sections,
707,480 entries). **111** names absent; minus 1 `nm` artifact (`dyld_stub_binder`) =
**110 real missing**. Two weak imports (`_dispatch_once_f`, `_voucher_mach_msg_set`) resolve.

Missing by bound framework (measured):

- **CoreGraphics 25** — all desktop display/mouse APIs: `CGMainDisplayID`,
  `CGGetActiveDisplayList`, `CGDisplayBounds/CopyDisplayMode/CopyAllDisplayModes`,
  `CGDisplayModeGetWidth/Height/PixelWidth/PixelHeight/CopyPixelEncoding/Release`,
  `CGDisplayScreenSize/IsBuiltin/IOServicePort/IDToOpenGLDisplayMask`,
  `CGDisplayRegisterReconfigurationCallback`, `CGEventCreateMouseEvent`,
  `CGEventSourceKeyState/FlagsState/ButtonState`, `CGWarpMouseCursorPosition`,
  `CGGetLastMouseDelta`, `CGAssociateMouseAndMouseCursorPosition`,
  `CGDisplayHideCursor/ShowCursor`. None exist on iOS.
- **AppKit 25** — `_NSApp`, `_NSApplicationMain`, 4 notifications/globals
  (`…DidBecomeActive…`, `…DidChangeScreenParameters…`, `NSCalibratedRGBColorSpace`,
  `NSPasteboardTypeString`, `NSTextInput…DidChange…`), and ObjC classes
  `NSApplication NSWindow NSView NSViewController NSScreen NSEvent NSCursor
  NSPasteboard NSTrackingArea NSOpenGLContext NSBitmapImageRep NSImage NSWorkspace
  NSInputManager` + 4 metaclasses. (`NSColor` also binds AppKit but **is** present on
  iOS via UIKit — the only AppKit-linked symbol that resolves.)
- **OpenGL 15** — all `CGL*` (`ChoosePixelFormat CreateContext SetCurrentContext
  FlushDrawable …`). The 4 `glFenceSync/glClientWaitSync/glDeleteSync/glFlush` resolve
  (OpenGLES on iOS). No `NSOpenGL*` equivalent on iOS.
- **CoreVideo 15** — all display-link/GL-texture APIs (`CVDisplayLink*` ×9,
  `CVOpenGLTexture*` ×6). iOS CoreVideo has neither.
- **Carbon 11** — all TIS/keyboard-layout (`TISCopyCurrentKeyboardInputSource…`,
  `TISGetInputSourceProperty`, `kTIS*`) + `GetCurrentEventTime`, `LMGetKbdType`. No
  Carbon/TIS on iOS.
- **Security 11** — all legacy Keychain/TrustSettings (`SecKeychain*`,
  `SecTrustSettings*`, `kSecOIDX509V1*`). iOS uses SecItem; different API.
- **CoreServices 3** — `Gestalt`, `UCKeyTranslate`, `UpdateSystemActivity`.
- **AVFoundation 2** — `AVCaptureSessionPreset320x240`, `…960x540` (other presets exist).
- **IOKit 1** — `IODisplayCreateInfoDictionary` (other 49 resolve; iOS IOKit is a
  restricted subset — restricted-scope note inferred).
- **Foundation 1** — `OBJC_CLASS NSAppleEventManager`. **CoreFoundation 1** —
  `OBJC_EHTYPE NSException` (compiler-generated; the `NSException` class itself exists).

ObjC classes referenced (measured): 97 unique `OBJC_CLASS_$_` names, of which 72 are
undefined/externally-bound: 21 `MTL*` descriptors (all on iOS), `CAMetalLayer` (on iOS),
7 AV capture/reader classes (on iOS), `GCController` (on iOS), 41 `NS*` (Foundation
subset on iOS; **14 AppKit-only**: listed above). `MTKView`: **zero** references.
`NSOpenGLContext`: referenced as class + `@"NSOpenGLContext"` string.

Defined-in-binary ObjC classes (measured, `dyld_info -objc`): `PlayerApplication :
NSApplication`, `PlayerWindow : NSWindow`, `PlayerAppDelegate`, `BatchModePlayerApplication`
— i.e. the player **subclasses AppKit classes at load time**. With no `NSApplication` /
`NSWindow` on iOS, class realization fails at launch regardless of symbol shims.

Metal view/layer integration (measured): renderer drives `CAMetalLayer` on an `NSView`
(`makeBackingLayer`, `setWantsLayer:`, `setWantsBestResolutionOpenGLSurface:`,
`newTextureViewWithPixelFormat:` selectors; no MTKView). So the Metal *device* path is
portable but the *view/window scaffolding* is AppKit.

Selectors (measured): `__objc_selrefs` = 0x1fc8 bytes = **1017 entries**; ~100 are
desktop-windowing/input selectors with no UIKit equivalent (`windowWillResize:toSize:`,
`toggleFullScreen:`, `setActivationPolicy:`, `cursorUpdate:`, `handleDockParameterChange:`,
`mouseDown:/Moved:/Dragged:`, `convertRectToBacking:`, `backingScaleFactor`,
`setMarkedText:…`, `validAttributesForMarkedText`, `handleScreenResolutionChange:`, …).

## 3. Mono libmonobdwgc-2.0.dylib (measured on arm64 slice)

- 1975 exported `T` symbols; **75 `mono_unity_*`** (Unity fork API — measured).
- **Interpreter present**: `_mono_ee_interp_init` + `_mono_use_interpreter` exported,
  `--interpreter` / `mono_use_interpreter` / `interp/interp.c` strings present. But **zero**
  exported `mono_interp_*` API symbols — interpreter exists as an engine, not as a
  callable embedding API in this build (measured).
- JIT/AOT: `mono_jit_init/exec/cleanup`, **`mono_jit_set_aot_mode` + `mono_jit_set_aot_only`**
  exported (measured); `mono_arch_*` / `method-to-ir.c` / `mini.c` strings present, but
  **zero** `aarch64`/`arm64`-named symbols anywhere in the binary (measured) — an ARM64
  codegen backend cannot be confirmed from symbols (stripped or absent; inconclusive).
- Version string **`6.13.0`** in binary; Unity fork markers `Mono.Unity.UnityTls`,
  `GetUnityTlsInterface` (measured). `LC_BUILD_VERSION` platform 1, minos 11.0.
- Undefined imports include **`_mmap`, `_mprotect`, `_pthread_jit_write_protect_np`**
  (measured) — the runtime does the MAP_JIT write-protect dance, i.e. it needs a
  writable-executable JIT region: requires `dynamic-codesigning` entitlement / MAP_JIT,
  unavailable to normal iOS apps (inferred from Apple platform policy).
- **UnityPlayer does NOT link the Mono dylib** (measured — no mono LC entry). It locates
  it at runtime via embedded strings `Contents/Frameworks/MonoEmbedRuntime/osx` +
  `libmonobdwgc-2.0.dylib` (measured; note the actual bundle keeps the lib directly in
  `Contents/Frameworks/`).

## 4. Loadability in an iOS app (measured facts; conclusion inferred)

- **Platform gate**: UnityPlayer.dylib, libmonobdwgc, main exe, burst bundle,
  steam_api lib are ALL `LC_BUILD_VERSION` **platform 1 (macOS)**. The main exe is
  `MH_EXECUTE` linking only UnityPlayer + libc++ + libSystem; UnityPlayer's install name
  is `@executable_path/../Frameworks/UnityPlayer.dylib` (macOS layout). dyld on iOS
  rejects platform-1 images in an iOS process (inferred — documented dyld behavior).
- **No W^X violation on disk**: `__TEXT` is `r.x`, no `__thread_starts`/unsigned JIT
  segments; ad-hoc signed (`flags=0x2(adhoc)`); no entitlements on the dylib (measured).
  The JIT problem is *runtime* `mmap`/protect calls (see §3), not load commands.
- **Bundles**: `lib_burst_generated.bundle` is MH_**DYLIB** despite the extension (measured;
  self-linked, Windows-path install name, platform 1). `steam_api.bundle` is a directory
  containing `libsteam_api.dylib`, also MH_DYLIB platform 1 (measured; its minos stamps
  27.0, likely a build-stamp artifact). iOS *can* dlopen in-bundle dylibs/MH_BUNDLEs if
  properly signed (inferred), but platform-1 images still fail the platform check, and
  the Steam API has no iOS backend anyway.
- Net: even with all files copied and re-signed, dyld refuses at the first missing
  framework path / platform mismatch — before any game code runs (inferred).

## 5. Verdict: KILL (Track A)

Decisive reason (measured): the binary hard-requires the macOS AppKit/Carbon/OpenGL
stack at the dyld + ObjC-runtime level — **110 missing symbols across 12 frameworks,
14 missing AppKit classes, and compiled-in `PlayerApplication : NSApplication` /
`PlayerWindow : NSWindow` subclasses** — so it cannot link, realize classes, or create
a window on iOS. This fails before the Mono/JIT question is even reached.

Shim-surface size (measured counts): ~110 missing link symbols + ~100
desktop-only selectors + 14 missing ObjC classes (+5 metaclass/EHTYPE) + behavioral
gaps (NSApplication event loop, TIS keyboard layout, CG display/mouse, CVDisplayLink,
CGL contexts, Keychain) ≈ **250+ API points, several requiring full subsystem
reimplementation** (an AppKit event-loop/windowing layer, an OpenGL/CGL layer, a
keyboard-layout layer). That is a port of a platform, not a shim — out of scope for a
kill-test and dominated by Track B.

Smallest next experiment if any: none recommended. If a 30-minute confirmation is
wanted: dev-sign a stub iOS app embedding the thinned arm64 `UnityPlayer.dylib`,
`dlopen` it, record the first dyld error (expected: platform/framework load failure).
Not tested here — no device claims made. No further Track A work is justified.
