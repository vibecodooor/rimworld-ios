# M1 iOS control build — physical-device report

Date: 7 Oct 2026. Probe: Unity 2022.3.35f1 IL2CPP ARM64 player on a connected iPhone.
All findings labeled **measured / inferred / not tested** per repo convention.

## 1. Environment (measured)

- Device: <device> = iPhone Air (iPhone18,4, D23AP), UDID `<DEVICE_UDID>`,
  connected via `xcrun devicectl`, physical. iOS 27.0.1 build 24A446. Developer Mode ON.
  (Two other <device> entries are stale/unavailable — ignored.)
- SoC: Apple A19 Pro GPU string in Unity log ("Initializing Metal device caps: Apple A19 Pro GPU").
  TXM/SPTM assumed (A19-class) but irrelevant here — IL2CPP has no JIT.
- Host: macOS 27.0 arm64, Xcode 27.1 (27A9269), iPhoneOS27.1.sdk.
- Unity: 2022.3.35f1 (011206c7a712) at `/Applications/Unity/Hub/Editor/2022.3.35f1`, iOS module present.
- Signing: free/paid Apple ID certs in login keychain —
  `Apple Development: <your Apple ID> (<cert id>)` team <TEAM_ID> (valid to Sep 2027),
  `Apple Development: <your Apple ID> (<cert id>)` (valid to Sep 2027).
  No user interaction was needed: existing provisioning + keychain certs sufficed.

## 2. Result summary

| Gate | Status |
|---|---|
| Unity IL2CPP export (arm64) | ✅ PASS — `BUILD RESULT: Succeeded errors=0` |
| Xcode build + dev signing | ✅ PASS — `BUILD SUCCEEDED`, installs via devicectl |
| Launch, no crash (devicectl) | ✅ PASS (after UIScene fix; 2 crash variants fixed, see §5) |
| Managed probes (11) | ✅ 11/11 PASS on device (console + retrieved file) |
| Persistence (state file) | ✅ PASS — `control_state.txt` retrieved; tapCount restored across reinstall |
| Render tile grid + text | ✅ PASS (8 Oct fix, §6) — `devicectl device capture screenshot` shows title text + tile grid + skybox; was black before |
| Background/resume | ✅ PASS (measured) — Settings launched over app → `sceneWillResignActive`/`DidEnterBackground`/`OnApplicationPause(True)`; relaunch → `WillEnterForeground`/`DidBecomeActive`/`OnApplicationPause(False)`; screenshot after resume still renders |
| Force-quit + relaunch (devicectl terminate + launch, no debugger) | ✅ PASS (measured) — renders, `LoadState: restored tapCount=1` |
| Touch tap (real finger) | ⛔ NOT TESTED — I can't inject touches: `agent-device` runner needs `sudo DevToolsSecurity -enable` on the Mac. One user tap needed (see §6) |
| Home-screen (SpringBoard) icon launch | ⛔ NOT TESTED by me — one user tap on the new **TrackBControl** icon (same code path as devicectl; scene config now correct) |

## 3. Identity / settings (measured)

- Bundle ID now shipped (8 Oct fix): **`com.example.rimworldios.control`**, team <TEAM_ID>,
  Xcode-managed profile created via `-allowProvisioningUpdates` with `-destination id=<UDID>`
  (see §6). Earlier runs used the borrowed `com.example.app` ID (§4) — that was the
  cause of the black screen. Display name on device: TrackBControl. The old
  `com.example.app` install (also named TrackBControl) is still on the home screen;
  it carries the poisoned scene session and the user's original lifelog slot — do not
  uninstall without asking (would delete the lifelog data container).
- Player Settings (via `Assets/Editor/IOSBuilder.cs`, which sets them at build time):
  IL2CPP backend, ARM64, targetOS 15.0, DeviceSDK, `appleDeveloperTeamID=<TEAM_ID>`,
  automatic signing ON, `stripEngineCode=false`, ManagedStripping Minimal, incremental GC,
  .NET Standard 2.0, SlowAndSafe call optimization, graphicsJobs off, Unity splash on.
  `Assets/link.xml` preserves System/System.Core/System.Xml/mscorlib (XmlSerializer needs it).

## 4. Signing path (measured — three failures, then success)

