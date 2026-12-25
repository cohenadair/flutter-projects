# Release builds & stores

The release skills own their own error tables (see the README). This file
holds the incidents and quirks behind them.

## Release builds

### `Error: missing required env vars: APPLE_TEAM_ID APPLE_ID APPLE_APP_SPECIFIC_PASSWORD`

- **Seen:** anglers-log, running `../../build_and_upload_release.sh ios`
  from inside `anglers-log/mobile`.
- **Cause:** the root script sources `<project-dir>/release_credentials.sh`
  (local, gitignored). It wasn't found for the directory the script
  resolved as the project, or the file doesn't exist there (e.g. a fresh
  worktree).
- **Fix:** run from the monorepo root with the project dir as an argument
  (`./build_and_upload_release.sh anglers-log/mobile …`), from the main
  checkout. If the file is missing, ask the user; never recreate
  credentials.
- **Related:** `build-and-upload-release` → Run the script.

### Release shipped without merged fixes

- **Seen:** activity-log `2.0.5+2026111701`.
- **Cause:** the build compiles the local checkout; merged PRs weren't
  pulled.
- **Fix:** pull the app repo and adair-flutter-lib (`--ff-only`) before
  every non-retry build. `build-and-upload-release` Step 4.

### Release gave every user Pro for free

- **Seen:** anglers-log `2.8.0+2026092502`.
- **Cause:** a local dev override in adair-flutter-lib's
  `SubscriptionManager` (`bool get isPro => true;`) compiled into the
  release.
- **Fix:** `build-and-upload-release` Step 5 checks and reverts it before
  every build.

### Release upload picked up another session's uncommitted edit

- **Seen:** activity-log `2.0.5+2026111702` (Android).
- **Fix:** before every run, check for other builds of the project and
  re-check `git status` (`build-and-upload-release` Step 8).

### Version prompt silently does nothing

- **Cause:** `bump_pubspec_version.sh`'s `read -p` only fires on a real TTY,
  which a tool invocation isn't.
- **Fix:** always pass `--version=X.Y.Z` explicitly.

### Pro IQ's Android upload fails right after a good build (wrong tenant's AAB)

- **Symptom:** `✓ Built .../proIqRelease/app-proIq-release.aab`, then
  `Google Play upload failed` at `==> [android] Uploading AAB`.
- **Seen:** pro-iq, 2026-11-24.
- **Cause:** `build_and_upload_release.sh` took the first `.aab` anywhere in
  `build/app/outputs/bundle`, where earlier tenants' bundles stay, so it
  chose Hill Method Coaching's. That this caused the 2026-11-24 failure is
  inferred: the log has no Google error text.
- **Fix:** the script now searches only `<flavor>Release/` (`release/` with
  no flavor). Checked 2026-12-25 with a stand-in `flutter` and
  `--skip-upload`, not with a real upload.

## Play API shows production `completed` for a release Console never sent to review

- **Seen:** tapd 3.0.5 (2026112701), 2026-12-03. Console blocked the
  submission with a pre-review check (16 KB crash), while
  `store_release.py status` showed production `completed` and the public
  listing still showed 3.0.4.
- **Fix:** don't treat `completed` as live. Check Console's Publishing
  overview, or the public listing's "Updated on" date.

## Play upload fails at commit: "Changes cannot be sent for review automatically"

- **Symptom:** `curl: (22) ... error: 400` at `==> [android] Committing edit`,
  with `Please set the query parameter changesNotSentForReview to true.`
- **Seen:** tapd 3.1.0 (2026120801, 2026120802), internal track, 2026-12-08;
  tapd 3.1.0 (2026120902), 2026-12-09; tapd 3.1.0 (2026121101, 2026121103), 2026-12-11;
  tapd 3.1.1 (2026121601), 2026-12-16; tapd 3.1.1 (2026121801), 2026-12-18.
- **Cause:** Play won't auto-send this app's changes for review. Usually a
  rejected or blocked submission is waiting in Console (not confirmed here).
  The edit isn't committed, so nothing changed on Play.
