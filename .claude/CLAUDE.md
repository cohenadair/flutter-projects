# Collaboration preferences

- **Before making any code change**, briefly list any possibly unintended side-effects (other
  features, pages, or tests that may be affected). Do this even when the change is explicitly
  requested. Keep the warning concise — bullet points are fine.
- **PR titles start with the issue they fix**, as `#<n>: ` (e.g. `#921: Add
  setting to copy catches at the current date and time`). Use the issue the
  PR closes (`Fixes #n` / `Closes #n`). A PR with no linked GitHub issue
  (e.g. a Crashlytics-only fix) keeps a plain title.

---

# Git

- **Never unstage files, even temporarily.** Staging tracks what the user has
  reviewed, and `git stash` / `git stash pop` flattens it. To compare or
  isolate a change, copy the files to the scratchpad and restore them, or use
  `git diff` / `git show`. If only a stash would work, ask first.
- **Never stage or commit submodule pointer updates in this parent repo**,
  even when asked to commit the working tree changes. Stage other files by
  path, leave the pointers modified, and say so; the user bumps them.
- **`cd <repo> &&` before every repo-specific git command** in a multi-repo
  Bash call, and put destructive multi-repo operations in separate calls. A
  missing `cd` once deleted a tag on the wrong remote.
- **Squash merges keep only the title:**
  `gh pr merge <n> --squash --delete-branch --body ""`. Afterwards, check
  that `git log -1 --format=%b <merge-sha>` is empty.
- **Delete a PR's branch right after merging it**, remote and local. Never
  delete the default branch or `pr-media` (it holds PR evidence images).

---

# Devices, builds & running sessions

- **Never kill the user's own `flutter run` / dart sessions**, even when they
  block a `flutter clean` or build. Ask the user to stop them.
- **Run at most one iOS simulator or Android emulator at a time.** Reuse a
  booted one of the right platform; shut down any others without asking, and
  confirm they're gone before booting. The exception is a device running the
  user's own `flutter run`: ask. Mention any device you shut down.
- **Never create simulators or AVDs; use the existing ones** (Android:
  `Pixel_9_Pro`; the `Screenshots_*` AVDs belong to the capture tool). Wiping
  the app under test's data is fine. Don't erase a whole device or edit an
  AVD's `config.ini`, except: if the emulator is too full to install a build
  (`INSTALL_FAILED_INSUFFICIENT_STORAGE`), boot it with `-wipe-data` without
  asking. If no device fits, say it couldn't be tested.
- **Never suggest CocoaPods** (`Podfile`, `pod install`, podspec flags).
  Every project uses Swift Package Manager. Answer native dependency
  questions from `Package.resolved` under
  `ios/Runner.xcworkspace/xcshareddata/swiftpm/`.
- **Never run `next build` where `next dev` is running** (e.g.
  `screenshots/studio`); it corrupts the shared `.next/`. Use
  `npx tsc --noEmit`.

---

# Flutter code

- **Before writing, editing, reviewing, or testing any Dart code — even a
  one-line fix — load the `flutter-conventions` skill.** It holds every
  coding, architecture, Firestore/proto, and test rule for this monorepo.
  Change those rules there, not here.

---

# Troubleshooting & skill upkeep

- **Before debugging** any build, tool, test, device, or API error, search
  `.claude/troubleshooting/` for the exact error text (`grep -rn`). **After
  resolving** anything non-obvious, add or correct an entry there (format in
  its `README.md`). This applies to all work, not only skill runs.
- **At the end of every skill run**, do the `skill-maintenance` skill's
  Retro: fix whatever the run showed was missing, wrong, or stale in the
  skill, `flutter-conventions`, or the troubleshooting reference. Apply the
  changes and commit them without asking (exceptions in that skill's
  Policy), and list them in one `🔧 Skill updates:` line in the final report.