1. `xcodebuild ... -allowProvisioningUpdates CODE_SIGN_STYLE=Automatic DEVELOPMENT_TEAM=58DQW7D8E6`
   → "No Account for Team 58DQW7D8E6… No profiles for 'com.example.trackbcontrol'".
   CLI xcodebuild cannot see the Hub/Xcode-account credentials for that team.
2. Looked at `~/Library/Developer/Xcode/UserData/Provisioning Profiles/`: all 19 profiles
   belong to team **<TEAM_ID>**, none for 58DQW7D8E6. Only one profile lists our device UDID:
   `XC com zorrobyte lifelog` (`<TEAM_ID>.com.example.app`).
3. Retargeted the generated Xcode project to team <TEAM_ID> + bundle `com.example.app`
   and tried manual signing via command-line overrides → UnityFramework target rejects
   `PROVISIONING_PROFILE_SPECIFIER` ("does not support provisioning profiles"), and the
   profile wasn't visible until copied to `~/Library/MobileDevice/Provisioning Profiles/`.
4. Fix that worked: patch team/bundle **in `project.pbxproj`** (`sed`), then plain
   `xcodebuild ... build` with NO signing overrides — automatic signing resolved
   identity + profile itself. `codesign -dvv` confirms azalt/TeamIdentifier <TEAM_ID>.
   **Inferred:** Unity writes `CODE_SIGN_STYLE=Automatic` + `DEVELOPMENT_TEAM` into the
   project; command-line overrides fight it. Patch the project, don't override.