- **Fix:** ask the user to check Console's Publishing overview.
  `build_and_upload_release.sh` has no flag for
  `changesNotSentForReview`. For an RC build on the internal track this is
  pre-approved (`build-and-upload-release` → Step 10); otherwise get the
  user's OK. Then upload the built AAB once
  with a scratchpad copy of its `play_api_curl` and `google_play_upload`,
  adding `?changesNotSentForReview=true` to `:commit` (no rebuild). Run it
  from `<project>/mobile`: the key path in `release_credentials.sh` is
  relative. The user then sends the changes from Console, which also sends
  anything else waiting there. Worked 2026-12-08 (twice), 2026-12-09, 2026-12-11 and 2026-12-18.
  The `sed -n` range drifts: end it at the closing `}` of `google_play_upload` (line 383 on 2026-12-18).
  When asking, say that "review" means Google Play's policy review of the
  app's pending changes, not a production release: the user took
  "upload without review" to mean binaries were going to production review.
  Quick recipe: `sed -n '293,383p' build_and_upload_release.sh` into a
  scratchpad file, change `:commit"` to `:commit?changesNotSentForReview=true"`,
  then from `<project>/mobile`: `source ./release_credentials.sh`, source the
  file, and run `ANDROID_PACKAGE_NAME=<applicationId> APP_VERSION=<pubspec
  version> google_play_upload "$PWD/build/app/outputs/bundle/release/app-release.aab"`.
  Line numbers drift; find `play_api_curl` and `google_play_upload` first.
- **`store_release.py prepare`:** hits the same 400 when committing the draft; it now retries
  the commit with `changesNotSentForReview=true` automatically (worked for tapd 3.1.0, 2026-12-10).
  The draft then waits in Console for the user to send.

### Google Play rejects a kids-appealing app over ads or target audience

- **Symptom:** rejection email saying the app is designed for children, or
  that its ads are inappropriate, although AdMob's console is set to G only.
- **Seen:** tapd, 2026-12-18.
- **Cause:** Google judges Tapd a children's app, so the Families Policy
  applies, and it is checked in the app, not only in the AdMob console.
  Declaring 13+ only was also rejected.
- **Fix:** set `RequestConfiguration` (`ageRestrictedTreatment: child`,
  `maxAdContentRating: G`) before `MobileAds.instance.initialize()`, then the
  user updates Play Console's Target audience (they chose under-13 only, which
  doesn't restrict who can install), Ads and Data safety forms and resubmits.
  Whether Google accepted this is not recorded here yet.

### A build finished processing but isn't available in TestFlight

- **Seen:** tapd 3.1.0 (2026120901), 2026-12-09. Cause not found on the
  server side.
- **Check (App Store Connect API):** `processingState`, the internal testing
  state (`IN_BETA_TESTING`), the beta groups it's in, whether the tester is
  in that group, and export compliance ("Missing Compliance").
- **Note:** external groups get a build only after a beta review submission
  (`READY_FOR_BETA_SUBMISSION` until then). If all of the above are fine, the
  cause is on the device: pull to refresh in the TestFlight app.

### App Store Connect: `SPEC_MISMATCH` on an app preview video

- **Symptom:** `App Store Connect rejected <file>.mp4: SPEC_MISMATCH` (screenshots in the same run upload fine).
- **Seen:** tapd, 2026-12-11.
- **Cause:** the 6.9" iPhone preview slot needs 886x1920 (or 1320x2868 etc.), not the 1080x1920 the Tapd promo is built at.
- **Fix:** `python3 build_video.py --device iphone --max-clip 4.5 --fps 30 --width 886 --out tapd-app-preview-886x1920.mp4` (Tapd), then name it `iphone_1320x2868_en_01-preview.mp4` in the `--media` folder and rerun `store_release.py media`. iPad 13" previews use 1200x1600 (`--device ipad --width 1200 --height 1600`, named `ipad_2064x2752_en_01-preview.mp4`); the iPad clips are recorded with `capture.py tapd --devices ipad --only v01-colors,...`.
