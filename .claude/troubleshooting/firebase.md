# Firebase

## CLI & MCP servers

### `firebase deploy` from `pro-iq/` targets the wrong project

- **Seen:** pro-iq (left pointing at `anglers-log`; date not recorded).
- **Cause:** calling `firebase_update_environment` (either MCP server) or
  `firebase use` writes a per-directory `active_project` override into
  `~/.config/configstore/firebase-tools.json`. It persists after the session
  and outranks each repo's `.firebaserc`.
- **Fix:** remove the override from that file. Never change the active
  project; every `crashlytics_*` tool takes an explicit `appId`.
- **Related:** `crashlytics-triage` → Never change the Firebase CLI's
  active project.

### Firestore MCP tools hit production, not the emulator

- **Cause:** the Firebase plugin's `mcp__plugin_firebase_firebase__firestore_*`
  tools talk to the production `pro-iq` project.
- **Fix:** seed only through the local emulator (REST API or emulator UI).
  The read-only tools are fine for looking up a production document's shape.
- **Related:** `reproduce-bug` Step 5.

### `firestore_query_collection`: "Collection id \"tenants/pro-iq/videos\" is invalid because it contains \"/\""

- **Seen:** pro-iq, querying a tenant subcollection, 2026-11-23.
- **Cause:** the plugin's `firestore_query_collection` takes a top-level
  collection ID only, so it can't reach subcollections such as
  `tenants/<tenant>/videos`.
- **Fix:** use `firestore_list_documents` with
  `parent: "projects/pro-iq/databases/(default)/documents/tenants/<tenant>"`,
  `collectionId: "videos"`, and a `mask.fieldPaths` list to keep the
  output small, then filter the results yourself.

### No `crashlytics_*` tools in ToolSearch

- **Cause:** two Firebase servers load. The plugin's server has no
  Crashlytics tools; the `.mcp.json` server (`mcp__firebase__*`) does, and
  needs a session restart to pick up `.mcp.json` changes.
- **Fix:** search `+firebase crashlytics`; if still missing, restart the
  session.

### Verifying a push-sending Cloud Function on the local emulators

- **Seen:** pro-iq#139, 2026-12-02.
- **Cause:** there's no FCM emulator, so `admin.messaging()` in the
  functions emulator calls production FCM.
- **Fix:** don't import saved emulator data (it may hold real tokens). Seed
  fake tokens from a script run with `firebase emulators:exec --only
  functions,firestore`, and point `GOOGLE_APPLICATION_CREDENTIALS` at a
  throwaway service account JSON (key from `openssl genrsa`) so no send can
  succeed. Check the logs and `notificationCount`. Failed sends remove
  tokens only for dead-token errors. Delivery stays unverified.
- **Watch:** without `firebase.json` in a worktree, the functions emulator
  logs "codebase source must be specified" but `emulators:exec` still
  exits 0. Check that the log shows the function running.

### Testing a disabled account or a changed password on the auth emulator

- **Seen:** pro-iq, 2026-12-25.
- **Disabled account:** the app stays signed in until its saved ID token
  expires (up to an hour). Move the device's clock 2 hours ahead to force
  the refresh, then set it back.
- **Changed password:** the auth emulator doesn't end existing sessions, so
  "session expired" can't be tested locally.
- **Android shows the generic sign-in error instead of `user-disabled`:**
  firebase_auth 6.7.1's `getIdToken` wraps the exception (`Tasks.await`), and
  the plugin only reads the code from a direct `FirebaseAuthException`, so
  Dart gets `unknown`. It's the plugin, not the test setup.

### Functions emulator asks for secrets on start

- **Fix:** put fake values in `functions/.secret.local` (gitignored), and
  delete it afterwards.

### `firebase deploy --only functions`: "Could not get operation details for operation … The service has encountered an internal error"

- **Seen:** pro-iq, `sendPasswordResetEmail`, 2026-12-03.
- **Cause:** a transient Cloud Run error on one function. The others deploy
  fine, and the CLI then reports "Deploys failed. Skipping deletes."
- **Fix:** redeploy only the failed one:
  `firebase deploy --only functions:<name> --project pro-iq`.

### Redeploying functions to running emulators

- **Seen:** pro-iq#140, 2026-12-03.
- **Fix:** don't restart the emulators: a restart without `--export-on-exit`
  drops the test data. After checking out the branch, run `npm run build` in
  `functions/`. The functions emulator reloads the build (the log prints a
  new `Loaded functions definitions`). Grep `functions/lib/index.js` for a
  string the branch adds to confirm.
- **Watch:** with emulator data imported from `emulator-data/`, users' FCM
  tokens may be real. Sends go to production FCM using the Mac's gcloud
  application-default credentials, so they can reach real devices.

## Crashlytics

### `crashlytics_get_report` 404s for an app that's registered in Firebase

