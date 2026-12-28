# Tooling: git, shell, Next.js, HTML

## ffmpeg

### `git grep -E` with `\b` or `\s` finds nothing on macOS

- **Symptom:** `git grep -nE '\b(todo|fixme)\b'` exits with no matches,
  although the files contain them. No error is printed.
- **Seen:** anglers-log, activity-log, tapd, 2026-12-22.
- **Cause:** macOS `git grep -E` uses POSIX extended regex, which doesn't
  support these escapes.
- **Fix:** use `git grep -niwE 'todo|fixme'` (`-w` for whole words) and
  `[[:space:]]` for whitespace.

### `do not match the corresponding second input link xfade timebase`

- **Symptom:** `First input link main timebase (1/1000000) do not match the
  corresponding second input link xfade timebase (1/15360)`.
- **Seen:** social posts video, 2026-12-15.
- **Cause:** `xfade` inputs with different timebases (here a `concat` output
  and a plain file).
- **Fix:** end both input chains with `fps=30,settb=AVTB` before `xfade`.

### `high profile doesn't support 4:4:4`

- **Symptom:** `x264 [error]: high profile doesn't support 4:4:4` when
  encoding a video built from PNG stills.
- **Seen:** social posts video, 2026-12-20.
- **Cause:** RGB input makes x264 pick 4:4:4, which `-profile:v high` rejects.
- **Fix:** end the filter chain with `format=yuv420p` (or pass
  `-pix_fmt yuv420p`).

## git

### `flutter pub get` version solving fails in a worktree of an old tag

- **Symptom:** building an older release (e.g. tapd v3.0.5, for an upgrade
  test) fails version solving on `timezone`.
- **Seen:** tapd, 2026-12-07.
- **Cause:** the old app resolves `adair-flutter-lib` to the current
  checkout, which needs newer packages.
- **Fix:** in the worktree only, add `dependency_overrides` for the package
  named in the error (here `timezone: ^0.11.2`).

### `flutter: command not found` from a script run by the Bash tool

- **Symptom:** `build_and_upload_release.sh: line 243: flutter: command not
  found`, reported as `Error: flutter pub get failed`.
- **Seen:** tapd release, 2026-12-07.
- **Cause:** the tool shell's `PATH` lacked the entry `~/.zshrc` adds for
  `~/Documents/sdks/flutter/bin`. Why it wasn't loaded isn't established.
- **Fix:** `export PATH="$PATH:$HOME/Documents/sdks/flutter/bin"` before the
  script. The build number was already bumped, so retry with
  `--skip-version-bump`.

### `gh release create` fails: `"workflow" scope may be required`

- **Symptom:** `! Failed to create release, "workflow" scope may be
  required. To request it, run: gh auth refresh -h github.com -s workflow`,
  and it keeps failing after the refresh (the token already lists
  `workflow`).
- **Seen:** pro-iq `v0.4.0`, 2026-10.
- **Cause:** the wrong repo owner: `--repo cohenadair/pro-iq` doesn't
  exist (`gh api repos/cohenadair/pro-iq` → 404). pro-iq is
  `Pro-IQ-Inc/pro-iq`. GitHub's error doesn't say "not found".
- **Fix:** take the owner from `git -C <repo> remote -v`.
- **Didn't work:** `gh auth refresh -s workflow`.
- **Related:** `github-releases` (repo owner note).

### `gh` fails with `HTTP 503: No server is currently available`

- **Cause:** a transient GitHub outage; an immediate retry usually fails
  too.
- **Fix:** wait a minute or two and retry once. Check whether the release
  or tag was created anyway (`gh release view`) before retrying a create.

### A git command ran against the wrong repo's remote

- **Seen:** adair-flutter-lib / activity-log, during a `github-releases`
  tag cleanup. A `git push origin :refs/tags/...` meant for activity-log ran
  in adair-flutter-lib (no `cd` before it) and deleted an unrelated,
  unrecoverable `v2.0.0` tag.
- **Cause:** relying on one leading `cd` for several repo-specific commands
  in one Bash call.
- **Fix:** `cd <repo> &&` before *every* repo-specific command, and put
  destructive multi-repo operations in separate Bash calls.
- **Related:** memory `feedback_git_multirepo_bash_cd.md`.

### `git worktree remove` refuses: "working trees containing submodules cannot be moved or removed"

- **Fix:** after checking the worktree for changes worth keeping (and
  commits not on `main`: `git rev-list --count main..<branch>`), use
  `git worktree remove --force <path>`, then `git worktree prune`.

### `protoc-gen-dart` fails: `Error when reading '.../.pub-cache/.../meta-1.18.1/...'`

- **Symptom:** `protoc ... --dart_out` (e.g. `anglers-log/mobile/protobuf/gen.sh`)
  prints `Error: Error when reading '../../../../../.pub-cache/hosted/pub.dev/meta-<ver>/lib/meta.dart': No such file`
  and `Plugin failed with status code 254`. Same cause and fix when the
  plugin instead fails with `The method 'DartFormatter' isn't defined` or
  similar (stale plugin vs. current `dart_style`).
