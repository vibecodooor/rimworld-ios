# Unity toolchain research — 2022.3.35f1 + Xcode 27.1 + iOS 27.0

Date: 2026-10-07. Read-only research; nothing installed or downloaded.
Labels: **measured** (verified by local command or fetched page) /
**reported** (credible second-hand, not independently verified) /
**inferred** (reasoned, flag before acting) / **not tested** (open question).

## 0. Local ground truth (measured)

- macOS 27.0 (build 26A428) arm64; Xcode 27.1 (build 27A9269) — matches brief.
- `xcrun --sdk iphoneos --show-sdk-version` → `27.1`.
- `xcodebuild -showsdks`: iOS 27.1, Simulator iOS 27.1, macOS 27.0, tvOS 27.0,
  visionOS 27.0, watchOS 27.0, DriverKit 27.0. Command-line tools 27.0
  installed; `xcode-select -p` → `/Applications/Xcode.app/Contents/Developer`.
- Unity Hub present; only Editor installed is `6000.6.0f1`
  (`/Applications/Unity/Hub/Editor/`). **2022.3.35f1 is not installed.**

## 1. Unity 2022.3 support status and Xcode/iOS compatibility

- 2022.3 line isreceiving patches far longer than the nominal 2-year LTS:
  latest found is **2022.3.76f1, released May 6 2026, changeset d938583f0741**
  (measured via unityreleases.com; corroborated by Jamf patch feed listing
  "Unity 2022, 2022.3.76f1, May 06 2026"). Earlier: 2022.3.62f1 (May 7 2025),
  62f2/62f3 (Oct 2025). So 2022.3 downloads remain live on Unity's archive.
- Official line is still "LTS releases are supported for two years for Personal
  and Pro" (reported, docs.unity3d.com/2022.3). Forum chatter says 2022.3 is
  "out of support" / "Enterprise and Industry only" (reported, unconfirmed).
  Net: practically obtainable and patched into 2026, but nominal LTS window
  (from June 2023) has lapsed — expect security/extended patches only.
- **No official Unity statement on Xcode 26/27 or iOS 26/27 with 2022.3 found.**
  The 2022.3 docs defer entirely to Apple: "For development and debugging:
  refer to Apple documentation on XCode support. For App Store submission:
  refer to Apple's submission guidelines" (measured, system-requirements and
  ios-requirements pages). One report (June 2025) claimed 2022.3 officially
  supports only up to Xcode 15.4 (reported, weak source). Nothing found for
  Xcode 27 + 2022.3 specifically — **not tested**.
- Two version-sensitive findings inside the 2022.3 line itself:
  - From **2022.3.72f1** the minimum iOS target is raised 12→13 for UIScene
    lifecycle support; Unity posted "update your editor to receive UIScene
    lifecycle support" (measured via docs note; discussion page fetch failed).
    **2022.3.35f1 predates this.**
  - 2022.3.76f1 notes fix "iOS stripping issue on Xcode 26 when use
    incremental GC is disabled" (UUM-132447) (measured, unityreleases.com).
    This is direct evidence of Xcode-26-era build breakage fixed **only in
    later 2022.3 patches** — 2022.3.35f1 may hit it under Xcode 26/27.
- 6000.x requirements checked for comparison: Unity 6 docs point at the same
  Apple pages; App Store uploads currently require Xcode 26+/iOS 26 SDK
  (reported, Apple "Upcoming Requirements"). Irrelevant for sideloading, but
  shows Apple's floor is far above anything 2022.3.35f1 was validated against.