- **Cause:** besides the wrong-platform case below, an app (e.g. a
  white-label brand's Android/iOS app sharing a project) can be registered
  in Firebase without the Crashlytics SDK ever being integrated.
- **Fix:** report "No Crashlytics data for this app; Crashlytics may not be
  integrated yet". Don't report it as zero issues.
- **Related:** `crashlytics-triage` → summary.md → SM-7.

### `topIssues` doesn't list muted or closed issues that have events

- **Seen:** tapd Android, 2026-12-03. Closed issues `17ba69fb…` and
  `47127b34…` had events on 3.0.4, but `topIssues` filtered to that version
  returned no results.
- **Fix:** query each one with `topVersions` and `filter.issueId`. To see
  whether anything is hidden, call `topVersions` without an `issueId`: its
  totals include muted and closed issues, so the per-issue counts should add
  up to them.
- **Related:** `crashlytics-triage` → update-me.md → UM-4b.

### `crashlytics_batch_get_events` output saved to a file instead of inline

- **Symptom:** a batch of ~20+ mobile events exceeds the inline output
  limit and is saved under `tool-results/mcp-firebase-crashlytics_batch_get_events-*.txt`.
- **Fix:** parse the file with a Python script rather than reading it in
  chunks: split records on `\n(?=- name: \|)` and read block scalars.
  Fields to extract are in `crashlytics-triage` → summary.md → SM-4.

### `crashlytics_get_issue`: `HTTP Error: 404, Requested entity was not found`

- **Cause:** the issue belongs to the app's other platform; issue IDs are
  per `appId` (e.g. an Android issue looked up with the iOS `appId`).
- **Fix:** retry with the other platform's `appId` from the
  `crashlytics-triage` project table.

### `crashlytics_get_report`: `Timeout reached making request`

- **Cause:** a slow Crashlytics API response, usually for a large window.
- **Fix:** retry that one call once; the other calls in the batch are
  unaffected. If it times out again, shorten the window or lower
  `pageSize` and say so in the report.

### `crashlytics_list_events` / `crashlytics_get_issue`: "An Internal error has occurred"

- **Seen:** tapd iOS (`191da136`), crashlytics-triage, 2026-11-26. It
  failed every time for the same issue, with and without filters, while
  `crashlytics_get_report` worked.
- **Fix:** retry once. If it fails again, use `crashlytics_get_report`
  with an `issueId` filter: `topAppleDevices` / `topAndroidDevices` and
  `topOperatingSystems` give device and OS. Take the message and stack
  from the `topIssues` row (`title`/`subtitle`) or an earlier
  `crashlytics_batch_get_events` result. Say in the report that sample
  events were unavailable.

### `crashlytics_list_events`: "Must specify 'filter.issueId' or 'filter.issueVariantId' parameters."

- **Seen:** tapd Android and iOS, crashlytics-triage and an RC sound
  investigation, 2026-12-03 and 2026-12-06.
- **Newer wording (2026-12-25):** `Must specify 'filter.issueId' parameter
  (required even when 'filter.issueVariantId' is set…`. A variant ID alone
  is no longer enough.
- **Cause:** `crashlytics_list_events` can't list events app-wide; it only
  lists one issue's events.
- **Fix:** get the issue IDs first from `crashlytics_get_report`
  (`topIssues`), then call `crashlytics_list_events` with
  `filter.issueId` for each issue you need samples from.

### `crashlytics_get_report` interval error: "must be less than 90 days in the past"

- **Fix:** use a start time ~85 days back, not exactly 90.

### Reading the Crashlytics reports guide

- **Symptom:** `crashlytics_get_report`'s description points to a
  `firebase_read_resources` tool the `.mcp.json` server doesn't expose.
- **Fix:** `ReadMcpResourceTool` with `server: "firebase"` and
  `uri: "firebase://guides/crashlytics/reports"`.

### SKAN `SKANErrorDomain error 10` non-fatals

- **Symptom:** `SKAdNetwork.updatePostbackConversionValue` fails with
  `SKANErrorDomain error 10` (`SKANErrorUnknown`) on every launch of
  affected devices (Crashlytics `e65da98e…`).
- **Seen:** anglers-log and activity-log iOS, 2026-11-19. Only iOS 15.8,
  16.7, iPadOS 17.7, iOS 17.1.
- **Cause:** an old-OS quirk the app can't fix.
- **Fix:** adair-flutter-lib#24 logs code 10 with `_log.w` (matched through
  the native error's `details` `{domain, code}`). If it regresses, check
  the app's lib bump first.
- **Related:** memory `project_skan_error_10_testflight.md`.

## Cloud Functions

### "Mailjet send failures" alert from `sendmonthlycostreport`, but the report arrived

- **Symptom:** the Cloud Monitoring alert "Mailjet send failures" fires
  for `sendmonthlycostreport`. The function's only ERROR is the
  `run.googleapis.com/requests` 504 "The request has been terminated
  because it has reached the maximum request timeout". There is no
  ECONNRESET, and `Sent cost report for …` is logged about 10s later.
- **Seen:** pro-iq, 2026-12-03 (first scheduled run, cold start).
- **Cause:** `sendMonthlyCostReport` sets no `timeoutSeconds`, so it uses
  the 60s default. A cold start plus BigQuery, a per-tenant Storage
  `getFiles`, and the Mailjet send took about 70s. Cloud Run 504s the
  scheduler request, but the instance keeps running and sends the email.
  Scheduled functions don't retry by default, so no duplicate is sent. The
  alert matches any ERROR on the revision, including this 504.
- **Fix:** none applied (user's call, 2026-12-03). If it recurs or the
  report stops arriving, add `timeoutSeconds: 300` to the `onSchedule`
  options in `pro-iq/functions/src/cost-report.ts`. Diagnose with
  `gcloud logging read 'resource.labels.service_name="sendmonthlycostreport" AND logName:"requests"' --project pro-iq --format 'value(timestamp,httpRequest.latency,httpRequest.status)'`.
- **Related:** Pro-IQ-Inc/pro-iq#125 (the real ECONNRESET case).
