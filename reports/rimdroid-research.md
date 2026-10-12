# RimDroid research — transferable lessons for an iOS port

Source: https://github.com/udarmolota/RimDroid, cloned shallow 2026-10-07,
HEAD `59909f5` (2026-10-04, "Bring the README up to date with 0.2.8"), tags up to 0.2.8.
Releases/issues text fetched via GitHub API. No game binaries downloaded; source/docs only.
Everything below is labeled **measured** (I read the file), **reported by project**
(README/release notes/comments, unverified by me), or **inferred**.

## 0. What RimDroid is (reported by project)

"Unofficial, community-developed compatibility launcher that runs the native Linux
x86_64 build of RimWorld on ARM64 Android devices" (README.md). Solo dev, started May 2026,
beta, ~90 stars / 11 forks. Supports RimWorld 1.5 and 1.6 (native Linux x86_64 build),
Core + DLC, Workshop mods via in-app Steam/GOG download (user's own credentials) or ZIP import.
Requires the user to supply the game; "RimDroid never ships game files" (0.1.2 notes).

## 1. Architecture (measured unless noted)

- **Engine under emulation, managed code native (1.6 default).** box64 emulates the
  x86_64 Linux Unity engine in-process; on RimWorld 1.6 the game's own managed code runs
  on a **native ARM64 build of Unity's Mono fork** (commit c11bc9adba, shipped as
  `libmonobdwgc-2.0.so` + `libmono-native.so` in `app/src/main/jniLibs/arm64-v8a/`, ~4.8 MB
  total): "the x86_64 UnityPlayer keeps running under box64, but RimWorld's managed code
  runs on a native ARM64 build of Unity's Mono. box64 routes the game's
  libmonobdwgc-2.0.so to its wrapper when RIMDROID_NATIVE_MONO_PATH is set"
  (`game/NativeMono.java:13-16`). 1.5 (Unity 2019 Mono) and 1.6-with-switch-off emulate Mono too.
- **box64 is a fork, built into the app.** `box64/` + `app/src/main/cpp/box64` submodules
  → `udarmolota/rimdroid-box64`; `emulation.c:rimdroid_run_elf()` calls box64's
  `initialize()` + `emulate()` in-process (with a contiguous-argv workaround for box64's
  argv-compaction assumption). RimDroid-specific hooks live behind weak externs
  (`rimdroid_get_native_window`, `rimdroid_frame_tick`, `rd_input_*`, `rimdroid_eglt_*`).
