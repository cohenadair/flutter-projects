# Fix mode

## Step 0 — Scope the run

Ask the user only for what isn't already implied by their request:

1. **Which project(s)?** Defaults to **all four** — `pro-iq`, `anglers-log`,
   `activity-log-ed0d0`, `tapd-game` — run sequentially, not parallel (keeps output
   readable and avoids interleaved branch/PR work). If the user's prompt
   names a specific project (e.g. "check pro-iq crashes"), scope to that one
   project only — don't ask, just narrow the run.
2. **Which issue(s)?** A specific Crashlytics issue ID/URL they already have,
   or "find the top N open issues" (pick N, default 3).
3. **Autonomy level**: fix everything found, opening a PR and closing the
   issue for each automatically per Steps 7–8 (default), or stop after
   root-causing and let the user pick which ones to actually fix.

---

## Step 1 — Look up the target `appId`s

Take each target project's `appId`s from the **Firebase projects covered**
table in [SKILL.md](SKILL.md) and pass them explicitly to every `crashlytics_*` call. Never switch
the active project (see **Never change the Firebase CLI's active project**).

---

## Step 2 — Identify issues to triage

- If the user gave a specific issue ID/URL, skip to Step 3.
- Otherwise call `crashlytics_get_report` to get aggregated crash data
  (event counts, impacted users, and — check the live schema — an app-version
  / release dimension). There is no confirmed "list all issues" tool — if
  `get_report` doesn't surface enough to pick candidates, ask the user to
  paste issue links from the Firebase console rather than guessing at an
  undocumented tool.
- **Ranking order (strict priority, always applied, not just the default):**
  1. **Crashes (fatal) before non-fatals.** Build the candidate list from
     fatal issues only; only consider non-fatals if the user explicitly asks
     for them, or after fatal candidates for every release are exhausted.
  2. **Newest release first.** Determine the most recent release version from
     the app-version dimension in the Crashlytics data itself (not the
     GitHub tag — Crashlytics should reflect what's actually reporting
     crashes in the field). If the report tool doesn't expose a version
     filter directly, pull sample events for candidate issues and check the
     version field on each to group them by release.
  3. **Most frequent first, within a release.** Rank by event count
     (impacted users as tiebreaker) among the fatal issues for that release.
  4. If the newest release doesn't have enough open crash issues to fill N,
     move to the next-most-recent release and continue, still crash-first.
- **Multi-platform projects** (a Firebase project with both an Android and an
  iOS app, e.g. `anglers-log`): apply the full ranking above independently
  per platform/appId — release recency and event counts aren't comparable
  across platforms. Default to top-N *per platform*, not N total, so the
  shortlist surfaces both. Presenting this as "top 3 Android + top 3 iOS = 6
  candidates" and asking the user to confirm scope (all of them / one
  platform / a subset) works well in practice.
- Run **Fix-status cross-reference** in [SKILL.md](SKILL.md) on the
  candidates. Drop any issue with `Fixed — unreleased` or `Fix in open PR`
  from the shortlist, and list it separately with its link, so an issue
  isn't fixed twice. Keep `Shipped in <version> — still occurring` issues
  as candidates, since the shipped fix didn't hold.
- Present the shortlist (issue title, release, event count, impacted users)
  and confirm with the user before deep-diving — avoids burning time
  analyzing issues they don't care about.

---

## Step 3 — Fetch issue detail & stack traces

For each selected issue:

1. `crashlytics_get_issue` — title, state, first/last seen.
2. `crashlytics_list_notes` — check for prior triage notes so work isn't
   duplicated. If a note links to a GitHub issue, fetch its full history
   (`gh issue view <n> --repo <owner>/<repo> --json title,body,state,url,comments`)
   before root-causing — it may contain prior investigation findings (e.g.
   "already tried upgrading the plugin, still crashes on the newer version",
   reproduction steps a human already gathered, or a link to an upstream SDK
   issue) that should directly shape the approach rather than being
   rediscovered from scratch. While you have it open, apply the platform
   label from the **Platform label** section below if it's missing.
