#!/bin/bash
# Bootstrap probe pipeline (run from probes/bootstrap/). Needs, outside the repo:
#   fixed-tool patched Assembly-CSharp.dll in Assets/Plugins/Game/ (patchtool output, no post-fix)
#   $BOOT_TMP/device/iOSGameData/...             (game XML, made by the stage step, copied to the app container)
# Steps: stage | unity | xcode | install | data | launch | pull   (see REPLICATE.md)
set -e
cd "$(dirname "$0")"
UDID=${UDID:-<DEVICE_UDID>}  # override: UDID=<ipad> ./build_and_run.sh ...
BID=com.example.rimworldios.bootstrap
BOOT_TMP=${BOOT_TMP:-$RW_WORK/rw-bootstrap}
GAME_APP=${GAME_APP:-$PWD/../../RimWorldMac-nosteam.app}
UNITY=/Applications/Unity/Hub/Editor/2022.3.35f1/Unity.app/Contents/MacOS/Unity
APP=build/DerivedData/Build/Products/Release-iphoneos/RWBootstrap.app
mkdir -p "$BOOT_TMP"
for step in "$@"; do case $step in
  stage)   # game XML the patched game reads from Documents/iOSGameData/Data/<Pack> (transform T4); English only (no Languages/*.tar)
           for P in Core Royalty Ideology Biotech Anomaly Odyssey; do
             for D in About Defs Languages Patches; do
               [ -d "$GAME_APP/Data/$P/$D" ] || continue
               mkdir -p "$BOOT_TMP/device/iOSGameData/Data/$P/$D"
               rsync -a --delete --delete-excluded --exclude "*.tar" "$GAME_APP/Data/$P/$D/" "$BOOT_TMP/device/iOSGameData/Data/$P/$D/"
             done
           done ;;
  unity)   $UNITY -batchmode -quit -projectPath "$PWD" -buildTarget iOS -executeMethod BootstrapBuilder.BuildIOS -logFile $BOOT_TMP/unity-build.log
           ./repatch_ios.sh ;;
  xcode)   xcodebuild -project build/ios/Unity-iPhone.xcodeproj -scheme Unity-iPhone -configuration Release \
             -destination "id=$UDID" -derivedDataPath build/DerivedData -allowProvisioningUpdates -allowProvisioningDeviceRegistration build > $BOOT_TMP/xcode-build.log 2>&1 ;;
  install) xcrun devicectl device install app --device $UDID $APP ;;
  data)    xcrun devicectl device copy to --device $UDID --domain-type appDataContainer --domain-identifier $BID \
             --source $BOOT_TMP/device/iOSGameData --destination Documents/iOSGameData ;;
  launch)  xcrun devicectl device process launch --device $UDID --terminate-existing $BID ;;
  pull)    xcrun devicectl device copy from --device $UDID --domain-type appDataContainer --domain-identifier $BID \
             --source Documents/bootstrap.log --destination $BOOT_TMP/bootstrap.log ;;
esac; done