- **Implication:** exact-version fidelity (.35f1, matching RimWorld's build)
  vs toolchain compatibility (latest 2022.3, ≥.72f1 for UIScene, .76f1 for the
  Xcode 26 stripping fix) is the central tradeoff. Recommend: attempt .35f1
  first (game assemblies are version-agnostic .NET DLLs, so a newer-patch
  player would *probably* still load them — inferred), fall back to .76f1 if
  the Xcode 27 build breaks. Also **not tested**: whether the 2022.3.35f1
  *editor itself* runs on macOS 27.

## 2. Installing 2022.3.35f1 via Hub CLI (do NOT run yet)

- Changeset **verified: `011206c7a712`** (measured, unity.com release page for
  2022.3.35f1, released Jun 27 2024). Install link form:
  `unityhub://2022.3.35f1/011206c7a712`.
- Module ID for iOS Build Support is **`ios`** (measured — local Hub CLI
  `help` output and docs.unity.com Hub CLI reference agree).
- Local Hub CLI `help` confirms syntax (measured):
  `install --version <v> [--changeset <c>] [--module <ids>] [--architecture <a>]`.
  Note: local help says macOS default architecture is Intel x86_64 — pass
  `--architecture arm64` explicitly on Apple Silicon. Hub CLI is deprecated
  since Hub 3.18 in favor of the new Unity CLI (reported, docs page header).
- Exact command (for orchestrator approval; not executed):
  ```
  "/Applications/Unity Hub.app/Contents/MacOS/Unity Hub" -- --headless install \
    --version 2022.3.35f1 --changeset 011206c7a712 --module ios --architecture arm64
  ```
  (`--changeset` required if the version is no longer in `editors -r`; harmless
  to include regardless. `--childModules` unnecessary for `ios`.)
- Download size (measured via HTTP HEAD on download.unity3d.com, no download):
  - `MacEditorInstallerArm64/Unity-2022.3.35f1.pkg`: **4,299,550,754 bytes (~4.0 GiB)**
  - `MacEditorTargetInstaller/UnitySetup-iOS-Support-for-Editor-2022.3.35f1.pkg`:
    **554,850,309 bytes (~529 MiB)**
  - Total ≈ **4.6 GB** (+ Xcode-generated iOS build folder later, several GB).
- Manual fallback URLs (measured, from release page): same under
  `https://download.unity3d.com/download_unity/011206c7a712/...` as above.
- Latest-patch fallback: 2022.3.76f1 / changeset d938583f0741 (same URL pattern;
  changeset from third-party aggregator — re-verify on unity.com page before use).

## 3. Licensing

### Unity (measured from Editor Software Terms, last updated June 30 2026)

- **Unity Personal is fine on cost/eligibility**: Financial Threshold $200,000
  trailing-12-month Total Finances; free; no Runtime Fee for projects built
  with Unity 6 or earlier versions; splash screen may be removed (reported,
  post-2024 terms change; consistent with current terms text).
- Watch the June 2026 "User Modifications" clause: porting/wrapping/preparing
  a Project for a **non-Unity-Supported Platform** needs a separate grant.
  iOS **is** a Unity Supported Platform, so a plain iOS player build is inside
  the grant. No clause about "extracted third-party assets" found in the
  Software Terms — the constraint is that you hold the rights to what you put
  in (you do for private use; see Ludeon below).
- Scope nit: Editor rights are granted to "develop your Projects". Rebuilding
  another studio's game, even privately, is not literally "your Project"
  (measured wording; legal significance **not tested** — private,
  non-distributed use is the lowest-risk posture, and nothing in the terms
  demands publishing).

### Ludeon EULA (measured — read locally at RimWorldMac-nosteam.app/EULA.txt)

- Licence: "you purchase a perpetual, revocable, and limited licence to
  install and use RimWorld … **for your own personal use**".
- "ONE KEY RULE": "you **can't sell, share, or modify any part of the
  Software unless we agree** to it in advance."
- Decompile: "You're allowed to 'decompile' our game assets and look through
  our code, art, sound, and other resources **for learning purposes, or to
  use our resources as a basis or reference for a Mod**. However, you're
  **not allowed to rip these resources out and pass them around
  independently**."
- Mods: "must only work with the full, registered copy", "may not be
  distributed together with the base game or any official expansions, as a
  'modded version'"; termination on breach ("we can revoke your access …
  with no refund").

## 4. Apple signing: free vs paid, StikJIT needs

- Free Apple ID sideloading (reported, long-standing, unchanged pattern):
  apps expire after **7 days** (re-sign/reinstall to renew); **10 App ID
  registrations per 7 days**; no TestFlight/App Store; custom/restricted
  entitlements generally unavailable.
- Paid Developer Program ($99/yr) (reported): 1-year certs, TestFlight,
  custom entitlements subject to Apple approval.
- `get-task-allow`: present (`true`) in Xcode development/debug-signed builds;
  absent in distribution builds (reported; standard Apple behavior).
- StikJIT INTEGRATION.md (measured, fetched full text):
  - "The process receiving JIT **must have `get-task-allow`**."
  - Host must self-check via `SecTaskCopyValueForEntitlement(...,
    "get-task-allow")`; if missing, "Reinstall the app using a signing method
    that preserves this entitlement."
  - Requires: **iOS 17.4+** (helper deployment target), **Developer Mode**,
    **pairing file** at `Documents/StikJIT/pairingFile.plist` (import via
    document picker or AFC/Finder file sharing), **LocalDevVPN** connected,
    DDI mount (persists until reboot; iOS 26.4+ uses 5-file cryptex DDI).
  - On TXM/SPTM devices the app's JIT allocator must implement the
    `JIT26PrepareRegion`/`JIT26Detach` (`brk #0xf00d`) protocol and preallocate
    all RX regions before detach — IL2CPP builds have **no JIT allocator at
    all**, so this whole stack is Track A-only (consistent with.
- Consequence for Track B (IL2CPP): no JIT needed, so StikJIT is irrelevant;
  plain Xcode dev signing (free ID OK, 7-day loop) suffices. `get-task-allow`
  still comes along with dev signing automatically.

## 5. Memory/thermal reality (iPhones, 2026)

- `com.apple.developer.kernel.increased-memory-limit` entitlement exists
  (measured — Apple Entitlements doc page resolves; full text fetch failed).
  It raises the jetsam ceiling on supported devices; historically the base
  per-app cap was ~5 GB (reported, 2021 sources) with the entitlement allowing
  more.
- Actual 2026 per-device jetsam numbers (e.g. iPhone 15/16-class, 8 GB RAM):
  **not tested** — web search returned no usable current figures. RimWorld
  late-game can exceed 4–8 GB on desktop; on an 8 GB iPhone this is the
  tightest physical constraint after shaders.
- Two caveats: (a) the entitlement is a *non-standard* entitlement — expect it
  to require a **paid** team/profile, not a free Apple ID (inferred, verify at
  signing time); (b) even with it, jetsam + thermal throttling on sustained
  simulation load must be measured on-device, not reasoned about.
- Recommended: once a build runs, read the real limit from a jetsam event log
  / `memorystatus` and size test colonies accordingly. No desktop-RAM
  assumption transfers.

## 6. Go / no-go

**CONDITIONAL GO on 2022.3.35f1 + Xcode 27.1** (sideload/private use only):

1. Editor + iOS module are directly installable (verified changeset, URLs,
   sizes; ~4.6 GB). Nothing about the combo is *known* broken — but nothing
   is *verified* working either: no official 2022.3/Xcode-27 support exists,
   and a later-2022.3 fix for an Xcode 26 IL2CPP stripping bug proves this
   toolchain era bites old patches.
2. Plan A: install .35f1 + ios module, generate the Xcode project, build with
   Xcode 27.1. Plan B (pre-approved trigger: any Xcode/SDK build failure in
   generated IL2CPP code): switch to latest 2022.3 patch (.76f1 as of May 2026).
3. Licensing is compatible with strictly private, non-distributed use under
   both Unity Personal ($200k threshold) and the Ludeon EULA's personal-use
   licence; the Ludeon "no modification" clause is the one residual legal
   wrinkle — mitigated by never distributing anything.
4. Signing: free Apple ID suffices for Track B dev-signed sideload (7-day
   re-sign loop); budget $99/yr if `increased-memory-limit` proves necessary,
   since that entitlement is unlikely to work on a free team.
5. Do not claim feasibility until: editor launches on macOS 27 → iOS Xcode
   project generates → builds under Xcode 27.1 → launches on the iOS 27.0
   device. Memory ceiling must then be measured on-device.
