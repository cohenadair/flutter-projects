# Android

## Emulator

### Emulator boots but `am start -W` and `screencap` hang

- **Symptom:** the install succeeds, then adb shell commands time out; the
  first emulator process may later exit with code 139.
- **Seen:** tapd, 2026-12-07 (16 GB Mac, under 1 GB of swap free).
- **Cause:** host memory pressure.
- **Fix:** `adb emu kill`, then boot once with `-no-window -no-snapshot`;
  adb screenshots and input work headless.
- **Related:** `reproduce-bug` devices.md → Android (check memory first).

### Every screenshot takes ~10 s and taps land late

- **Symptom:** `adb exec-out screencap` takes about 10 s, `android.sh` times
  out, and a tap's result shows up several steps later. The emulator log says
  `Software GL rendering will be used due to system memory pressure`.
- **Seen:** tapd and activity-log, 2026-12-27.
- **Cause:** too little free memory at boot, often right after builds or an
  iOS simulator, so the emulator picks software graphics until it restarts.
- **Fix:** `adb emu kill`, then boot with `-no-window -no-snapshot`
  (screenshots dropped to 0.5 s). Until then, `adb emu screenrecord
  screenshot <dir>` captures from the host in about 0.5 s.

### Emulator hangs on boot (`offline` in adb) or crawls

- **Symptom:** the VM sits idle and `adb devices` shows `offline`, or the
  emulator is extremely slow.
- **Cause:** this Mac has 16 GB of RAM and is often swapping; with swap
  nearly full the emulator can't boot properly.
- **Fix:** check `sysctl vm.swapusage` before booting. If it's nearly full,
  tell the user what's using memory rather than retrying. Don't change the
  AVD's `config.ini`.
- **Related:** `reproduce-bug` Step 4.

### `Can't find service: package` / adb stays `offline` after boot

- **Cause:** the emulator's system server stopped responding.
- **Fix:** `adb emu kill`, then boot it again.

### `INSTALL_FAILED_INSUFFICIENT_STORAGE`

- **Fix:** check `adb shell df -h /data`, shut the emulator down and boot it
  with `-wipe-data` (allowed without asking). Don't uninstall the user's
  other apps to make room.

### `adb shell input text` doesn't type into Flutter text fields

- **Fix:** type with key events; `reproduce-bug/scripts/android.sh type`
  does this.

### Taps land on a Google sign-in or system screen

- **Cause:** a script of taps ran ahead of a slow emulator.
- **Fix:** never chain steps blind; screenshot after each step and check
  `android.sh focus` shows the app's package.

### Force quitting an app from the recent apps screen

- **Seen:** activity-log on Pixel_9_Pro, 2026-12-26. Short, fast swipes
  (200-250 ms) left the app open, so the "relaunch" was the same process.
- **Fix:** `adb shell input touchscreen swipe 640 1900 640 50 500` with the
  app's card in the middle. Check that `adb shell pidof <package>` is empty
  before reopening. Don't use `am force-stop` when the app's notification
  has to stay: it removes it.

### Seeding an app's files or preferences on the emulator

- **Fix:** with a debug build and the app stopped: `adb push <file>
  /data/local/tmp/`, then `adb shell run-as <package> cp
  /data/local/tmp/<file> <path in the app's data folder>`.

### No location updates after "No thanks" on Location Accuracy

- **Seen:** anglers-log, 2026-12-25.
- **Cause:** declining Google's Location Accuracy dialog stops updates for
  that session, even with the location permission granted.
- **Fix:** tap "Turn on" instead when the test needs a moving location.

## Builds

### Release build crashes at launch: `Failed to create an instance of androidx.work.impl.WorkDatabase`

- **Seen:** tapd 3.0.5, 2026-12-03 (Crashlytics `74287264…`, tapd#129). Play
  Console reported it as "Your release may not support 16 KB page sizes".
- **Cause:** AGP 9's R8 removes `WorkDatabase_Impl.<init>()`; the rule in
  the old `room-runtime` (2.2.5, via `google_mobile_ads`) doesn't name it.
  `build/app/outputs/mapping/release/usage.txt` lists what R8 removed.
- **Fix:** in `android/app/proguard-rules.pro`:
  `-keep class * extends androidx.room.RoomDatabase { void <init>(); }`.
- **Watch:** debug builds don't run R8, so after an AGP upgrade launch a
  release build once.

### Reproducing a release-only (R8) bug in a worktree

- **Fix:** write a worktree `android/keystore.properties` pointing at
  `~/.android/debug.keystore` (alias `androiddebugkey`, passwords
  `android`), never the release keystore. tapd also needs
  `mobile/assets/sensitive.properties` symlinked to the main checkout's
  target, or the build fails with `No file or variants found for asset`.
  Turn on airplane mode before launching a crashing build, and uninstall it
  before going online, so the crash isn't sent to production Crashlytics.

### `(eval):1: no such file or directory: ./gradlew` in a worktree

- **Seen:** pro-iq worktree, 2026-11-24.
- **Cause:** `android/gradlew` is gitignored, so a fresh git worktree
  doesn't have it.
- **Fix:** build with Flutter instead, e.g. `flutter build apk --debug
  --flavor <flavor> --dart-define-from-file=dart-defines/<tenant>.json`
  (pro-iq).

### Release build fails without `keystore.properties`

- **Cause:** anglers-log and activity-log release builds need
  `android/keystore.properties` and the release keystore, which are
  gitignored and never copied into worktrees.
- **Fix:** for repros and verification, build debug APKs
  (`flutter build apk --debug`). Never copy release keystores into a
  worktree.

### Store capture: `no response from the app for 10m`, then `Timed out waiting for Pixel_9_Pro to boot`

- **Symptom:** `capture.py`/`bin/capture.dart` fails on android-phone with an empty
  app log, then android-tablet never boots.
- **Seen:** tapd, 2026-12-16, first run after wiping the AVD.
- **Cause:** probably the tool loading a stale quick-boot snapshot (not confirmed).
- **Fix:** boot it first with `emulator -avd Pixel_9_Pro -no-snapshot -cores 6
  -memory 4096`, wait for `sys.boot_completed`, then run the capture, which
  reuses the running emulator.
