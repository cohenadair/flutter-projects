---
name: run-flutter-tests
description: >
  Runs dart format and flutter test across the user's own Flutter submodules
  in this repo (adair-flutter-lib, anglers-log, activity-log, tapd; pro-iq
  only when the user names it). Use
  when the user says "run all tests", "run flutter tests", "test
  everything", "run all flutter tests", or similar.
---

# Run Flutter Tests Skill

Run `dart format lib test && flutter test` in the four Flutter roots below **in
parallel** (single message, one Bash call each). Paths are relative
to the monorepo root (the checkout holding this `.claude/`, which may be a
worktree):

| Submodule | Working directory |
|-----------|------------------|
| `adair-flutter-lib` | `adair-flutter-lib` |
| `anglers-log/mobile` | `anglers-log/mobile` |
| `activity-log/mobile` | `activity-log/mobile` |
| `tapd/mobile` | `tapd/mobile` |

Leave out `pro-iq` (working directory `pro-iq`) unless the user names it:
it's a freelance app developed separately from the user's own projects
(user, 2026-12-27).

Command for each:

```bash
cd <monorepo root>/<working-directory> && dart format lib test 2>&1 | tail -3 && flutter test 2>&1 | tail -5
```

After they all complete, output a summary table:

| Project | Tests Run | Passed | Failed |
|---------|-----------|--------|--------|
| `adair-flutter-lib` | N | N | N |
| `anglers-log/mobile` | N | N | N |
| `activity-log/mobile` | N | N | N |
| `tapd/mobile` | N | N | N |
| **Total** | **N** | **N** | **N** |

Parse the test count from the final `flutter test` output line (e.g.
`+173: All tests passed!` → 173 passed, 0 failed; `+170 -3: ...` → 170
passed, 3 failed).

If any submodule has failures, list the failing test names below the table.

If a run fails with mockito errors (`MissingStubError`, "Cannot call `when`
within a stub response"), check `.claude/troubleshooting/flutter-dart.md` →
Tests & mocks before touching test code.
