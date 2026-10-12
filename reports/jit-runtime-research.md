# JIT runtime research: Unity Mono + StikDebug/StikJIT on iPhone (TXM/SPTM era)

Date: 2026-10-07. Scope: read-only web + shallow git clones under
`$RW_WORK/rw-jit/`.
Labels: **measured** (fetched source/quotes below), **reported** (vendor/community statements),
**inferred** (reasoning from evidence), **not tested** (no device run was done).

Relevant repo context: RimWorld 1.6.4871 / Unity 2022.3.35f1, Mono backend
(MonoBleedingEdge, libmonobdwgc). Track B (IL2CPP rehost) is primary;
JIT via StikDebug is permitted only as a launch method / diagnostic aid, not a Track B dependency.

---

## 1. StikJIT integration protocol (TXM/SPTM) and real implementations

### 1.1 The protocol (measured — INTEGRATION.md + universal.js source)

Source: `https://github.com/StikDebug/StikJIT/blob/main/INTEGRATION.md`
(fetched 2026-10-07; identical text at
`https://raw.githubusercontent.com/StikDebug/StikJIT/main/INTEGRATION.md`):

> "On a device where TXM/SPTM is not present, attaching and detaching the
> debugger is enough to enable JIT. Where TXM/SPTM is present, the debugger
> flag alone is not enough: each executable memory region must be prepared
> through the debug connection before the app executes code from it."
>
> "StikJIT and StikDebug handle the debugger side of this process. **The host
> app's JIT memory allocator must implement the matching breakpoint
> protocol.** Selecting `universal.js` does not retrofit that protocol into
> an arbitrary JIT engine."

App-side stubs (measured, INTEGRATION.md):

```c
__attribute__((noinline, optnone, naked))
void JIT26Detach(void) {
    __asm__("mov x16, #0\n" "brk #0xf00d\n" "ret\n");
}
__attribute__((noinline, optnone, naked))
void* JIT26PrepareRegion(void* address, size_t length) {
    __asm__("mov x16, #1\n" "brk #0xf00d\n" "ret\n");
}
```

Rules (measured, INTEGRATION.md):
1. Wait until `CS_DEBUGGED` appears in the host before executing any breakpoint
   call ("A `brk` without the script attached will crash the process").
2. Allocate/request every initial RX region and call `JIT26PrepareRegion` per region.
3. `JIT26PrepareRegion` with null address asks the debug server to allocate the RX
   mapping (`_M<size>,rx` in the script); otherwise pass the app-created mapping.
4. "Preallocate executable regions before detaching. A region introduced later
   cannot be prepared by a script that has already detached; reconnect and repeat
   the protocol if the engine must add one."
5. Call `JIT26Detach` (x16=0), then mark JIT ready only after prepare + detach return.

Script side (measured — fetched full `universal.js` from
`StikDebug/StikDebug` repo, `StikDebug/Scripts/universal.js`, header
"Universal JIT Script, last updated 2026-29-03"):
- Dispatches on `brk` immediate: `0xf00d` + `x16` command id (0=detach, 1=prepare,
  2=new-breakpoints), plus legacy `brk 0x68/0x69` handlers.
- `JIT26PrepareRegion` handler: reads x0/x1; if x0==0 allocates via `_M<size>,rx`;
  calls `prepare_memory_region(addr, len)`; writes result back to x0 (`P0=...`);
  advances pc past the `brk`. If x0==0 AND x1==0 it returns without doing anything.
- Legacy path (`brk #0x69`, legacy.js): the app passes addr+size the same way but the
  script expects an explicit breakpoint count first (`attach(breakpointcount)`).

Also required around the protocol (measured, INTEGRATION.md Part 2): host process must
have `get-task-allow`, Developer Mode on, pairing file imported, LocalDevVPN connected,
mounted DDI (persists to reboot on iOS 26.4+ cryptex DDI), and JIT re-enabled each
launch (lost on force-close). Entry requirements checked in code:
`StikDebug/StikDebug` `Sources` in `StikJIT` repo (`StikJIT.swift`:
`.universal`/`.legacy`/`.custom` script selection, `isTXMPresent` gating).

