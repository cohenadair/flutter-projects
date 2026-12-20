---
name: github-releases
description: >
  Creates or amends coordinated GitHub releases for a Flutter sub-project and its
  associated adair-flutter-lib release. Use when the user says things like
  "create a release", "publish vX.Y.Z", "cut a new release", "amend a release",
  "update a release", or "fix a release tag". Also tags server-only
  (Cloud Functions) releases, e.g. "tag the server release" or "release
  the functions".
---

# GitHub Releases Skill

This skill manages a pair of GitHub releases: one on the sub-project repo and
one on `adair-flutter-lib`, both tagged at their respective target commits.

---

## Terminology

| Term | Meaning |
|---|---|
| **sub-project** | The Flutter app being released (e.g. `anglers-log`, `pro-iq`) |
| **`{version}`** | The release version number, e.g. `2.7.13` |
| **sub-project dir** | Local path, e.g. `/Users/cohen/Documents/flutter-projects/anglers-log` |
| **lib dir** | `/Users/cohen/Documents/flutter-projects/adair-flutter-lib` |

---

## Step 0 — Determine mode

Ask the user whether they want to:
- **Create** a new release (proceed to the [Create a New Release](#create-a-new-release) steps), or
- **Amend** an existing release (skip to the [Amend an Existing Release](#amend-an-existing-release) steps), or
- **Server** release: Cloud Functions deployed without an app release (skip to [Server-Only Release](#server-only-release)).

---

## Create a New Release

### Step 1 — Confirm the version number

Ask the user for `{version}` if not already provided. Check the sub-project's
`pubspec.yaml` to verify the version matches the build that was committed.
A release build leaves its version bump uncommitted; if it is, ask to commit
and push it first, so the tag includes it.

---

### Step 2 — Determine tag names

| Repo | Tag format | Example |
|---|---|---|
| sub-project | `v{version}` | `v2.7.13` |
| adair-flutter-lib | `{project-slug}-v{version}` | `anglers-log-v2.7.13` |

The `{project-slug}` is the kebab-case project name (e.g. `anglers-log`,
`pro-iq`).

**Repo owner is per-project, not always `cohenadair`.** Check
`git -C <sub-project dir> remote -v` for the actual owner before running any
`gh` command against the sub-project repo — e.g. `pro-iq` lives under
`Pro-IQ-Inc/pro-iq`, not `cohenadair/pro-iq`. `adair-flutter-lib` itself is
always under `cohenadair`. `{owner}` below is that owner. With the wrong
owner, `gh release create` fails with a misleading `"workflow" scope may be
required` error (see `.claude/troubleshooting/tooling.md`).

---

### Step 3 — Collect commits since last release

**Always run `git fetch origin --tags -q` in both repos before listing tags.**
A stale local tag cache silently omits the most recent release tag, which
causes the previous-release lookup below to skip an entire version and
produce release notes that both duplicate old commits and omit the true
starting point.

Find the previous release tags for each repo:

```bash
# sub-project — find the most recent vX.Y.Z tag
cd <sub-project dir>
git fetch origin --tags -q
git tag --sort=-version:refname | grep '^v' | head -1

# adair-flutter-lib — find the most recent {project-slug}-vX.Y.Z tag
cd <lib dir>
git fetch origin --tags -q
git tag --sort=-version:refname | grep '^{project-slug}-v' | head -1
```

**Cross-check against `pubspec.yaml` history.** A version bump can land in
`pubspec.yaml` without ever being tagged/released (e.g. `{version}` jumped
from `0.2.0` straight to `0.4.0` with no `v0.3.0` release). Before trusting
the tag found above as the true previous release, check whether an
intermediate version was ever set in `pubspec.yaml` and never released:

```bash
git -C <sub-project dir> log --oneline --follow -S"version: " -- pubspec.yaml
```

If an intermediate version bump commit exists with no matching tag, ask the
user whether to backfill a release for it (tag it at that commit, in both
repos) before continuing — otherwise the current release's notes will
silently include commits that were already shipped in the untagged version.

Collect the commit log for each repo since its previous tag:

```bash
# sub-project commits (oldest → newest for the release body)
git -C <sub-project dir> log v{prev-version}..HEAD --oneline --reverse

# lib commits
git -C <lib dir> log {project-slug}-v{prev-version}..HEAD --oneline --reverse
```

> **Tip:** `--oneline` gives `<short-hash> <message>`, which is the exact
> format used in release bodies. `--reverse` puts oldest commits first,
> matching the convention established by prior releases.

---

### Step 4 — Get the Flutter version

```bash
# Don't pipe into `head`: when Flutter prints its update banner, the closed
# pipe crashes it with "Broken pipe, errno = 32".
flutter --version > <scratchpad>/flutter-version.txt 2>&1
grep -m1 '^Flutter ' <scratchpad>/flutter-version.txt
# e.g. Flutter 3.41.6 • channel stable • ...
```

Extract just the version string: `Flutter X.Y.Z`.

---

### Step 5 — Write release notes to temp files

`<scratchpad>` is this session's scratchpad directory, not `/tmp`: fixed
`/tmp` names collide when two sessions write release notes at once.

Write each release body to a temp file to avoid shell-escaping issues, then
pass it via `--notes-file`.

#### adair-flutter-lib notes (`<scratchpad>/lib-release-notes.md`)

```
# Flutter Version
`{X.Y.Z}`

# Changes
* {short-hash} {commit message}
* {short-hash} {commit message}
...
```

#### sub-project notes (`<scratchpad>/project-release-notes.md`)

```
# Flutter Version 
`{X.Y.Z}`

# {Project Display Name} Changes
* {short-hash} {commit message}
* {short-hash} {commit message}
...

# Adair Flutter Lib Changes
See https://github.com/cohenadair/adair-flutter-lib/releases/tag/{project-slug}-v{version}
```

The `{Project Display Name}` is the human-readable name (e.g. `Anglers' Log`,
`Pro-IQ`). The "Adair Flutter Lib Changes" section links to the lib release
created in Step 6 instead of duplicating its commit list — the lib release
already has the full list.

---

### Step 6 — Create the adair-flutter-lib release first

Always create the lib release before the sub-project release, so the lib tag
exists when the sub-project release body references it.

```bash
gh release create {project-slug}-v{version} \
  --repo cohenadair/adair-flutter-lib \
  --title "{Project Display Name} v{version}" \
  --notes-file <scratchpad>/lib-release-notes.md
```

`gh release create` creates a missing tag at the remote default branch's
HEAD. When releasing a build that's already out, pass
`--target <full sha>` (both repos) with the commit it was built from, so
later commits aren't tagged. For the sub-project, that's the build-number
bump commit. The apps depend on the lib by path, so for the lib use the
last `origin/main` commit before that bump's commit date
(`git log --format='%h %cI %s'`).

---

### Step 7 — Create the sub-project release

```bash
gh release create v{version} \
  --repo {owner}/{project-slug} \
  --title "v{version}" \
  --notes-file <scratchpad>/project-release-notes.md
```

---

### Step 8 — Verify

Confirm both releases are live by checking the URLs printed by `gh release
create`, or by running:

```bash
gh release view {project-slug}-v{version} --repo cohenadair/adair-flutter-lib
gh release view v{version} --repo {owner}/{project-slug}
```

---

### Release body reference (Anglers' Log example)

**adair-flutter-lib** (`Anglers' Log v2.7.13`):
```
# Flutter Version
`3.41.6`

# Changes
* 01f3427 cohenadair/anglers-log#1099: Remove unnecessary Android paths in requestPhotosPermission
* 0b1763a Add new run_tests.sh script
...
```

**anglers-log** (`v2.7.13`):
```
# Flutter Version
`3.41.6`

# Anglers' Log Changes
* 988316b7 Update changelog and build version
* d7e0039b #1099: Use Android file picker instead of custom picker
...

# Adair Flutter Lib Changes
See https://github.com/cohenadair/adair-flutter-lib/releases/tag/anglers-log-v2.7.13
```

---

## Server-Only Release

For Cloud Functions changes deployed to production without an app release
(pro-iq only so far). App versions aren't bumped, and adair-flutter-lib isn't
released.

1. **Version:** `functions/package.json` (and the root of
   `package-lock.json`, both places) holds `"version": "X.Y.Z+YYYYMMDDNN"`,
   e.g. `1.0.0+2026120301`. Bump `X.Y.Z` as semver and set the build part to
   today's date plus a two-digit counter. Edit the files directly:
   `npm version` drops the `+build` part.
2. **Commit** `Set functions version to {version}` and push it to `main`.
3. **Notes:** `# Node.js Version` (the `engines.node` value) and
   `# Functions Changes`, from the previous release tag of either kind
   (`v*` or `functions-v*`, whichever is newer) to the version commit:
   `git log <prev-tag>..<sha> --oneline --reverse -- functions`.
4. **Release:** `gh release create functions-v{version} --repo {owner}/{project-slug}
   --target <full sha> --title functions-v{version} --notes-file <file>
   --latest=false`, so the app release stays Latest. The URL shows `+` as
   `%2B`. Verify with `gh release list`.

First one: `functions-v1.0.0+2026120301` (pro-iq #139, 2026-12-03).

---

## Amend an Existing Release

Use this mode when a fix is made after a release was already cut (e.g. during
submission review or release testing). It force-moves both tags to a new commit
and regenerates the release notes to cover the updated commit range.

### Step A1 — Confirm the version to amend

Ask the user for `{version}` if not already provided. Run
`git fetch origin --tags -q` in both repos first (stale local tags can hide
the release you're trying to amend), then verify both tags already exist:

```bash
git -C <sub-project dir> fetch origin --tags -q
git -C <sub-project dir> tag -l "v{version}"
git -C <lib dir> fetch origin --tags -q
git -C <lib dir> tag -l "{project-slug}-v{version}"
```

Abort with a clear message if either tag is missing (use Create mode instead).

---

### Step A2 — Determine target commits

Ask the user for a specific commit SHA for each repo, or default to HEAD of
each. Confirm before proceeding — force-pushing tags is not easily reversible.

```bash
# Defaults if not specified by the user
git -C <sub-project dir> rev-parse HEAD
git -C <lib dir> rev-parse HEAD
```

---

### Step A3 — Capture current tag positions

Record where each tag currently points before overwriting it. Show these to the
user so they can verify which commits are being added by the amend.

```bash
git -C <sub-project dir> rev-list -n 1 v{version}
git -C <lib dir> rev-list -n 1 {project-slug}-v{version}
```

Also show the new commits being added (old tag → target commit):

```bash
git -C <sub-project dir> log {old-tag-sha}..{target-commit} --oneline --reverse
git -C <lib dir> log {old-lib-tag-sha}..{target-commit-lib} --oneline --reverse
```

---

### Step A4 — Collect full commit range for updated notes

Regenerate notes from scratch (prev release → target commit) so the release
body is complete and consistent with the Create format. Use `sed -n '2p'` to
skip the current `v{version}` tag and find the one before it.

```bash
# Find previous tags
git -C <sub-project dir> tag --sort=-version:refname | grep '^v' | sed -n '2p'
git -C <lib dir> tag --sort=-version:refname | grep '^{project-slug}-v' | sed -n '2p'

# Commit logs (prev release → target commit, oldest → newest)
git -C <sub-project dir> log v{prev-version}..{target-commit} --oneline --reverse
git -C <lib dir> log {project-slug}-v{prev-version}..{target-commit-lib} --oneline --reverse
```

---

### Step A5 — Force-update tags and push

```bash
# sub-project
git -C <sub-project dir> tag -f v{version} {target-commit}
git -C <sub-project dir> push origin v{version} --force

# adair-flutter-lib
git -C <lib dir> tag -f {project-slug}-v{version} {target-commit-lib}
git -C <lib dir> push origin {project-slug}-v{version} --force
```

---

### Step A6 — Write updated release notes and edit both GitHub releases

Write notes using the same format as Steps 5–7 of Create (covering the full
commit range from the previous release to the target commit), then update the
existing GitHub releases:

```bash
# Write updated notes to temp files
# <scratchpad>/lib-release-notes.md   (same format as Create Step 5)
# <scratchpad>/project-release-notes.md

gh release edit {project-slug}-v{version} \
  --repo cohenadair/adair-flutter-lib \
  --notes-file <scratchpad>/lib-release-notes.md

gh release edit v{version} \
  --repo {owner}/{project-slug} \
  --notes-file <scratchpad>/project-release-notes.md
```

---

### Step A7 — Verify

Confirm both tags now point to the target commits and the release notes are
updated:

```bash
gh release view {project-slug}-v{version} --repo cohenadair/adair-flutter-lib
gh release view v{version} --repo {owner}/{project-slug}
```