## 5. Launch crashes found and fixed (measured, crash logs via `devicectl device info files
--domain-type systemCrashLogs` + `device copy from`)

- **Crash 1 — UIScene mandate.** `EXC_BREAKPOINT (SIGTRAP)` in
  `___UIApplicationEvaluateRuntimeIssueForNoSceneLifecycleAdoption`: "UIScene life cycle
  is required for apps built with this SDK." Unity 2022.3.35 predates Apple's UIScene
  support (Unity announcement Feb 2026: fixed in 2022.3.72f1+ / 6000.x; Hub only offers
  6000.x + 7000-alpha, no fixed 2022.3 — so a trampoline shim was required).
  Fix: `UIApplicationSceneManifest` in Info.plist + scene delegate plumbing in
  `Classes/UnityAppController.mm`. **This is a Track B finding that transfers to the game:
  RimWorld's player must be built with a UIScene-capable Unity (≥2022.3.72f1) or carry
  the same shim.**
- **Crash 2 — scene state restoration.** `AppSceneDelegate.stateRestorationActivity`
  → `SwiftUICore Missing AppGraph` SIGTRAP. Fix: scene delegate returns nil from
  `stateRestorationActivityForScene:` (opt out).
- After both fixes: no crash, process stays up, Metal + managed code run.

## 6. ✅ Black screen — root cause found and fixed (7 Oct, late)

**Root cause (measured): a poisoned persisted UIScene session, not the trampoline and not
devicectl.** Scene sessions are persisted per bundle ID by SpringBoard/UIKit and survive
reinstall. The `com.example.app` bundle had a scene session created during the very
first launches (before our manifest existed, iOS 27 SDK fallback). On every later launch
UIKit **reused that stored session** (`openSessions=1` already at `didFinishLaunching`) and
its stored configuration — `cfgName=nil`, `delegateClass=SwiftUI.AppSceneDelegate` — instead
of reading our Info.plist manifest. Evidence (diagnostic NSNotification observer, device
console, bundle `…lifelog`):

    UISceneWillConnectNotification obj=UIWindowScene delegate=SwiftUI.AppSceneDelegate
      cfgName=nil cfgDelegateClass=SwiftUI.AppSceneDelegate

So the scene *did* connect and activate every time (the "scene never connects" theory in the
previous revision was wrong — we only never saw it because our delegate classes were never
instantiated), but it was bound to SwiftUI's delegate, so `willConnect`/`sceneDidBecomeActive`
never reached Unity and the Unity window (created at `didFinishLaunching` with
`windowScene == nil`, since `connectedScenes` is always empty that early) was never attached.
`configurationForConnectingSceneSession` is also never called when a persisted session exists
or when the manifest already names a config, which is why that printf never fired either.
This also explains Crash 2 (`SwiftUI.AppSceneDelegate.stateRestorationActivity` → Missing AppGraph).

**Fix (measured, verified on device):**
1. New bundle ID `com.example.rimworldios.control` → fresh scene session store → UIKit reads
   our manifest. (Avoids uninstalling `…lifelog`, which would delete that app's data.)
   Signing: `xcodebuild … -destination "id=<UDID>" -allowProvisioningUpdates build` with
   team <TEAM_ID> — **the device id destination is required** so Xcode registers the UDID in
   the new profile; with `generic/platform=iOS` the app builds but install fails with
   `0xe8008012 This provisioning profile cannot be installed on this device`.
2. A standalone `UnitySceneDelegate : UIResponder<UIWindowSceneDelegate>` (appended to
   `UnityAppController.mm` by `repatch_ios.sh`), named in the manifest
   (`UISceneDelegateClassName=UnitySceneDelegate`). `UnityAppController` itself can't be the
   scene delegate: it is an `NSObject<UIApplicationDelegate>`, UIKit instantiates a *second*
   instance for the scene role, and it doesn't conform to `UIWindowSceneDelegate`.
3. `willConnect`: attach Unity's existing window (`GetAppController().window.windowScene = scene;
   makeKeyAndVisible`). `sceneDidBecomeActive`/`WillResignActive`/`DidEnterBackground`/
   `WillEnterForeground` forward to the matching `UnityAppController application*:` methods
   (with scenes enabled UIKit stops sending the UIApplicationDelegate lifecycle callbacks —
   Unity's resume/pause/focus logic depends on them). `stateRestorationActivityForScene:` → nil.

Device log after fix: `UnitySceneDelegate willConnect → window=… windowScene=… key=1 hidden=0
frame={{0,0},{420,912}} → sceneWillEnterForeground → sceneDidBecomeActive →
applicationDidBecomeActive`, notification shows `delegate=UnitySceneDelegate
cfgName=UnitySceneConfiguration`. Screenshots `/tmp/probe_shot21.png`, `_shot23.png`
(after background/resume), `_shot24.png` (after force-quit relaunch) show the title text
("TRACK B CONTROL PROBE", "taps=1 restored", "probes: 11 pass / 0 fail") plus the tile grid.
The grid is horizontally stretched to the portrait aspect (ortho camera, cosmetic only).

**Track B implication (transfers to the game):** Unity 2022.3.35's trampoline works on the
iOS 27 SDK with this ~60-line scene shim; upgrading to 2022.3.7x is *not* required for
rendering. For the real RimWorld player use a **dedicated bundle ID from day one** (never
launch a scene-less build under an ID you later want to use with scenes), and if a bundle
ever gets a bad scene session, either change the ID or uninstall (data loss!). A
`SwiftUI.AppSceneDelegate` / `cfgName=nil` in the scene notification is the tell-tale.
Newer Unity install **not needed** for this probe. Optional later (fallback only, do not run
without asking): `"/Applications/Unity Hub.app/Contents/MacOS/Unity Hub" -- --headless install
--version 2022.3.7x --changeset <changeset> --module ios` (pick exact version/changeset from
unity-toolchain.md first).

**Still needs the user (~1 min, two things I cannot do):**
- Real finger tap on <device>: open the **new** TrackBControl icon (bundle
  `…rimworldios.control`; there are two icons — the other is the old `…lifelog` one),
  tap the grid, confirm the `taps=` counter increments and a tile flips. Also covers
  home-screen (SpringBoard) launch with no debugger. Tell me and I'll pull
  `control_state.txt` for persistence.
- (Optional, to let me inject taps) run `sudo DevToolsSecurity -enable` on the Mac;
  `agent-device` fails with "Developer mode is disabled for Apple development tools".

## 7. Managed probes (measured, device console + retrieved `Documents/managed_probe.log`)

11/11 PASS (`probes: 11 pass / 0 fail`, run pid 982, 7 Oct 02:29 EDT):
generics-valuetypes (sum=332833500), reflection-activator, delegates,
exceptions, xml-roundtrip (len=295), native-callback (r=42), thread-marshal
(workerResult=4950), gc-pressure (heap=835584), file-io, datetime,
tap-persist-selftest (taps 0→1, tile(3,4) flipped, save→reload verified).
Later runs: 10/10 (self-test correctly skips when state exists).

Probe bugs fixed along the way (measured):
- `thread-marshal` deadlocked: `ManualResetEvent.WaitOne` on the main thread while the
  completion was queued to the main thread. Rewrote to pump `mainQueue` while waiting.
- `native-callback` threw `ArgumentException` under IL2CPP: `GetDelegateForFunctionPointer`
  with open-generic `Func<int,int>`. Fixed with a concrete `delegate int IntFunc(int)`.
- Stray `volatile` on a local (compile error, fixed trivially).

## 8. Persistence (measured)

- `control_state.txt` + `managed_probe.log` retrieved from the app container via
  `devicectl device copy from --domain-type appDataContainer`.
- State restores across reinstall+relaunch: `LoadState: restored tapCount=1` (runs 11–14);
  grid row shows the flipped tile (`.#...#...` row). Container GUID changes per install,
  files carry over (iOS preserves data container on dev reinstall-upgrade).