3. `crashlytics_list_events` (it requires `filter.issueId`) then
   `crashlytics_batch_get_events` — pull
   (set `intervalEndTime` to now or leave it out: an end at midnight today
   returned `[]` for a fresh issue's same-day events)
   sample events with full stack traces. Grab a few samples if the crash has
   multiple distinct triggering paths, not just one.

---

## Step 4 — Root-cause

- Map the top stack frame(s) in app code (skip framework/SDK frames) to the
  actual file in the repo dir from the projects table in SKILL.md. Dart frames map directly;
  native frames (Kotlin/Swift/Java) live under `android/` or `ios/` in the
  same repo.
- **Stale-issue check first.** If the file no longer exists at that path, or
  the line number lands outside the file / on unrelated code / on a line that
  couldn't plausibly throw what the stack trace describes, the issue predates
  the current codebase. Don't guess at a fix — go straight to the **outdated
  issue** path below and move to the next issue.
- Read the implicated code and enough surrounding context (caller, related
  managers/wrappers) to understand the real bug, not just the crash site.
- Per this repo's conventions: check whether the bug lives in a wrapper,
  manager, or widget, and whether shared logic in `adair-flutter-lib` is
  actually at fault even if the crash surfaced in `pro-iq`/`anglers-log`.
- **Classify where the crash actually originates** before deciding what kind
  of fix applies:
  - App code or `adair-flutter-lib` → continue to Step 6 (Fix) as normal.
  - A third-party pub package (stack frame under `package:<name>/...` that
    isn't `adair_flutter_lib` or the app's own package) → go to Step 5
    instead.
  - No app-owned or pub-package call site at all — e.g. a native engine
    bootstrap failure (`Could not find 'libflutter.so'`), an OS-level crash,
    or anything Crashlytics itself attributes to `owner: THIRD_PARTY` in
    obfuscated/native code with no Dart frame involved, especially if it
    spans unrelated devices/manufacturers (or shows up on emulators, where
    it may just reflect an ABI the release build doesn't ship) → there is no
    code fix available. Don't guess at one — go to the **no app-fixable
    resolution** path below.
  - **Flutter engine** frames only (`FlutterMacOS`, `Flutter`,
    `libflutter.so`, e.g. on the `io.flutter.raster` thread) → find the
    real crash site before deciding anything. Crashlytics names every
    stripped engine frame after the nearest exported symbol (e.g.
    `TraceScopeCMa`), so those names are wrong. For macOS crashes on this
    Mac, the `.ips` report in `~/Library/Logs/DiagnosticReports/` (or
    `Retired/`) gives the frames, often already symbolicated by macOS.
    Otherwise disassemble the shipped framework at the frame offset:
    `lldb --batch -o 'target create --arch arm64 "<FlutterMacOS>"' -o
    'image lookup -v -a 0x<offset>'`. Then search flutter/flutter for the
    top symbol (`gh api -X GET search/issues -f q='repo:flutter/flutter
    <symbol>'`) and check whether the fix PR's merge commit is in
    `stable` (`gh api repos/flutter/flutter/compare/stable...<sha> -q
    .status` returns `behind` or `identical` when it's included).
    - Also check the issue under the same ID in the project's other
      tenant `appId`s. Issue IDs are shared across apps, and the other
      app's history (first-seen version, earlier notes) shows whether the
      crash predates a Flutter upgrade.
    - Never close an engine crash as fixed by a Flutter upgrade just
      because one repro attempt didn't crash. On 2026-11-23 this skill
      closed `2667f4bf` that way, and it recurred on 1.4.0 the next day:
      the crash was intermittent, and the fix was only on `master`. Close
      it only when the fix commit is in the Flutter version the build
      uses.
    - If the fix isn't released yet, there's no PR. Note the upstream
      issue and fix PR on the Crashlytics issue, leave it open, and ask
      the user whether to wait for the release or ship a workaround.
- State the root-cause hypothesis and the planned fix to the user before
  writing code if the issue is ambiguous, spans multiple files, or touches
  Firestore/data-model concerns. For a clear, small, local bug, proceed
  directly and explain the reasoning in the PR description instead.

### Outdated issue (pre-authorized, automatic — no PR)

Skip the fix/PR flow entirely. Same pre-authorization basis as Steps 7–8
(2026-08-15): Crashlytics-only mutation, no code change, no branch.

1. `crashlytics_create_note` on the issue with the text `Code is outdated.`
2. `crashlytics_update_issue` to close/resolve it.
3. Record it in the checkpoint's `ignoredIssues` as `closed` (see
   **Checkpoint bookkeeping after acting on issues**).
4. Report the issue ID in the running checklist as "closed — outdated" and
   move to the next issue.

### No app-fixable resolution (ask the user — not pre-authorized)

Reached when Step 4 classified the crash as having no app-owned or
pub-package call site to fix. Unlike the outdated-issue path, this is **not**
pre-authorized to auto-resolve: closing it as "outdated" would be factually
wrong (the code isn't stale, it's just not the cause), and silently leaving
it open contradicts the "fix everything automatically" autonomy level the
user may have chosen in Step 0. Explain the root-cause finding (what the
crash actually is, why no code change addresses it, and any device/version
pattern found) and ask the user how to resolve the Crashlytics issue itself:
mute it, leave it open with an explanatory note, close it with no note, or
leave it untouched. Apply whatever they pick, then move to the next issue —
there is no PR for this path.

---

## Step 5 — Third-party library crashes

Only reached when Step 4 classified the crash as originating in a pub
package, not app code or `adair-flutter-lib`.

1. Check the package's current constraint in the relevant `pubspec.yaml` and
   its resolved version in `pubspec.lock`.
2. Research whether the crash is already fixed in a newer version — check the
   package's CHANGELOG on pub.dev and, if available, its GitHub issues/commits
   for the specific exception/symptom from the stack trace.
3. **If a newer version fixes it**: check whether the existing constraint
   already permits it (`flutter pub outdated` shows the resolvable version
   even when the lockfile is stale) — often `flutter pub upgrade <package>`
   is enough with no `pubspec.yaml` edit at all. Then treat this as the fix
   and verify thoroughly before the PR:
   - Run the **full** `flutter test` suite, not just tests that obviously
     touch the package. A version bump can change generated interfaces
     (nullable return types, new optional parameters) in ways the changelog
     doesn't fully call out, breaking compilation or mocks elsewhere.
   - If compile errors point into `mocks.mocks.dart`, regenerate mocks
     (`gen_mocks.sh` / `dart run build_runner build`) — see `flutter-conventions`
     → [tests.md](../flutter-conventions/tests.md) for the exact command per repo. Never hand-edit
     the generated file.
   - If the package has an iOS component, run `flutter build ios --debug
     --no-codesign` so Swift Package Manager re-resolves the new native
     version, then check `git diff` on
     `ios/Runner.xcworkspace/xcshareddata/swiftpm/Package.resolved` (SPM's
     lockfile — it's tracked, so commit it if it changed); otherwise the fix
     won't actually apply to iOS builds.
4. **If it isn't fixed upstream**: add a reasonable defensive guard at the
   call site so the exception can't crash the app — e.g. wrap the call in
   `try`/`catch` following this repo's error-handling convention (log via
   `_log.e(e, reason: "...")`, never an empty `catch`), or add a null/bounds
   check if the crash is a predictable misuse pattern. Don't swallow the
   error silently — log it and fall back to sensible default behavior.
   - If the call site is a **wrapper** (per `flutter-conventions` →
     Wrappers vs. managers), the guard usually reads best as a
     shared private helper the wrapper's other methods route through, not a
     one-off `try`/`catch` at a single call site — see whether the same
     underlying SDK constraint could plausibly hit other methods on that
     wrapper too. Per the "no tests for wrappers" testing convention, don't
     add a dedicated test file for the wrapper itself — Step 6's
     test-writing requirement is satisfied by confirming the existing
     call-site tests (which mock the wrapper) still pass unmodified, proving
     the public API surface didn't change.
   - If that wrapper lives in `adair-flutter-lib` rather than the reporting
     app, see the "Firebase projects covered" section in SKILL.md — the fix,
     branch, and PR belong in the `adair-flutter-lib` repo.
5. Either way, the PR description (Step 7) must include: the package name and
   versions (before/after if bumped), a link to the changelog/issue found (or
   a note that none was found), and — for the defensive-guard path — why a
   library-side fix wasn't available and what the guard does.

---

## Step 6 — Fix

### Set up an isolated worktree

Every issue's fix happens in its own temporary `git worktree`, never directly
on whatever branch happens to be checked out in the main repo clone. This
keeps sequential fixes within a run from bleeding into each other and
guarantees each PR's diff is exactly that issue's fix.

1. **Determine the default branch** (if not already known for this repo this
   run): `gh repo view <owner>/<repo> --json defaultBranchRef -q
   .defaultBranchRef.name`. Every repo in this
   monorepo uses `main`. Reuse this value in Step 7 instead of looking it up again.
2. **Determine the base branch/ref for the worktree:**
   - **Default:** the repo's default branch at its current remote tip. Fetch
     first so the worktree starts from the true tip —
     `git -C <repo-dir> fetch origin <default-branch>` — then base off
     `origin/<default-branch>`.
   - **Exception — related fixes within the same run.** If an *earlier* issue
     fixed in this run (same repo) touched code that this issue's fix will
     also touch or directly depend on (same file, same
     widget/manager/wrapper, or one fix would conflict with or build on the
     other), base this worktree on that earlier issue's branch instead.
     Otherwise — different issue, different code — always branch fresh from
     `origin/<default-branch>`, even if both issues are in the same repo or
     same run. Note the stacking explicitly in this issue's PR description
     (Step 7): it depends on the earlier PR merging first, or will need
     retargeting once that happens.
3. **Create the worktree** in a sibling directory next to the repo (not
   inside it, so it's outside the repo's own `.gitignore`/tooling scans):
   ```bash
   git -C <repo-dir> worktree add ../<repo-name>-crashlytics-<short-id> \
     -b crashlytics-<short-id> <base>
   ```
   `<base>` is `origin/<default-branch>` or the earlier issue's branch name,
   per the exception above.
   Gitignored config (`assets/sensitive.properties`, `firebase.json`,
   Firebase options, plists, pro-iq's `dart-defines/`) isn't in the new
   worktree. Copy it from the main checkout before the first test or build;
   without `sensitive.properties`, even `flutter test` fails with `Failed to
   build asset bundle` (list in
   `.claude/troubleshooting/ios-xcode-spm.md` → Worktrees).
   Run `flutter pub get` in it before the first `dart format`, or the
   formatter reformats dozens of unrelated files (see
   `.claude/troubleshooting/flutter-dart.md` → Formatting).
4. **Do all remaining work for this issue in that worktree directory** — the
   rest of Step 6's fix, Step 7's commit/push/`gh pr create`. Run test
   commands (`flutter test`, `dart format`, `gen_mocks.sh`)
   scoped to the worktree path, not the original repo dir.
5. **Remove the worktree once the PR is open** — see the cleanup step at the
   end of Step 7. This deletes only the local checkout; the branch itself
   stays on the remote (already pushed) and continues to back the open PR.
   Never pass `--force` to `worktree remove` over uncommitted changes — if
   removal is blocked, check what's uncommitted before forcing anything.

### Write the fix

- Load `flutter-conventions` before writing the fix, and
  `flutter-coding-standards` for widget- or logic-shaped fixes.
- Before editing, write the changing area's missing tests against the
  unchanged code: `flutter-conventions` → tests.md → **Cover existing
  behavior before changing it**. For a library upgrade (Step 5), the area is
  the call sites that use the package.
- Add or extend a test that reproduces the crash scenario so it can't
  regress — see the `flutter-test` skill for conventions (`flutter-conventions` → tests.md; flat `test()`
  list, one test per branch, `StubbedManagers`, etc.).
- **Verify the test is a faithful reproduction, not a false positive**,
  especially for widget tests exercising framework-internal state (Navigator
  stacks, timers, animations) rather than a simple app-code branch. Before
  finalizing: temporarily revert the fix using `Edit` (never `git stash` —
  this repo's standing guidance is to never use git stash for debugging
  isolation, since it disturbs the working tree/staging area) and confirm
  the new test fails with the *same* exception type/message/stack signature
  as the Crashlytics report — not a different, unrelated failure. Then
  reapply the fix and confirm it passes. A test that "passes" without ever
  having been run red proves nothing; one that fails for the wrong reason
  means the reproduction doesn't actually exercise the crashing path.
- Run the affected tests (and `dart format`) before proposing a PR — use the
  `run-flutter-tests` skill or a targeted `flutter test` run scoped to the
  changed files.
- **When asked to downgrade an issue's log level**, check whether the log line
  is shared, and downgrade only the failure in that issue (e.g. HTTP
  502/503/504, not every non-200). Real errors, such as a rejected API key,
  must still reach Crashlytics (user, 2026-12-26).
- List possible side effects of the fix (per the collaboration preference in
  `CLAUDE.md`) before moving to the PR step.

---

## Platform label (`ios` / `android`)

Every PR opened in Step 7, and any pre-existing GitHub issue linked from a
Crashlytics note (Step 3), must carry the label matching the crash's
platform.

1. **Determine the platform** from the `appId` you already fetched for the
   issue — the same string used to build the Crashlytics link in the final
   report. It's a colon-delimited string like
   `1:1018039459325:android:f4b10d819dbf3934` or `1:...:ios:...`; the
   `android`/`ios` segment is the platform. No extra API call needed.
2. **Ensure the label exists** in the target repo before using it — both
   `gh pr create --label` and `gh issue edit --add-label` fail if the label
   isn't already defined. Check once per repo (not per issue):
   ```bash
   gh label list --repo <owner>/<repo> --search ios
   gh label list --repo <owner>/<repo> --search android
   ```
   Create whichever is missing:
   ```bash
   gh label create ios --repo <owner>/<repo> --color 000000 --description "iOS-specific"
   gh label create android --repo <owner>/<repo> --color A4C639 --description "Android-specific"
   ```
3. **Apply it**:
   - PR (Step 7): pass `--label ios` or `--label android` to `gh pr create`.
   - Pre-existing linked issue (Step 3): if it doesn't already carry the
     platform label, add it with
     `gh issue edit <n> --repo <owner>/<repo> --add-label ios`/`android`.

---

## Step 7 — Open the GitHub PR (pre-authorized, scoped to this skill)

**Override, specific to `crashlytics-triage` fix branches only:** committing,
pushing to a non-`main` branch, and running `gh pr create` proceed
without asking for per-PR confirmation. The user pre-authorized this
explicitly (2026-08-15) because it's narrow: crash fixes only, never touching
`main` directly.

This override does **not** relax anything else. Regardless of skill, always:
- Never push to `main` — branch name must not be it.
- Never force-push.
- Never merge the PR — opening it is as far as this skill goes.
- Never skip hooks (`--no-verify`) or bypass signing.

Branch naming: **`crashlytics-<short-issue-id>`** (prefix is `crashlytics-`,
not `fix/crashlytics-`) — already created as part of the worktree in Step 6.
Commit and push from **within that issue's worktree directory**, not the
original repo dir (`Pro-IQ-Inc/pro-iq` is an SSH remote — confirm
`gh auth status` covers it before relying on `gh pr create` there). Pass
`--base <default-branch>` to `gh pr create` using the default branch name
already determined in Step 6 — don't look it up again, and don't guess.
Also pass `--label ios` or `--label android` per the **Platform label**
section above.

**Cleanup — once the PR is created:** remove this issue's worktree before
moving on:
```bash
git -C <repo-dir> worktree remove ../<repo-name>-crashlytics-<short-id>
```
The branch stays on the remote (already pushed) and continues to back the
open PR — only the local worktree checkout is removed. Do this before
continuing to Step 8; Step 8's Crashlytics calls don't need repo file access.

PR description must include, in addition to the usual Summary + Test plan:
- **Why the crash happens** — the actual root cause from Step 4/5 (e.g. "X
  is called before Y is initialized because Z"), not just a restatement of
  the exception/stack trace. This is separate from the reproduction steps
  below — one explains the trigger, the other explains the mechanism.
- **Reproduction steps for the crash**, derived from the stack trace and
  sample events (user action sequence, input state, or conditions that
  trigger it) — if the events don't give enough to reconstruct concrete
  steps, say so explicitly rather than inventing plausible-sounding ones.
- The Crashlytics issue reference.
- For third-party crashes (Step 5): package name/versions, the
  changelog/issue link found (or that none was found), and — for the
  defensive-guard path — why no library fix was available and what the guard
  does.

Once the PR is open, immediately continue to Step 8 — don't stop and wait
here.

---

## Step 8 — Close the loop (pre-authorized, automatic on PR open)

As soon as a PR from Step 7 is open, without asking:

1. `crashlytics_create_note` on the issue with a note containing the PR URL.
2. `crashlytics_update_issue` to close/resolve the issue.

This happens at **PR-open time**, not at merge time — the user wants the
Crashlytics issue closed as soon as the fix is up for review, not later. Same
pre-authorization basis as Step 7 (2026-08-15): narrow, specific to this
skill's own crash-fix issues, doesn't extend to any other Crashlytics issue
mutation outside this flow.

Then remove the issue from the checkpoint's `ignoredIssues`, if present
(see **Checkpoint bookkeeping after acting on issues** in SKILL.md).

After both calls, report the issue ID + PR URL pair so the user has a record,
even though nothing here required their approval first.

---

## Running across projects

Default scope is **all four projects**, one at a time — repeat Steps 1–8 per
project sequentially. If the user's prompt named a single project (Step 0),
run Steps 1–8 for that one project only.

When fixing multiple issues in the same repo during a run, keep a running
note of which files each issue's branch touched (from its `git diff`) — Step
6's worktree-base exception needs this to decide whether the next issue's
fix is related enough to stack on an earlier branch, versus branching fresh
from the default branch as usual.

---

## Final report

Always end the run — single-project or all-projects — with a markdown table,
one row per Crashlytics issue touched (not per PR; the outdated-issue path
has no PR):

| Issue | Platform | Resolution | Crashlytics | PR |
|---|---|---|---|---|
| `<issue title, short>` | `ios` / `android` | Fixed — library upgraded to `x.y.z` / Fixed — defensive guard added / Fixed — app code / Closed — outdated / Muted (or left open / closed, per user choice) — no app-fixable resolution / Root-caused, not fixed (user opted out) | [Open](<console-url>) | [#123](<pr-url>) or `—` |

- **Platform**: from the same `appId` segment used for the Crashlytics link
  below — matches the label applied per the **Platform label** section. If
  the `gh label create` fallback in that section had to run (label didn't
  already exist in the repo), note that here too.
- **Crashlytics link**: `https://console.firebase.google.com/v1/appid/project/<projectId>/crashlytics/app/<appId>/issues/<issueId>`
  (confirmed format, 2026-08-16 — `appId` is the full Firebase app ID string
  like `1:1018039459325:android:f4b10d819dbf3934`, taken directly from the
  `appId` you already used to fetch the issue, not `platform:bundleId`).
- **PR link**: the URL `gh pr create` returns. Use `—` for outdated-issue and
  no-app-fixable-resolution rows, since those never reach Step 7.
- **Resolution** should be specific enough to skim: which of the Step 4/5/8
  outcomes applied, not just "fixed".
- If a fix might also resolve **other** Crashlytics issues referenced in the
  same linked GitHub issue thread but outside this run's scope, say so in the
  closing note (Step 8) and in the final report row — gives the user a
  pointer to verify later without expanding this run's scope now.
- Post this table once at the end of each project's run, then a single
  combined table at the very end when running the default all-projects
  scope, so the user gets both per-project detail and one final overview.