### 1.2 DolphiniOS — canonical arena-preallocation example (measured source)

Clone (shallow): `rw-jit/dolphin-ios`, HEAD `7cac5416` (2026-06-19; **note**: v5.0.0b6
release commit of 2026-06-20 exists upstream but shallow clone stopped at the merge
commit — file contents below are from this checkout).

- `Source/Core/Common/MemoryUtil_iOS_LuckTXM.cpp` — the TXM path. Pattern:
  - `mmap` one **512 MiB** RX arena up front (`EXECUTABLE_REGION_SIZE = 536870912`,
    comment: "hopefully this is enough, because we can't allocate more if we need it").
  - Pass it to the script with the **legacy** breakpoint in this checkout:
    `asm ("mov x0, %0\n" "mov x1, %1\n" "brk #0x69" ...)` (x0=addr, x1=size).
  - `vm_remap` a RW alias, `mprotect` it RW, sub-allocate executable blocks from the
    arena with `lwmem` (`AllocateExecutableMemory_LuckTXM` returns RX address =
    RW allocation minus `g_rw_region_diff`; W^X preserved by writing via RW alias).
  - Never mmaps new RX after init — frees only return blocks to the arena (`lwmem_free`).
- `Source/Core/Common/MemoryUtil_iOS_LuckNoTXM.cpp` — non-TXM path: plain per-block
  `mmap(PROT_READ|PROT_EXEC)` + `vm_remap` RW alias, no breakpoints needed.
- `Source/iOS/App/Common/Jit/JitManager+Debugger.m` — host side: `csops(CS_OPS_STATUS)`
  check for `CS_DEBUGGED` (`checkIfProcessIsDebugged`), and TXM detection "adapted
  from StikDebug" (`checkIfDeviceUsesTXM`).
- `Source/iOS/App/Common/Emulation/EmulationCoordinator.mm:114` — selects at
  emulation start on iOS 26+: `[JitManager shared].deviceHasTxm ? LuckTXM : LuckNoTXM`,
  then `AllocateExecutableMemoryRegion()` (arena + script handshake) before boot.
- Debug UI note (measured): `recheckIfJitIsAcquired` warns on TXM devices that
  "if the debugger is not StikDebug, DolphiniOS will crash when emulation starts"
  and refuses Xcode-attached JIT on iOS 26 TXM devices.

Caveat (measured): this checkout still uses `brk #0x69` (legacy script), not the
universal `brk #0xf00d` protocol — INTEGRATION.md keeps legacy only for backward
compat ("If you are adding JIT support to an app now, use the universal script").

### 1.3 MeloNX (.NET, Ryujinx-based) — second independent implementation (measured source)

Clone (shallow): `rw-jit/melonx` = `github.com/AzureDominus/melonx`, HEAD `55f84af1`
(2026-06-02). Relevant files:
- `src/Ryujinx.Memory/DualMappedJitAllocator.cs` — C# allocator: on `hasTXM`
  (env `HAS_TXM==1`) the RX mapping comes from native `BreakpointJIT.framework`
  (`BreakGetJITMapping` / `BreakMarkJITMapping` / `BreakJITDetach` via DllImport),
  else plain `mmap(PROT_READ|PROT_EXEC)`; then `vm_remap` RW alias + `vm_protect` RW.
- `BreakpointJIT.framework` (bundled binary, arm64, measured via `otool -tv`):
  - `BreakGetJITMapping`: `mov x16,#1; brk #0xf00d; ret` (= universal `JIT26PrepareRegion`,
    debug server allocates RX since input addr is null).
  - `BreakJITDetach`: `mov x16,#0; brk #0xf00d; ret` (= universal detach).
  - `BreakMarkJITMapping`: `brk #0x69; ret` (legacy prepare with pre-made mapping).
- `src/MeloNX/MeloNX/App/Core/JIT/BreakpointHandler.swift` — `SIGTRAP` handler that
  skips pc+4 and zeroes x0: "here to stop app from crashing when app launched without
  JIT attached on 26 TXM" (i.e. survives a `brk` fired with no script attached).