- **Launch sequence (measured, `GameLauncher.java` + `GameInstance.java` + `rimdroid.c`):**
  1. Java sets env (`BOX64_LD_LIBRARY_PATH` = game dir + `MonoBleedingEdge/x86_64` +
     `Plugins[/x86_64]` + bundled x86_64 syslibs; renderer/box64 tunables; `DISPLAY=:0`).
  2. For 1.6: starts an **in-process X11 server** (ported from Winlator, LGPL-2.1,
     `xserver/` + `xconnector/` + `sysvshm/` Java and `cpp/xserver/`), sets
     `SDL_VIDEODRIVER=x11` + `SDL_VIDEO_X11_VISUALID` to the server's root visual.
  3. `initRimDroidWindow()` binds the ANativeWindow; renderer init (ZFA/Zink context in
     parent pre-fork, or EGL for translator path); waits for stable surface size.
  4. box64 `initialize()` on the game ELF (or the PIE `rd_unity_shim`, see below) with
     Unity args from `GameInstance.getArgs()` (`-force-gfx-direct` for 1.5/translator;
     threaded rendering default for 1.6/X11; `--burst-disable-compilation` whenever
     native Mono or `RIMDROID_NO_BURST=1`, because "Burst direct calls hand managed code
     raw pointers into the x86_64 lib_burst_generated.so, which ARM64 JIT code cannot
     execute").
  5. SDL/GLX/Vulkan calls from the guest are intercepted by box64 wrappers
     (`wrappedsdl2.c`, `wrappedlibgl.c`, `wrappedvulkan`) and routed to the real
     Android surface / Zink-over-Turnip / MobileGlues contexts.
- **Two renderers, per-instance:** **Zink** (Mesa Zink GL→Vulkan over Turnip/Freedreno,
  default) and **MobileGlues** (GL→GLES, no Vulkan needed). Both are Android/Linux-only
  plumbing (see §5).
- **PIE shim for non-PIE launcher (measured, `shim/rd_unity_shim.c`):** RimWorld 1.6's
  `RimWorldLinux` launcher is a 14 KB non-PIE ET_EXEC ("only meaningful contents are the
  strings `UnityPlayer.so` and `_Z10PlayerMainiPPc`"); on some phones (reported: Huawei
  Kirin 8000, ART heap covering low addresses) box64 can't place it. Shim = PIE
  reimplementation of `dlopen("UnityPlayer.so"); PlayerMain(argc,argv)`, deployed AS
  `RimWorldLinux` (original kept as `.rdorig`) so argv[0]/`/proc/self/exe` → `..._Data`
  derivation is unchanged. 1.5 deliberately NOT covered (2 MB launcher with SDL2
  statically linked; UnityPlayer.so resolves SDL symbols from it).

## 2. Source availability + license (measured)

- **Real source published at pinned revisions:** yes — full app source (Java + C++ +
  X-server port + shim + controller mod source) at every tagged release (tags 0.2.6–0.2.8
  present; 206 commits on master). `box64/` submodule pins fork commits
  (e.g. `e9eaa07`). The bundled `libzfa.so` (Mesa+Zink) is built via GitHub Actions
  (reported by project, workflow not inspected).
- **License:** app is **GPL-3.0** (`LICENSE`, `NOTICE`). Per-file MIT exceptions
  (original work): `SteamAnonModDownloader.java`, `SteamAnonModSpike.java`,
  `pulse_simple_shim.c`. Ports stay under their licenses: Winlator X-server LGPL-2.1,
  MobileGlues LGPL-2.1, Zomdroid-derived input/gamepad code MIT, box64/Mesa/Mono MIT,
  liblinkernsbypass BSD-2. FMOD runtimes proprietary (bundled for on-device decode);
  `libsteam_api.so` ARM64 stub is RimDroid-original GPL-3.0 ("only exports the Steamworks
  function names and returns 0; contains no Valve code"). Trademark notice: game required,
  Ludeon marks acknowledged, unofficial.
- **Implication for us:** GPL-3.0 means we can read/learn but cannot copy code into a
  differently-licensed codebase; the MIT-licensed shim/adapter files are reusable with
  attribution. None of the GPL code transfers to iOS anyway (§5).

## 3. Handling of the hard problems (measured; paths given)

- **Content discovery:** user-supplied Linux build (Steam/GOG in-app download with user's
  own account, or ZIP import). Installs are per-instance cards with own settings.
  Version detection: 1.6 = `rd_x11` marker created at install by
  `RimWorldInstanceSetup.configure()`; native-Mono support additionally gated on it
  (`NativeMono.isSupported`). **Transfers:** instance-per-config + version-marker idea.
- **Init-order fixes (binary patches at install, all idempotent + version-guarded):**
  - 6-byte `UnityPlayer.so` display-count patch (offset 0xE65720,
    `mov eax,[rip+...]` → `mov eax,1; nop`): Unity 2022 queries display count before the
    X server enumerates one, caches 0, renders black. Skips unless exact original bytes
    match ("never corrupt an unknown binary"). Reported identical player (md5 `45408fc1…`)
    in 1.6.4518 and 1.6.4871/Odyssey.
  - `libmono.so → libmonobdwgc-2.0.so` symlink (Unity dlopens `libmono.so`).
  - `libsteam_api.so` swap: some repacked 1.6 tarballs ship a lib whose `SteamAPI_Init`
    HANGS under box64; replaced with known-good Steam-origin lib (md5 `ccdf20f0…`),
    original kept as `.rdorig`.
  - `m_PreloadAudioData=true` flipped on ~2400 AudioClips so Unity decodes lazily
    (startup hang/OOM fix; "one byte per clip, no file rewrite").
  - Obsolete game patches (Prefs.xml seeding, `m_MTRendering=0`, `boot.config` gfx-jobs)
    were tried, root-caused (box64 SDL dynapi off-by-one), and REVERTED — current state:
    "pristine, completely unpatched RimWorld instance boots and is playable"
    (`GAME_PATCHES.md`, 2026-06-01). **Transfers:** version-guarded install-time
    fixups with byte-exact checks; keep a `GAME_PATCHES.md`-style log; prefer
    launcher-side fixes over game-file edits.
- **Input mapping:** generic JNI surface — `nativeTouch(down/move/up)` → SDL left-button,
  `nativeButton`, `nativeScroll` (zoom at cursor), `nativeKey(scancode,keycode,down)`,
  `nativeText(utf8)` (`rimdroid_jni.c:139-199`); guest side drained via `rd_input_poll`
  in box64's SDL wrapper. Front ends: editable on-screen controls (ported layout model
  from Zomdroid/MIT), gamepad handler + remapping wizard, physical kb/mouse
  (`MouseKeyboardHandler`), Android IME → `SDL_TEXTINPUT` (Latin only on 1.6; word-composing
  keyboards needed explicit handling, 0.2.8). Built-in Harmony-free mod
  (`tools/controller-ui-mod/`, `RimDroidControllerUI`) sets
  `DebugSettings.simulateUsingSteamDeck=true` when a gamepad was present at launch,
  enabling RimWorld's own controller UI. **Transfers:** touch→mouse SDL injection model,
  editable control layouts, Steam-Deck-flag trick for gamepad UI.
- **Save paths:** saves live in the instance's `unity3d/Ludeon Studios/RimWorld by Ludeon
  Studios/` (`Saves/`, `Config/`); import/export + Steam Cloud sync with per-instance
  SHA-1 sync state (`CloudSyncState`, additive-only on ambiguity). **Transfers:** keep
  saves in app sandbox, export/import + cloud as features.
- **Steam absence:** ARM64 `libsteam_api.so` stub (returns 0) + known-good x86_64 lib swap;
  RimWorld then takes its clean no-Steam path. **Transfers directly:** stubbing
  Steamworks is legitimate and sufficient.
- **Shader/graphics path:** Unity Linux player requires desktop GL core profile →
  Zink-over-Vulkan supplies it; MobileGlues translates to GLES. RimWorld-specific
  workarounds: `CompressBC` shader (`Hidden/CompressBC`) hangs Turnip/A830 → box64 shim
  forces `_Quality` to a compile-time constant + loop-cap (`docs/CompressBC_shader.glsl`,
  `GameLauncher.java:689`); DXT→ETC2 transcode ON by default on MobileGlues ("+50% on the
  S25 same-save test"); texture-compression Prefs option to fit DLC in 8 GB RAM;
  single- vs multi-context EGL tracking for threaded rendering ("red patches" bug).
  **Mostly non-transferable** (Mesa/Turnip stack), but the *pattern* — per-GPU-driver
  policy table (`VulkanDriverPolicy`, `GpuDriverAdvisor`), render-scale slider, present
  pacing — is worth copying.
- **Init-order/render flags:** `-force-gfx-direct` (single-threaded) for 1.5/translator;
  threaded default for 1.6/X11+Vulkan (required: gfx thread presents during blocking
  `LongEventHandler` loads, else "Vulkan - Out of memory" at ~3GB);
  `--burst-disable-compilation` with native Mono. box64 dynarec defaults
  (`STRONGMEM=4`, `WEAKBARRIER=1`) tuned against Mono-GC fault storms; "Compatibility
  mode" (`WEAKBARRIER=2 X87DOUBLE=1 MAXCPU=1`) for stubborn devices.
- **Diagnostics/logging:** launch-config header (device, SoC, renderer, driver policy,
  env, active mod list parsed from `ModsConfig.xml`), in-game FPS/Full-info bar
  (`PerfOverlayView` + `PerfSampler`: FPS/CPU/GPU/RAM/watts/temp, sysfs best-effort),
  per-frame present counting + FPS cap in `rimdroid_frame_tick()` ("frees CPU for the
  tick loop → steadier TPS"), one-tap bug-report zip (`LogExporter`: Player.log +
  Player-prev.log + box64/rimdroid logs + Prefs.xml + exit-info), native-Mono
  auto-fallback after 2 early crashes (`NativeMono.settlePreviousLaunch` via
  `ApplicationExitInfo`). **Transfers wholesale:** this diagnostics discipline is the
  single most copyable thing.

## 4. Reported performance (Android only — NOT iOS predictions)

- 0.2.8 (2026-10-01): native Mono on Galaxy S25, same save — "game speed 3 went from
  57 to about 130 FPS" (new colony); "in a big late-game colony… the boost goes into
  game speed instead: higher TPS, so speed 2 and 3 keep up better". (Reported by project.)
- README guidance: mid-range phones get "single-digit to low-teens FPS on large, mature
  saves — one real report saw a ~300-day colony run around 8–11 FPS"; CPU-bound so "the
  in-game speed setting may not change your FPS". Recommended: 8 GB+ RAM, recent
  flagship SoC; Adreno has the most mature driver path; RocketMan-style perf mods help
  most. Not tested beyond ~50 mods. (All reported by project.)
- Issue #23 (perf vs GameHub/GameNative on S24/SD8G3): maintainer answered "I don't
  have performance compared stats" (2026-09-10). No comparative benchmarks exist.

## 5. Transferable vs Android/Linux-specific

**Transfers to iOS planning:**
Boolits (design patterns, not code): per-instance configs; version-gated install fixups
with byte-exact guards; Steamworks stubbing; touch→SDL-mouse injection + editable
layouts; Steam-Deck-env-flag for controller UI; lazy-audio-decode idea; Prefs.xml
resolution pinning on every launch (game rewrites it on exit); render-scale + FPS cap
to feed a CPU-bound sim; launch-config log header + one-tap log zip + auto-fallback
after N early crashes; per-GPU-driver policy table.

**Does NOT transfer (Android/Linux-only):** box64 + wrapped ELF loading + dynarec
tuning; in-process Winlator X11 server (iOS Unity player is a UIKit/Metal app, no X);
Zink/Mesa/Turnip/MobileGlues GL stack (iOS = Metal); JNI/ANativeWindow/EGL surface
rebinding; `liblinkernsbypass`; PulseAudio→AAudio shim (iOS audio = FMOD→CoreAudio in
the real player); non-PIE launcher shim (Mach-O concern is different); Steam/GOG
in-app depot downloaders.

**Strategic note (inferred):** RimDroid's biggest win — native ARM64 Mono under an
emulated engine — has no iOS analogue via that route (no user ELF loading / MAP_FIXED
games on iOS). The iOS equivalent is Track B proper: a real iOS Unity player (IL2CPP)
around the owned assemblies, where "managed code runs natively, engine is native" is
the default, not an achievement. RimDroid's value to us is the *game-side* knowledge:
Steam stub sufficiency, Prefs.xml behavior, audio-preload cost, Burst-pointer issue
with native-vs-emulated code (relevant if any x86 assumptions linger), controller-UI
flag, and the diagnostics patterns.

## 6. Known issues / limitations (measured)

- Open issues: **zero** (API: 0 open; 6–7 total, all closed). Closed highlights: #17
  crash-on-startup (20 comments), #15 blackscreen-then-crash, #12 pre-menu crash, #21
  mirror-mode rotation, #18 `.sh` installer support request, #16 GOG extractor bugs.
- Roadmap (reported): in-game audio still missing on some path ("In-game audio" listed
  alongside shipped sound fixes — page unclear whether fully done; treat as partial),
  "colonists missing after load" bug fixed "at its root (in box64)", CJK needs an
  external font mod, typing Latin-only, per-device (not per-GPU) compatibility,
  Compatibility mode as catch-all.
- Save-corruption history (measured in code comments): Mono-GC vs box64 memory-model
  fault storms; mitigated via STRONGMEM=4; "WEAKBARRIER=0 did NOT fix"; third-party env
  vars blamed for some reports; save-fix scanner now OFF for every launch (was crashing
  1.6 saves). Relevant as a caution: GC/emulation memory-model interaction is where
  their worst data-loss-class bug lived.

## 7. Other public attempts — RimWorld / Unity-Mono games on iOS (web, 2026-10-07)

No public project runs RimWorld on iOS — searched, found nothing (not even attempts).
Adjacent infrastructure, all generic (none demonstrates a Unity-Mono game on iOS):

- **StikDebug (ex StikJIT)** — the current JIT enabler (SideStore docs
  `docs.sidestore.io/docs/advanced/jit`; guides for iOS 26/26.4). Enables JIT for
  sideloaded emulators (Dolphin, UTM, Play!). Requirements per our notes
  (dev-signed app, Developer Mode, pairing, LocalDevVPN, DDI, re-enable each launch).
  Demonstrates: JIT *allocation* on iOS, not Unity/Mono hosting.
- **UTM** (`getutm.app`, `github.com/utmapp/UTM`) — full VMs on iOS 14+, needs separate
  JIT enabler for performance. Demonstrates: guest-OS virtualization; running a Linux
  VM + box86/box64 + RimWorld inside UTM-on-iOS is theoretically conceivable but
  hopeless performance-wise (nested emulation) — nobody reports doing it.
- **LiveContainer** (`github.com/LiveContainer/LiveContainer`) — runs *iOS apps* inside
  a container (sideloading-limit bypass), explicitly "not emulator or hypervisor".
  Demonstrates: nothing for desktop games; only relevant as a sideloading vehicle.
- **GameHub / GameNative / Winlator** — Android-only (Wine + Box86/Box64 + Turnip);
  no iOS versions (iOS forbids the dynamic code generation and low-level loader tricks
  they depend on). Issue #23 confirms even the RimDroid author has no comparison data.
- Bottom line: the "emulate the Linux build" approach that works on Android has no
  demonstrated iOS counterpart; every iOS path goes through either a real iOS-native
  engine build (Track B) or JIT-enabled Mono (Track A + StikDebug), both of which are
  unproven for this game.