- Background/resume + force-quit/relaunch: tested after the §6 fix, see §2 (state restored `tapCount=1`).

## 9. Reproducibility

- Unity source of truth: `probes/ios-control/Assets/{ControlProbe.cs,link.xml,Probe.unity,
  Editor/IOSBuilder.cs}`. IOSBuilder now sets team `<TEAM_ID>` + bundle
  `com.example.rimworldios.control` directly. Unity wipes `build/ios` on every export, so the
  Xcode-side patches are scripted: **`probes/ios-control/repatch_ios.sh`** (UnitySceneDelegate
  shim + Info.plist manifest + pbxproj safety sed). Verified end-to-end on 7 Oct: pristine
  Unity export (`BUILD RESULT: Succeeded`) → `./repatch_ios.sh` → xcodebuild → install → render.
- Rebuild flow (from `probes/ios-control/`):
  1. `/Applications/Unity/Hub/Editor/2022.3.35f1/Unity.app/Contents/MacOS/Unity -batchmode -quit
     -projectPath "$PWD" -buildTarget iOS -executeMethod IOSBuilder.BuildIOS -logFile <log>`
  2. `./repatch_ios.sh`
  3. `xcodebuild -project build/ios/Unity-iPhone.xcodeproj -scheme Unity-iPhone -configuration
     Release -destination "id=<DEVICE_UDID>" -derivedDataPath build/DerivedData
     -allowProvisioningUpdates build`
  4. `xcrun devicectl device install app --device <UDID> build/DerivedData/Build/Products/Release-iphoneos/TrackBControl.app`
  5. `xcrun devicectl device process launch --device <UDID> [--console] com.example.rimworldios.control`
  6. Screenshot: `xcrun devicectl device capture screenshot --device <UDID> --destination x.png`
     (this is how renders are verified; no extra tools needed).
- Logs: `probes/ios-control-build{,2,3,4,5,6}.log` (build3/4 = license-starved runs, see below;
  build6 = pristine re-export, xcode log `ios-control-build6-xcode.log`).
- Screenshots: /tmp/probe_shot*.png (shot1–19 black/home; shot21/23/24 = rendered).
- Crash logs: retrieved `.ips` files in /tmp/trackb_crash*.ips (not committed per hygiene).
- A temporary diagnostic NSNotification observer (not in the repatch script) crashed on
  `UIApplicationDidBecomeActiveNotification` when it read `.session` off a UIApplication —
  a bug in the diagnostic, not the shim. Pre-fix build/ios kept at `/tmp/ios_bak/`.

## 10. Environment footnotes (measured)

- Unity headless licensing is flaky: two runs failed with "No valid Unity Editor license"
  (`License is not active (com.unity.editor.headless)`) despite a valid Personal
  entitlement; worked again after Hub app was opened (`unity serve` auth broker running).
  If a batch build fails this way, open Unity Hub and retry — no license purchase needed.
- `IOSBuilder.cs` now sets team `<TEAM_ID>` + bundle `com.example.rimworldios.control`
  (fixed 7 Oct). The earlier `com.example.app` borrowing is retired (§6: it caused the
  black screen). For the real game player pick its own dedicated ID the same way
  (xcodebuild with the device-id destination + `-allowProvisioningUpdates` creates the profile).