- **Seen:** anglers-log #774, #205, 2026-12-17.
- **Cause:** the `protoc_plugin` checkout in `~/Documents/sdks/protobuf.dart`
  has a stale `.dart_tool/package_config.json` pointing at pub-cache versions
  that are gone. Its pubspec uses `resolution: workspace`, so `dart pub get`
  fails inside it alone.
- **Fix:** without touching the sdks checkout: copy `protobuf/` and
  `protoc_plugin/` into the scratchpad, add a root `pubspec.yaml` (`name:
  workspace`, `publish_to: none`, `environment: sdk: ^3.7.0`, `workspace:
  [protobuf, protoc_plugin]`), `dart pub get`, then `dart compile exe
  protoc_plugin/bin/protoc_plugin.dart -o protoc-gen-dart` and put that
  directory first on `PATH` when running the `gen.sh` commands (run only the
  `anglers_log.proto` line, then its `mv` and `sed`).

## Shell (zsh)

### `rm` denied by "a built-in Claude Code safety check, not by the user"

- **Symptom:** `Permission for this command was denied by a built-in Claude
  Code safety check, not by the user. The check stops removals that can
  delete far more than intended`. The whole Bash call is refused, so nothing
  else in it runs either.
- **Seen:** four sessions, 2026-12-22 to 2026-12-27 (scratchpad cleanup and
  worktree removal in multi-command scripts).
- **Cause:** the `rm` target can't be resolved before running: a variable
  that may be empty (`$W/*.csv`), or an `rm` inside a quoted string, `eval`,
  or shell syntax the check can't parse.
- **Fix:** write scripts so it doesn't trigger: use a literal absolute path,
  or `"${W:?}"/*.csv`, and keep the `rm` out of quoted strings and loops. If
  the message says the removal needs the user, don't resend it in another
  form: run the rest without it and tell the user what's left to delete.

### `(eval):1: = not found` / `===== not found`

- **Cause:** in zsh, an unquoted word that starts with `=` (e.g.
  `echo =====` as a separator) is expanded as `=command` (the path of a
  command named after the rest of the word).
- **Fix:** quote it: `echo "====="`, or use `echo ---`.

### `(eval):1: bad substitution`

- **Cause:** bash-only syntax such as indirect expansion `${!var}` doesn't
  work in zsh, which this shell is.
- **Fix:** use `${(P)var}` in zsh, or run the snippet with `bash -c '…'`.

### `(eval):1: no matches found: --include=*.dart`

- **Cause:** zsh expands unquoted globs itself, and errors out when one
  matches no file, before `grep` ever runs. `--include=*.dart` is a glob.
- **Fix:** quote it: `grep -rn "…" lib --include='*.dart'`.

### `xargs: command line cannot be assembled, too long`

- **Cause:** macOS `xargs -I{}` limits the replacement command line to 255
  bytes.
- **Fix:** use a `while read -r f; do …; done` loop instead of `xargs -I`.

### Loop over a space-separated variable runs once with the whole string

- **Symptom:** `for f in $LIST` or `set -- $r` treats the value as a single
  word; tools report a "file" whose name is the whole list.
- **Cause:** zsh doesn't word-split unquoted parameters.
- **Fix:** use an array (`S=(); S+=(...); "${S[@]}"`) or a literal list
  (`for repo in a/b c/d; do`).

### `sed -i` fails with `undefined label` or `invalid command code`

- **Cause:** macOS (BSD) `sed -i` takes the next argument as the backup
  suffix, so the script is read as the suffix and the file name as the script.
- **Fix:** `sed -i '' '<script>' <file>`, or use the Edit tool.

## ImageMagick

### `magick: delegate library support not built-in 'none' (Freetype)` / `sh: gs: command not found`

- **Symptom:** `magick ... -annotate` (or `label:`) fails with
  `FailedToExecuteCommand 'gs' ...` and the Freetype warning.
- **Seen:** pro-iq (`reproduce-bug` side-by-side image), 2026-11-24.
- **Cause:** the Homebrew ImageMagick here has no Freetype and Ghostscript
  isn't installed, so it can't render any text.
- **Fix:** build the image without text and put the labels in the
  Markdown caption (e.g. "Left: before. Right: after.").

## Next.js

### Dev server 404s on `_next/static/chunks/*` after a build

- **Seen:** `screenshots/studio`.
- **Cause:** `next build` overwrote the running `next dev` server's
  manifests in the shared `.next/`.
- **Fix:** the user restarts the dev server. To check a change compiles,
  use `npx tsc --noEmit` instead; check for a running `next dev`
  (`ps aux | grep "next dev"`) before any `next build`.
- **Related:** memory `feedback_no_next_build_alongside_dev_server.md`.

## Generated HTML

### Browser pane can't click-test a local HTML file: "This tab shows a local file, not a web page"

