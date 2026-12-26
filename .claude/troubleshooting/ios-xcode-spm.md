# iOS, macOS, Xcode & Swift Package Manager

All four apps are on SPM (pro-iq 2026-08-18; activity-log, anglers-log; tapd
2026-09-19). CocoaPods is gone everywhere.

## Swift Package Manager

### Simulator typed text is cut off (`test@exa`)

- **Symptom:** after the simulator tool's `text` action, the field holds only
  the first part of the string, though the tool reports all characters typed.
- **Seen:** activity-log, 2026-12-22 and 2026-12-25 (a `tap` on the next
  field right after `text` cut the name short and lost the email).
- **Cause:** the next `swipe` or `tap` arrives before the keys have all
  landed.
- **Fix:** pass `read_screen: true` on `text` (it waits for the screen to
  settle) and check the field's value before the next input.

### Simulator install: "Activity Log" Needs to Be Updated

- **Symptom:** `does not contain code for any platform and CPU architecture
  combination that is runnable on this device` for
  `ActiveSessionExtension.appex`, `[iOS-simulator, x86_64]`.
- **Seen:** activity-log on an iOS 27.2 simulator, 2026-12-03.
- **Cause:** `ios/Runner.xcodeproj/project.pbxproj` set
  `EXCLUDED_ARCHS[sdk=iphonesimulator*] = arm64` on the extension and
  `RunnerTests`, so they were built x86_64 only.