- `StikEnableJIT.swift` — ships its StikDebug script **base64-embedded** in the app
  (`script-data=` URL param, a copy of universal.js) and, on TXM devices, the enable
  URL is `stikjit://enable-jit?...&script-data=<base64>`; non-TXM omits script params.
  (Matches INTEGRATION.md's custom-script path.)
- `DualMappedNoWxCache.cs:14` — cache arena: `hasTXM ? 512 MiB : 1 GiB`.
- MeloNX 2.2 release notes (reported, `git.ryujinx.app/projects/MeloNX/releases/tag/2.2`):
  "Updated iOS 26 JIT to be faster and map on-launch" and "Fixed Games which launch
  others on 26+ TXM".
- `KavrixIDK/MeloNX-Progressive-Memory` fork (measured clone): experiments with
  progressive/on-demand reservation instead of one giant upfront mapping (diff vs
  upstream `DualMappedJitAllocator.cs` confirms: nullable mapping, `usingNewMapping`
  fallback flag). No outcome data found (reported: fork exists; results unknown).

### 1.4 What this establishes (inferred)

The TXM adaptation is a **fixed, small pattern** demonstrated twice independently:
preallocate RX arena(s) at startup → handshake each region through the script's
`brk` protocol while attached (gate on `CS_DEBUGGED`) → create RW alias via
`vm_remap` → detach → sub-allocate forever from the arena. Any JIT engine whose
allocator can be funnelled through one up-front arena (Dolphin's `lwmem` pool,
.NET's dual-mapped allocator) fits; an allocator that `mmap`s new RX pages lazily
forever does not — and that is exactly Mono's code manager (see §3).

### 1.5 Java/Minecraft launchers (JESSI, PojavLauncher) — checked, no allocator found

- JESSI (`jessimc.dev`, reported): "requires JIT to be enabled in order to actually
  function" on jailed devices. No public iOS-26 `brk`-protocol allocator source found.
- PojavLauncher_iOS README (measured): "iOS 17.x and iOS 18.x is supported",
  JIT via TrollStore/dev-cert `get-task-allow`; **no iOS 26 TXM support statement
  found** in the fetched README (not tested on 26/27; treat as unknown, likely
  unsupported until updated).
- No Mono/.NET/CoreCLR-on-iOS-with-StikJIT public project found besides MeloNX
  (which is .NET but runs its *own* recompiler through the dual-mapped allocator,
  not the CLR JIT — see §4).

---

## 2. Current state on iOS 26.x / 27.x (as of Oct 2026)

### 2.1 Which devices have TXM (measured — Apple Platform Security)

`https://support.apple.com/guide/security/operating-system-integrity-sec8b776536b/web`
(measured fetch):

> "Note 1: Secure Page Table Monitor (SPTM) is supported in the **A15 or later
> and M2 or later** SOCs and replaces Page Protection Layer on supported platforms."

So: TXM/SPTM path applies to **iPhone 13 and newer** (A15+), i.e. 13/14/15/16/17
families incl. iPhone Air/17 (A19/A19 Pro) and iPhone 16e (A18) — all current devices.
**Not** TXM: iPhone 11/12/SE2 (A13/A14), M1 iPads. StikDebug's own detector agrees and
adds an iOS-27 refinement (measured, `ProcessInfo+TXM.swift` in `rw-jit/stikdebug`):
on iOS 27 TXM is assumed present on **everything except `iPad8,11`/`iPad8,12`**;
on iOS 26 it uses model ≥ iPhone14,2 (A15) / iPad ≥ 14.5-class. Dolphin copied this
logic verbatim (`JitManager+Debugger.m:26-27`, measured).

Correction to's shorthand ("A15+? M-series? iPhone 17?"): per Apple it is
**A15+ and M2+** (M1 has PPL, not SPTM/TXM); iPhone 17/A19 is TXM.

### 2.2 Support statements (reported, quoted with dates)

1. SideStore docs, `https://docs.sidestore.io/docs/advanced/jit` (measured fetch 2026-10-07):
   > "note: iOS 26 has broken JIT once again, and **26.6 and 27 only work with a
   > few apps**. An update has been released to StikDebug with a fix, but support
   > is limited. **As of writing (June 17 2026)**, the only supported apps are:
   > UTM, Amethyst, MeloNX, maciOS, DolphiniOS (Works up to 26.6), Geode,
   > Manic EMU, Flycast (iOS 26 fork), MeloCafe, ARMSX2, **DukeX (Works up to 27
   > on A13/A14/M1 chip)**."
2. StikDebug README compatibility table (measured, repo HEAD `871f146`, 2026-10-04):
   `17.4–18.x Fully supported / Stable`; **`26.0+ Supported / Limited App
   Availability (Developers need to update their apps to work.)`**
3. Dolphin releases (measured): v5.0.0b5 notes — "Fixed TXM check for non-jailbroken
   devices running iOS 26.6 or newer… **iOS 27 is still broken and requires
   additional work**"; v5.0.0b6 (2026-06-20) — "Beta 6 adds support for JIT on
   non-jailbroken devices running **iOS 26.6 and iOS 27 beta**" + "Fixed JIT support
   on A13/A14/M1 devices running iOS 27 beta". Note b6's linked blog post 404s; the
   beta page confirms the changelog text.
4. StikDebug releases (measured, releases page): 3.1.11 (2026-09-23) "Transitions to
   mounting the DDI via cryptex, should fix issues with the iPhone 18 Pro series…
   adds official compatibility for a few apps"; 3.1.12 (2026-09-27) "fixes and
   improvements for TXM scripts"; 3.1.13 (2026-09-28, latest seen).
5. StikDebug 3.1.6-era note (reported, search snippet): "Fixes TXM checks for devices
   with A13/A14/M1 chips on iOS 27. **Apps you want to enable JIT for require their
   own patches to work on those versions as well.**"

### 2.3 Bottom line for our iOS 27.0 target (inferred from the above)

- JIT-via-StikDebug on iOS 27.0 is **per-app, not per-OS**: the mechanism works
  (StikDebug ≥3.1.x + cryptex DDI), but each app must implement the §1 protocol, and
  as of the freshest statements only ~10 named apps do. A new/untested app should be
  assumed **not working until proven on-device**.
- Non-TXM devices (A13/A14/M1 — plausibly the "<device>" iPhones if older) have the
  easier path (attach/detach only, no region protocol; Dolphin's `LuckNoTXM`), but
  even there iOS 27 needed app-side fixes (Dolphin b6). Any modern iPhone (A15+,
  incl. any iPhone 17 test device) takes the full TXM protocol path.
- **Not tested**: actual attach on our iOS 27.0 devices, exact <device> models/soCs,
  StikDebug version to pin, DDI mount behavior on 27.0 release (all statements above
  concern 26.x/27-beta; 27.0-release behavior is unverified).

---

## 3. Mono (Unity fork unity-2022.3-mbe): code allocation, W^X, interpreter

Clone (shallow): `rw-jit/unity-mono-2022.3`, branch `unity-2022.3-mbe`,
HEAD `b8eb56fa` (2026-06-06). All paths below are in that checkout.

### 3.1 How Mono's AArch64 JIT allocates code (measured)

- Entry: `mono/utils/mono-codeman.c`, `codechunk_valloc()`: every code chunk goes
  through `mono_valloc(preferred, size, MONO_PROT_RWX | ARCH_MAP_FLAGS, ...)` with a
  small per-size freelist (`VALLOC_FREELIST_SIZE = 16`, `codechunk_vfree`), i.e.
  **lazy, unbounded, per-chunk `mmap` over process lifetime** — the opposite of the
  preallocated-arena shape §1 requires.
- `MONO_MMAP_JIT → MAP_JIT` lives in `mono/utils/mono-mmap.c:292-317`, but it is
  gated `#if defined(__APPLE__) && defined(MAP_JIT) && defined(TARGET_OSX)` —
  **`TARGET_OSX` (macOS) only, not `TARGET_IOS`**. The surrounding code probes for
  hardened-runtime and Apple-Silicon (`__builtin_available(macOS 11, *)`) behavior.
  There is **no iOS/TXM branch** anywhere in `mono-mmap.c` / `mono-codeman.c`.
- ARM64 W^X write path (measured, `mono-codeman.c:660-700`): `mono_codeman_enable_write`
  / `mono_codeman_disable_write` toggle `pthread_jit_write_protect_np(0/1)` with a
  per-thread nesting level — again `#if ... && defined(TARGET_OSX)` only. On iOS this
  compiles to a no-op, so Mono assumes legacy MAP_JIT semantics that iOS 26+/TXM no
  longer honors the way Mono expects.
- `mono/mini/mini-arm64.c` (measured): `TARGET_IOS` appears only for ABI/fast-TLS
  details (`ios_abi`, `mono_arch_have_fast_tls` FALSE on iOS/OSX); no JIT-mapping or
  TXM handling. No `brk`, `JIT26`, `f00d`, or `vm_remap` references anywhere in Mono.

### 3.2 Hooks an adaptation could use (measured) — and why it's still real work

- `mono/utils/mono-codeman.h:25-26`: `mono_code_manager_new()` /
  `mono_code_manager_new_dynamic()`. A TXM port would most plausibly:
  (a) preallocate one big RX arena at startup (e.g. reuse Dolphin's 512 MiB shape),
  handshake it via `JIT26PrepareRegion`+`JIT26Detach` before `mono_jit_init`, then
  route `codechunk_valloc`/`mono_valloc(MONO_MEM_ACCOUNT_CODE)` into a bump/pool
  sub-allocator inside the arena with the RW alias for writes; or
  (b) reconnect + re-run the protocol per new region (INTEGRATION.md allows it, but
  requires re-attach each time — invasive to the JIT's hot path).
- No existing hook does this: `mono_setmmapjit()` (`mono-mmap.h`) only toggles
  MAP_JIT usage; `ARCH_MAP_FLAGS` in codeman is `MONO_MMAP_32BIT`-or-0. There is no
  "arena provider" callback — `codechunk_valloc` would need a patch, plus the
  `pthread_jit_write_protect_np` blocks would need `TARGET_IOS` enabling (that API
  exists on iOS for MAP_JIT pages, but pages must first be TXM-prepared, which is the
  missing piece).

### 3.3 Interpreter / AOT modes in Unity's fork (measured)

- Present in source: `MONO_AOT_MODE_INTERP`, `INTERP_LLVMONLY`, `LLVMONLY_INTERP`,
  `INTERP_ONLY` in `mono/mini/jit.h:63-69`; `--interpreter`/`--full-aot` option
  parsing in `mono/mini/driver.c:2318-2326`; full interpreter implementation at
  `mono/mini/interp/interp.c` (7,569 lines), built via `mono/mini/Makefile.am.in:437`.
- **But** (inferred, needs Unity-editor-side confirmation): Unity's iOS player build
  uses full-AOT (`mono_aot_only`, cf. `mini-arm64.c:261 if (!mono_aot_only)`) and
  Unity documents iOS as AOT-only (2022.3 Scripting Restrictions page, measured
  fetch: "Some platforms don't allow runtime code generation… you must compile all
  the managed code ahead-of-time"). Unity's Mono-embedding docs for iOS offer no
  interpreter switch — the interpreter exists in the fork's codebase but Unity does
  not ship/support an iOS player configuration that uses it. So the interpreter is
  **not an available escape hatch for Track B or for running the Mac Mono on iOS**.
- `System.Reflection.Emit` on iOS: documented as unimplementable on AOT platforms
  (same page, measured). RimWorld's measured DynamicMethod/ILGenerator string counts
  still need analysis against what full-AOT/IL2CPP tolerates.

### 3.4 Any public project running Unity Mono on iOS with JIT? (not found)

Searched Dolphin/MeloNX/StikDebug ecosystems + Unity docs: **none found**. MeloNX is
.NET-on-iOS but (measured, §1.3) its JIT path serves Ryujinx's own ARM64 recompiler
through a hand-rolled dual mapping — the CLR itself runs AOT/interpreted as Apple
requires. No evidence Unity's Mono JIT has ever run on a physical iPhone (it can't
under App Store rules, and under sideload+debugger nobody has published the port).

---

## 4. .NET MAUI / Microsoft interpreter docs — what they establish (measured)

Sources (fetched 2026-10-07): `learn.microsoft.com/en-us/dotnet/maui/macios/interpreter`,
`.../deployment/runtimes-compilation`, `.../deployment/nativeaot`; repo
`dotnet/docs-maui` `interpreter.md`, `runtimes-compilation.md`.

What they establish:
- iOS/iPadOS disallows dynamic code generation on device; .NET MAUI iOS release builds
  use **Full AOT by default** (`<PublishAot>`/full-trim path; interpreter incompatible
  with NativeAOT: "`$(UseInterpreter)` and `$(MtouchInterpreter)` have no effect").
- The **Mono interpreter** (`<UseInterpreter>` / `$(MtouchInterpreter>` incl. `all`
  or per-assembly lists) lets shipped iOS apps **interpret IL at runtime without
  generating native code** — Apple-compliant because nothing is ever mapped RX.
  Used together with Mono AOT (AOT for most code, interpreter for the dynamic remainder:
  generics instantiations, limited reflection, `Reflection.Emit`, Hot Reload).
- This is the **existence proof that a Mono-heritage runtime covers dynamic .NET
  patterns on iOS with zero JIT** — directly relevant precedent for Track B's
  reflection/Emit risk: the MAUIanswers are hybrid AOT+interpret, not device JIT.

What they don't establish:
- Nothing about enabling the *actual JIT* (`pthread_jit_write_protect_np`/MAP_JIT under
  debugger, let alone the iOS 26 TXM `brk` protocol) — server/enterprise CLR JIT docs
  assume writable-executable pages the iOS sandbox forbids.
- No statement about Unity's fork (Unity iOS stays full-AOT; Unity offers no
  `UseInterpreter` equivalent — the MAUI knob does not transfer to Unity builds).
- No help for running the *Mac* Mono JIT on iOS (Track A): that needs the §3.2 port,
  independent of anything Microsoft documents.

---

## 5. Smallest experiment plan: "Unity Mono + JIT under StikDebug on the iPhone"

Prereqs (record per run): exact iPhone model + SoC + `utsname` string, exact iOS build
(27.0 xxxx), StikDebug version (≥3.1.11 recommended; latest seen 3.1.13/2026-09-28),
pairing-file date, DDI mount state, LocalDevVPN route, `get-task-allow` on the test app.

1. **Control: non-JIT allocator probe (no Mono).** Dev-signed arm64 test app with
   `get-task-allow`: `mmap` 16 MiB RX arena → `JIT26PrepareRegion`-equivalent
   `brk #0xf00d` (x16=1) stubs → `vm_remap` RW alias → `JIT26Detach` → write NOP/RET
   via RW, call via RX, return magic. Gate `brk`s on `csops(CS_OPS_STATUS)&CS_DEBUGGED`.
   Success = magic returned repeatedly after detach. (Replicates Dolphin §1.2 /
   MeloNX §1.3 on *our* device/OS; isolates StikDebug+DDI health from Mono complexity.)
2. **TXM detection check.** Log `ProcessInfo.hasTXM`-equivalent (StikDebug logic, §2.1)
   vs actual need for the prepare protocol on the <device>s; record which path each
   device takes.
3. **Stock Unity-Mono-JIT probe (expect failure; the point is the fault).** Minimal
   C/Xcode app embedding Unity's `libmonobdwgc` + Mono from 2022.3.35f1 (or a tiny
   `mono_jit_init` + compile-and-call test method), launched under StikDebug with
   `universal.js`. Expect: first JIT-compile `mmap` either fails or the emitted code
   faults (no TXM prepare). Capture the earliest fault (syscall return / EXC_BAD_ACCESS
   addr / signal) — this is the load-bearing datum for §3.2 scoping.
4. **Arena-preloaded Mono probe (the actual hypothesis test).** Patch *only*
   `codechunk_valloc` (and the `VALLOC_FREELIST`) to sub-allocate from a single
   pre-`JIT26PrepareRegion`'d RX arena + RW alias (Dolphin's 512 MiB shape is the
   starting size), enable the `TARGET_IOS` `pthread_jit_write_protect_np` toggles,
   run the step-3 test again. Success = JIT-compiled method returns correct values
   across many compilations with no post-detach `mmap(RX)`.
5. **Decision gate.** If 4 passes: Track A + JIT is *runtime-feasible* (platform gap
   in `UnityPlayer.dylib` remains — separate kill test); cost the production hardening
   (arena sizing/eviction — cf. MeloNX's progressive-memory fork — reconnect protocol,
   detach/reattach lifecycle). If 3 fails and 4 fails: Mono-on-iOS-JIT is blocked on
   runtime work disproportionate to a Track-A kill-test; keep JIT strictly as a
   diagnostic aid and proceed with Track B (IL2CPP), which needs no JIT.

### Does IL2CPP (Track B) benefit from JIT at all?

No — **IL2CPP has no JIT to enable** (measured, Unity 2022.3 Scripting Backends doc:
"IL2CPP uses ahead-of-time (AOT) compilation and compiles your entire application
before it is run"). StikDebug/JIT changes nothing about an IL2CPP build's codegen;
at most it could attach a debugger to an IL2CPP process, which buys no execution
capability. JIT work is relevant only to (a) the time-boxed Track A kill-test and
(b) general device bring-up diagnostics. The MAUI hybrid-AOT+interpreter precedent
(§4) is the correct analogy for Track B's dynamic-code risks — solved at build time,
not with device JIT.

---

## Appendix: artifact inventory (measured paths)

- `rw-jit/stikdebug` — StikDebug @ `871f146` (2026-10-04): `StikDebug/Scripts/universal.js`,
  `legacy.js`, `maciOS.js`, `Geode.js`; `StikDebug/Support/ProcessInfo+TXM.swift`.
- `rw-jit/stikjit` — StikJIT @ `3228726` (2026-09-27): `INTEGRATION.md`, `Sources/*.swift`,
  `Resources/universal.js|legacy.js`.
- `rw-jit/dolphin-ios` — dolphin-ios @ `7cac5416` (2026-06-19): TXM files §1.2,
  `JitManager+Debugger.m`, `EmulationCoordinator.mm:114`.
- `rw-jit/melonx` — AzureDominus/melonx @ `55f84af1` (2026-06-02):
  `src/Ryujinx.Memory/DualMappedJitAllocator.cs`, `BreakpointJIT.framework`
  (incl. `Headers/BreakJIT.h`), `StikEnableJIT.swift`, `BreakpointHandler.swift`.
- `rw-jit/melonx-prog` — KavrixIDK/MeloNX-Progressive-Memory @ `a70b001`
  (2026-08-12): progressive-reservation experiment (outcome unknown).
- `rw-jit/unity-mono-2022.3` — Unity-Technologies/mono @ `b8eb56fa`, branch
  `unity-2022.3-mbe`: `mono/utils/mono-codeman.c`, `mono/utils/mono-mmap.c`,
  `mono/mini/mini-arm64.c`, `mono/mini/jit.h`, `mono/mini/driver.c`,
  `mono/mini/interp/interp.c`.

## Key URLs

- INTEGRATION.md: `https://github.com/StikDebug/StikJIT/blob/main/INTEGRATION.md`
- universal.js: `https://raw.githubusercontent.com/StikDebug/StikDebug/main/StikDebug/Scripts/universal.js`
- SideStore JIT doc: `https://docs.sidestore.io/docs/advanced/jit`
- StikDebug releases: `https://github.com/StikDebug/StikDebug/releases`
- Dolphin beta page: `https://dolphinios.oatmealdome.me/beta`
- Apple SPTM/TXM support: `https://support.apple.com/guide/security/operating-system-integrity-sec8b776536b/web`
- MAUI interpreter: `https://learn.microsoft.com/en-us/dotnet/maui/macios/interpreter?view=net-maui-10.0`
- Unity 2022.3 scripting restrictions: `https://docs.unity3d.com/2022.3/Documentation/Manual/ScriptingRestrictions.html`