- **Symptom:** `preview_start {url: "file:///…/report.html"}` opens a
  "static snapshot", and `javascript_tool`/`find`/clicks fail with "This tab
  shows a local file, not a web page; page tools can't act on it here."
- **Seen:** crashlytics-triage (Update Me HTML), 2026-11-26.
- **Cause:** the desktop app's browser pane renders files outside the
  project folder as static snapshots with no script access.
- **Fix:** for an unattended run, skip the interactive check and say so in
  the report. Otherwise write the file inside the project folder, or serve
  it through a `.claude/launch.json` static-server entry and `preview_start
  {name}` (never a Bash-started server).

### A mockup sent as an HTML file shows only its headings

- **Symptom:** the user opens a `SendUserFile` mockup page and sees only the
  headings ("This is all I see").
- **Seen:** tapd HUD mockups, 2026-12-10.
- **Cause:** the viewer blocks JavaScript, so script-drawn content is empty.
- **Fix:** write static HTML and CSS, and send a rendered PNG that you have
  looked at.

### Generated HTML shows `â€”` instead of em dashes

- **Cause:** a raw `.html` file (delivered with `SendUserFile`, not
  published as an artifact) has no `<meta charset="UTF-8">`, so the viewer
  guesses Windows-1252. The file itself is valid UTF-8.
- **Fix:** put `<meta charset="UTF-8">` first in `<head>`. Check with
  `file <path>` ("UTF-8 text") and `grep -c "â€" <path>` (0).

## Media

### ffmpeg segfaults on a long audio filter chain (`SIGSEGV: 11`)

- **Symptom:** `died with <Signals.SIGSEGV: 11>` cleaning up a voice
  recording with one long `-filter_complex` chain; `anlmdn` also crashed
  when run alone on a `pcm_f32le` WAV. Each filter passed alone on the
  original AAC.
- **Seen:** social-posts voiceover cleanup, ffmpeg 9.0.2, 2026-12-08.
- **Cause:** not pinned down; `anlmdn` is one trigger.
- **Fix:** drop `anlmdn`, and run one ffmpeg pass per filter stage through
  32-bit float WAV files. `afftdn=nr=18:nf=-50:tn=1` does the denoising.
- **Didn't work:** removing only the `asendcmd` noise sampling.

## Tapd capture: `Purchases has not been configured` kills `flutter run`

**Symptom:** `PurchasesHybridCommon/CommonFunctionality.swift:23: Fatal error:
Purchases has not been configured` then `Lost connection to device`, with
`captured 0/N` in `screenshots/capture`.

**Cause:** the capture entrypoint skips `PurchasesManager.init()`, but the menu's
Remove Ads card calls RevenueCat. Unlike a Dart error, the native fatal error
can't be caught.

**Fix:** `PurchasesWrapper.set(_OfflinePurchasesWrapper())` in
`tapd/screenshots/capture/capture_app.dart` (offerings and customer info fail
with a `PlatformException`, which the app already handles).

## Tapd capture bot: taps near the top never score

The scoreboard overlay sits on top of the game and takes taps in the top
~150 px, so a bot tapping a target there scores nothing, and the target is
then missed. The bot only taps below `_topMargin`, and down to the bottom
edge (a target is missed only once it's fully off screen).

## Tapd capture on Android: `NewHighScorePage` timed out / emulator didn't boot

- **Symptom:** `en run failed (Bad state: Timed out waiting for Found 0 widgets with type "NewHighScorePage"; captured 3/10)` plus `Tap at (...) didn't score`, and sometimes `Timed out waiting for Pixel_9_Pro to boot` for the next device.
- **Seen:** tapd, 2026-12-11.
- **Cause:** the emulator is slow enough that the bot's taps miss in the high-score run (slot `04`); the tablet boot timeout follows right after a failed phone run.
- **Fix:** rerun the failed device with `--only` split up: `--only 01,02,03,05`, then `--only 04` alone (passed). Rerun the tablet separately.

## Exporting the studio zip from the in-app browser

The studio's Export downloads a blob in the browser pane, which doesn't land on disk. Run a tiny local `node` receiver (CORS on, POST body saved to a file), patch `HTMLAnchorElement.prototype.click` in the page to POST any `blob:` href to it, then click Export. Export of all devices takes about 6 minutes (48 images) and the hidden pane is slow but finishes. Don't wait for it inside one `javascript_tool` call, which times out after 45s; start it, then poll with short calls.

### Screenshot capture: `ios build failed; see ... build-ios.log`

- **Symptom:** the log only says `Encountered error while building for
  simulator`, or shows Dart errors in `screenshots/capture/capture_app.dart`.
- **Seen:** anglers-log, 2026-12-23.
- **Cause:** the capture entrypoint imports app code but is outside `lib/` and
  `test/`, so refactors and `flutter analyze` in the app miss it.
- **Fix:** run `flutter build ios --simulator --debug -t
  ../screenshots/capture/capture_app.dart` from the app's root to see the
  errors, then update the entrypoint. When moving or deleting app code, also
  grep `<app>/screenshots/capture/` (anglers-log, tapd).