- **Fix:** both lines removed 2026-12-24. On an older checkout, copy
  `Runner.app` to the scratchpad, delete its `PlugIns` folder, then
  `xcrun simctl install` (Live Activities can't be tested that way).
- **Testing Live Activities on a simulator:** they need Pro. Build with
  `-t <scratch>/main_pro.dart`, a file that calls `SubscriptionManager.set()`
  with a fake whose `isPro` is true, then the app's `main()`. Afterwards run
  `flutter build ios --simulator --debug --config-only`, or
  `ios/Flutter/Generated.xcconfig` keeps pointing at the scratch file.
- **Related:** if SpringBoard then keeps crashing (`The system shell
  probably crashed`), `xcrun simctl erase` the simulator. To fake a time
  zone: `SIMCTL_CHILD_TZ=America/Vancouver xcrun simctl launch ...`.

### Native test fails or crashes now and then: shared `UserDefaults` value missing

- **Seen:** activity-log `EndSessionIntentTests`, 2026-12-24 (crash on
  `logs.last!` with an empty list).
- **Cause:** native tests run inside the real app. Its Dart startup code
  (`LiveActivitiesManager._checkGroupDataIos`) clears the app group's `logs`
  and `ended_activity_ids` about 0.3 s in, while tests are running.
- **Fix:** in `setUp()`, call `testOnlySetDefaults(...)` with a test-only
  `UserDefaults` suite. Never use the app group's storage in a native test.
- **Checking a flaky native test:** `xcodebuild build-for-testing`, then
  `test-without-building -only-testing:<test> -test-iterations 10
  -test-repetition-relaunch-enabled YES -parallel-testing-enabled NO`.

### Simulator: `defaults write` has no effect on an app's preferences

- **Symptom:** values set with `xcrun simctl spawn <udid> defaults write
  <bundle id> flutter.<key> ...` never reach the app.
- **Seen:** tapd on an iOS 27.2 simulator, 2026-12-24.
- **Cause:** a bare bundle ID writes outside the app's container.
- **Fix:** terminate the app, then pass the full path without `.plist`:
  `$(xcrun simctl get_app_container <udid> <bundle id>
  data)/Library/Preferences/<bundle id>`. Reading the plist straight after a
  change in the app can show the old value for a few seconds; wait, or
  restart the app.

### `Could not resolve package dependencies` during a release build

- **Symptom:** iOS/macOS build fails resolving packages, a missing `.zip`
  under `SourcePackages/artifacts`, or an archive that "does not contain a
  binary artifact".
- **Seen:** activity-log `2.0.5+2026111702`, 2026-11-17.
- **Cause:** a concurrent build (another session's `flutter run`, or Xcode)
  resolving packages into the same `build/ios/SourcePackages`.
- **Fix:** make sure nothing else is building the project, then
  `rm -rf <flutter dir>/build/ios/SourcePackages` (or `build/macos/...`)
  and rebuild. Don't clear a healthy cache pre-emptively.
- **Related:** `build-and-upload-release` Step 8 and Step 10.

### `/FirebaseCrashlytics/upload-symbols: No such file` after removing CocoaPods

- **Symptom:** build fails in a Run Script phase calling
  `${PODS_ROOT}/FirebaseCrashlytics/upload-symbols`.
- **Seen:** tapd, 2026-09-19.
- **Cause:** a legacy CocoaPods Crashlytics phase left behind after
  `pod deintegrate` + `flutterfire reconfigure`.
- **Fix:** delete that one Run Script phase; the FlutterFire phase replaces
  it.

### FlutterFire Crashlytics phase can't find its script / dSYMs with SPM

- **Symptom:** the FlutterFire upload-symbols phase fails to find its script
  once CocoaPods is gone, or can't find SPM-built frameworks.
- **Cause:** `flutterfire_cli` < 1.4.1 bug (fixed in 1.4.1, PR #453); and
  `flutter build ipa` clones SPM packages into
  `${SRCROOT}/../build/ios/SourcePackages`, outside BUILD_DIR/DerivedData.
- **Fix:** use `flutterfire_cli` ≥ 1.4.1 (installed globally on this Mac).
  tapd's phase in `ios/Runner.xcodeproj/project.pbxproj` is hand-patched to
  also search `${SRCROOT}/../build/ios/SourcePackages`. Re-running
  `flutterfire reconfigure` overwrites that patch; re-apply it.

### Migrating an app from CocoaPods to SPM

- **Plugin SPM-readiness gaps** only show up by actually running
  `flutter build` with SPM on (`video_player_avfoundation` and
  `permission_handler_apple` needed scoped `flutter pub upgrade` bumps).
- **Strip CocoaPods with `pod deintegrate`**, not by hand-editing
  `project.pbxproj`. It does *not* remove the stale `Pods/Pods.xcodeproj`
  reference in `Runner.xcworkspace/contents.xcworkspacedata`; remove that by
  hand.
- **Build-time regression** after removing the hand-written
  `FirebaseFirestore` git-pod override while still on CocoaPods (~3x)
  disappears once fully on SPM (prebuilt abseil/gRPC binaries).
- `flutter config --enable-swift-package-manager` is `true` machine-wide.
- **Related:** memory `project_spm_migration.md`.

## Xcode & signing

### Simulator tool: `Xcode is installed but not selected`

- **Symptom:** the iOS Simulator tool's `attach` fails with `Run sudo
  xcode-select -s /Applications/Xcode.app/Contents/Developer`.
- **Fix:** it needs the user's password, so the user runs that command
  themselves. Tell them right away and wait; don't switch to driving the
  Simulator app another way without saying so.

### Simulator tool: `The user has not granted Claude access to "iPhone …"`

- **Fix:** the user attaches the device in the simulator panel and clicks
  "Let Claude use it" (once per device). Ask right away, since they may be
  away from the screen; offer Android only if the bug isn't iOS-specific.
- **Related:** `reproduce-bug` → devices.md.

### `.ipa` export fails with "No Accounts" / "missing Xcode-Token"

- **Seen:** tapd, 2026-09-19; tapd 3.0.5, 2026-11-27; activity-log 2.0.6,
  2026-12-03.
- **Symptom:** the archive succeeds, then `Building App Store IPA` prints
  `error: exportArchive No Accounts` and `error: exportArchive No signing
  certificate "iOS Distribution" found`, and the release report says
  `no .ipa found in build/ios/ipa/`. The archive is still left in
  `build/ios/archive/`.
- **Cause:** the Apple ID session in Xcode expired. The distribution
  certificate for team RQ74DU9PML is cloud-managed, not in the keychain,
  so the export needs the signed-in account.
- **Fix:** set `ASC_API_KEY_PATH`, `ASC_API_KEY_ID` and
  `ASC_API_KEY_ISSUER_ID` in `release_credentials.sh`;
  `build_and_upload_release.sh` then exports with the API key. Set for team
  RQ74DU9PML (key SPL8D368Z6, Admin). Without the variables, the user signs
  in again in Xcode → Settings → Accounts.
- **Key role:** the App Manager key 2G8593G253 fails with `Cloud signing
  permission error`; the Admin key exports successfully (2026-12-03).
- **pro-iq macOS variant (2026-12-05, 1.4.0+2026120501):** `xcodebuild
  -exportArchive` fails with `No Accounts` and `No signing certificate "Mac
  Installer Distribution" found` for team 5H63B7B676. iOS still uploads,
  because "Apple Distribution: Pro IQ Inc" is in the keychain, but the Mac
  Installer cert isn't. pro-iq's `release_credentials.sh` sets no
  `ASC_API_KEY_*` vars, so the export has only the expired Xcode session.
  Same fix: sign in again in Xcode, or add an Admin API key for team
  5H63B7B676 (per tenant) to pro-iq's `release_credentials.sh`. Signing in
  again and retrying `--skip-version-bump --tenant=pro-iq macos` uploaded.

## Worktrees

### `requires minimum platform version 15.6 for the iOS platform, but this target supports 15.0` on a worktree's first iOS build

- **Symptom:** `Target Integrity (Xcode): The package product
  'adair-install-attribution-product' requires minimum platform version
  15.6 for the iOS platform, but this target supports 15.0`, though
  `IPHONEOS_DEPLOYMENT_TARGET` is already 15.6 in `project.pbxproj`.
- **Seen:** tapd (PR worktree), 2026-11-26.
- **Cause:** the worktree's generated
  `ios/Flutter/ephemeral/Packages/FlutterGeneratedPluginSwiftPackage/Package.swift`
  starts at `.iOS("15.0")`. Flutter only raises it to the project's
  deployment target (`SwiftPackageManager.updateMinimumDeployment`) partway
  through the build, after Xcode has already resolved the packages.
- **Fix:** build again (`flutter build ios --simulator --debug`). The
  manifest now says 15.6 and the build succeeds. No file changes needed.

### iOS build fails in the FlutterFire Crashlytics step in a fresh worktree

- **Cause:** gitignored config (`firebase.json`, Firebase options, plists)
  isn't copied into new git worktrees.
- **Fix:** copy the gitignored config from the main checkout, as
  `reproduce-bug` Step 3 describes.
- **macOS too (pro-iq, 2026-11-23):** `flutter build macos` in a fresh
  worktree fails in turn with `Did not find the file passed to
  "--dart-define-from-file"`, then `Build input file cannot be found:
  '.../macos/Runner/GoogleService-Info.plist'` (the tenant-copy script phase
  runs after Xcode's input check), then `PathNotFoundException ...
  firebase.json` in the FlutterFire symbol-upload phase. Copy all four up
  front: `dart-defines/`, `firebase.json`,
  `lib/firebase_options/<tenant>.dart` → `lib/firebase_options.dart`, and
  `macos/Runner/Firebase/<tenant>/GoogleService-Info.plist` →
  `macos/Runner/`. The first clean release build compiles every SPM package
  for arm64 and x86_64. It can take 30+ minutes under memory pressure and
  look hung (xcodebuild at 0% CPU while `swift-frontend` runs).

## Simulator

### A system permission alert stays on screen and relaunching the app doesn't clear it

- **Symptom:** after tapping something that requests location or photos,
  the "Allow ... to use ..." alert stays up, even after `simctl privacy
  <udid> grant ...` and `simctl terminate` / `launch`.
- **Seen:** anglers-log, iOS 27.2 simulator, 2026-12-17.
- **Cause:** the alert belongs to SpringBoard, not the app process.
- **Fix:** grant the permission with `simctl privacy`, then
  `xcrun simctl shutdown <udid>` and `boot` the same simulator (re-set
  `simctl location` afterwards), and relaunch the app. The alert is gone and
  the app keeps its data. Grant `location` and `photos` up front, after the
  first install, to avoid it. A `flutter run` session is lost by the reboot.

### Simulator tool: a tap is reported as sent but nothing happens

- **Symptom:** `Tapped at (x, y)` is returned, and the screenshot shows the
  Flutter app unchanged, with correct coordinates.
- **Seen:** tapd on an iPad Pro 13-inch simulator, 2026-12-07, just after a
  swipe and just after a launch.
- **Cause:** not established; the tool reports taps as sent, not landed.
- **Fix:** take a screenshot, then tap again; adding `duration: 0.15`
  worked after a launch. Don't treat the first miss as an app bug.

### Seeding SharedPreferences: `simctl spawn ... defaults write` has no effect

- **Symptom:** `xcrun simctl spawn <udid> defaults write <bundle> flutter.x`
  succeeds, but the app still shows the old value, even after a hot
  restart. `plutil -replace flutter.coins` fails with `Key path not found`.
- **Seen:** tapd (review screenshots), 2026-12-06.
- **Cause:** the app reads the plist in its own data container, not the
  simulator's global domain, and keeps it cached while running. `plutil`
  treats the dot in `flutter.coins` as a key path.
- **Fix:** stop `flutter run`, then
  `P=$(xcrun simctl get_app_container <udid> <bundle> data)/Library/Preferences/<bundle>.plist`
  and `/usr/libexec/PlistBuddy -c "Set :flutter.coins 600" $P`, then start
  `flutter run` again. To hot reload/restart a background `flutter run`,
  start it with `--pid-file <file>` and send `kill -USR1` (reload) or
  `kill -USR2` (restart).

### Debug `.app` launched on the simulator shows a blank screen

- **Symptom:** a `flutter build ios --simulator --debug` app installed with
  the simulator tool's `launch` (or `simctl launch`) stays blank.
- **Seen:** tapd, 2026-12-06. Not seen on 2026-12-25: Activity Log and Tapd
  `--debug` builds rendered and relaunched normally with `simctl install` +
  `simctl launch` on iOS 27.2, so try that first.
- **Cause:** not established (first put down to debug builds waiting for the
  Flutter tool, which the 2026-12-25 runs disprove).
- **Fix:** if it does stay blank, run `flutter run -d <udid>` with `run_in_background: true`
  (output to a log file in the scratchpad), then drive it with the
  simulator tool. Stop that process when done. Or build `--profile` /
  `--release` for a standalone launch.

### Status bar hidden, or its text colour never changes

- **Symptom:** no time, Wi-Fi, or battery in the app, even though
  `SystemChrome.setEnabledSystemUIMode` restores the overlays; or the text
  colour ignores `AppBar` / `SystemUiOverlayStyle`.
- **Seen:** activity-log 2.0.6 RC, Xcode 27.2 / iOS 27.2, 2026-12-03.
- **Cause:** `UIViewControllerBasedStatusBarAppearance` = `false` makes
  Flutter use the deprecated `UIApplication` status bar setters, which had no
  effect here, so `UIStatusBarHidden` = `true` was never undone.
- **Fix:** remove `UIViewControllerBasedStatusBarAppearance`,
  `UIStatusBarHidden`, and `UIStatusBarStyle` from `Info.plist`. Then check
  pages without an `AppBar`: they keep the previous page's text colour unless
  wrapped in `AnnotatedRegion<SystemUiOverlayStyle>`.

### Simulator tool: "Mobile simulator tools require an attended session, and nobody is at this one."

- **Seen:** crashlytics-triage (Tapd iPad link check), 2026-11-26.
- **Cause:** the desktop app's simulator tool (`attach`, `launch`, taps,
  screenshots) refuses while the user is away from the session.
- **Fix:** for a quick check, use `xcrun simctl` from Bash: `boot <udid>`,
  wait until SpringBoard is running (`simctl bootstatus` can return early),
  `openurl <udid> <url>`, then `io <udid> screenshot <path>`. The first
  screenshot after boot can be black, so wait and take another. Anything
  that needs taps in the app waits until the user is back. Shut the
  simulator down afterwards.

### `flutter build ios --simulator` runs past 10 minutes in a fresh worktree

- **Symptom:** the first simulator build in a new worktree exceeds Bash's
  10-minute limit and moves to the background; later builds are quick.
- **Cause:** a new worktree resolves and builds every Swift package from
  scratch.
- **Fix:** run the first build with `run_in_background: true` and wait for
  its completion notice, instead of retrying it.

### Checking whether an app's music or sounds play, on the simulator

- **Seen:** tapd, 2026-12-25.
- **Doesn't work:** `pmset -g assertions` lists the app as playing for as
  long as its audio connection is open, even when it's silent.
- **Fix:** `xcrun simctl spawn <udid> log show --last 1m --info --style
  compact --predicate 'process == "Tapd" AND eventMessage CONTAINS "new
  playback state"'`. Each line has the player's address and `Playing` or
  `Paused`. Tapd's two music players start and pause within 10 ms at launch
  while loading; that isn't audible. On Android, use `adb shell dumpsys
  media.audio_flinger`.

## Runtime

### Game audio dead after returning from the background until app restart

- **Symptom:** on device, music and sound effects are silent after
  backgrounding the app; toggling the music setting doesn't help.
- **Seen:** tapd RC, iPhone 14 on iOS 27, 2026-12-07. Fix not yet confirmed
  on the device.
- **Cause (inferred from plugin source, not reproduced):** audioplayers_darwin
  6.5.0 sets the `AVAudioSession` category once at launch and never calls
  `setActive(true)`. With `isAudioSessionApplicationManaged = true` (below),
  the ads SDK doesn't either, so the app has to.
- **Fix:** call `setCategory(.playback)` and `setActive(true)` on app resume
  (`AppLifecycleListener.onResume`). flutter_fgbg's foreground event is
  `willEnterForeground`, too early to activate.

### Game music or sound effects silent on a real iPhone, fine on the simulator

- **Symptom:** on device, turning music on plays nothing, sound effects
  are missing for a while, or popup chimes never play. Dart-side player
  state says `playing`. Can't be reproduced on the simulator.
- **Seen:** tapd, iPhone 14 on iOS 27, 2026-12-06. Fix not yet confirmed
  on the device.
- **Cause:** Google Mobile Ads manages `AVAudioSession` by default. It sets
  the category to Ambient while a muted video ad (such as a video banner)
  plays and SoloAmbient for unmuted ones; both obey the silent switch. It
  also hands audio back to other apps when its videos stop. audioplayers
  only sets its `.playback` category once, at plugin start. The simulator
  has no silent switch and serves test ads.
- **Fix:** in `AppDelegate`, before ads load:
  `MobileAds.shared.audioVideoManager.isAudioSessionApplicationManaged = true`
  (`import GoogleMobileAds`; the module is visible to Runner under SPM).
