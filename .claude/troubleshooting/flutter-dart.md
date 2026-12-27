# Flutter & Dart

## Compiler & language

### "has no instance getter" after removing code that looked unused

- **Symptom:** `NoSuchMethodError: Class 'TimeZoneLocation' has no instance
  getter 'displayNameUtc'`, with no `dart analyze` error.
- **Seen:** anglers-log, adair-flutter-lib, 2026-12-24.
- **Cause:** the member is read through a `dynamic` variable
  (`time_zone_input.dart` `_buildItem`), so the analyzer and any
  reference search based on it report it as unused.
- **Fix:** before removing a member, also `grep` for its bare name in all
  apps' `lib/`. Keep `displayNameUtc`, `displayUtc`, and
  `formatHoursMinutes`.

### Tapd: "Must set Root.get.buildContext" from a shared library widget

- **Symptom:** an assertion `Must set Root.get.buildContext` (a null error in
  release) when Tapd shows a lib widget that uses `L10n.get.lib`, such as
  `TextInput` or `showOkDialog`. Widget tests pass, because `Testable` sets it.
- **Seen:** tapd, 2026-12-22 (found before shipping).
- **Cause:** Tapd has one `MaterialApp` per overlay, not
  `AdairFlutterLibApp`, so nothing sets the root context.
- **Fix:** set `Root.get.buildContext = context` in the Tapd widget that
  builds the lib widget; see `tapd/mobile/lib/pages/feedback_page.dart`.

### `SizedBox` width ignored in a `ListTile` subtitle

- **Symptom:** a `Wrap` inside a fixed-width `SizedBox` lays out as if it
  had the whole row (7 items, then 1).
- **Seen:** tapd, 2026-12-07.
- **Cause:** the parent passes a tight width, which overrides the
  `SizedBox`.
- **Fix:** wrap it in `Align(alignment: AlignmentDirectional.centerStart)`.

### Blank gap above content after wrapping text in `FittedBox`

- **Symptom:** with large text, a page or tile that measures its height
  (`IntrinsicHeight`) has a large empty space.
- **Seen:** tapd, 2026-12-07.
- **Cause:** `FittedBox`'s intrinsic height is its child's at that width, so
  text without a line limit is measured as wrapped, though it's drawn on
  one shrunk line.
- **Fix:** give the `Text` inside the `FittedBox` `maxLines: 1`.

### Path.getBounds is bigger than a rotated oval

- **Symptom:** a "fits inside its box" test fails for a shape that visibly
  fits, e.g. `Actual: <54.32040786743164>` for a limit of 50.
- **Seen:** tapd, 2026-12-07.
- **Cause:** `Path.getBounds` bounds the control points, not the curve, so a
  turned oval reports bigger bounds than it draws.
- **Fix:** sample the curve with `path.computeMetrics()` and
  `getTangentForOffset`, and check those points.

### App time is an hour off the phone clock; "can't be in the future" errors

- **Symptom:** users in a region that changed its time zone rules (BC,
  America/Vancouver, permanent UTC-7) see app times an hour behind the
  device, and valid entries rejected as future.
- **Seen:** activity-log, 2026-12-03 (all apps using `TimeManager`).
- **Cause:** `TimeManager` takes only the zone name from the OS; offsets
  come from the tzdata bundled in the `timezone` package. 0.10.x predates
  tzdata 2026b.
- **Fix:** `timezone: ^0.11.2` plus a `dependency_overrides` entry in the lib,
  each app, and `screenshots/capture`. In 0.11, `TimeZone.offset` is a
  `Duration`. For future rule changes, update `timezone`.
- **Didn't work:** a plain constraint bump; `flutter_local_notifications` 19
  and `syncfusion_flutter_calendar` 28 require `timezone` 0.10, so it forces
  major upgrades of both.

### `--dart-define` value is empty at runtime

- **Symptom:** `String.fromEnvironment(...)` (or `int`/`bool`) returns `""`
  / the default even though the `--dart-define` or
  `--dart-define-from-file` value is set. `flutter analyze` is clean. In
  pro-iq, every tenant asset path ended in a trailing slash
  (`"assets/tenants/pro-iq/"`) and failed to load.
- **Seen:** pro-iq (`lib/tenant_config.dart`), 2026-08-21.
- **Cause:** Flutter's frontend only folds `fromEnvironment` in a
  compile-time constant expression. Inlined into a non-const expression
  (e.g. a string interpolation) without `const`, it silently returns the
  default.
- **Fix:** keep `const` on the call itself, even mid-expression:
  `"${const String.fromEnvironment("KEY")}"`.
- **Didn't work:** testing with bare `dart run`; the standalone VM resolves
  these at runtime regardless of const-ness. Test with
  `flutter test --dart-define=KEY=value`.
- **Related:** memory `feedback_const_from_environment.md`.

## Widgets

### Animations nearly vanish with "Remove animations" on; iOS Reduce Motion ignored

- **Symptom:** with Android's "Remove animations" on, a timed popup only
  blinks on screen. With iOS's Reduce Motion on, nothing changes.
- **Seen:** tapd, 2026-12-07.
- **Cause:** the two settings set different `AccessibilityFeatures` flags:
  Android sets `disableAnimations`, iOS sets `reduceMotion`. Under
  `disableAnimations`, an `AnimationController` with the default
  `AnimationBehavior.normal` runs at 5% of its duration, including ones that
  only time how long something stays visible.
- **Fix:** check both flags (tapd's `isMotionReduced`), and give a
  controller whose duration must be kept
  `animationBehavior: AnimationBehavior.preserve` (tapd's `GamePopups`).

### Offscreen widget-to-image render: `_InkState._build` null check, or "Invalid image dimensions"

- **Symptom:** drawing a widget to a PNG in its own tree (own
  `BuildOwner`/`PipelineOwner`, `RenderObjectToWidgetAdapter`, then
  `RenderRepaintBoundary.toImage`) throws `Null check operator used on a
  null value` at `_InkState._build (material_ui/src/ink_decoration.dart)`,
  or `Exception: Invalid image dimensions.`
- **Seen:** tapd, 2026-12-06 (share score image).
- **Cause:** `GlobalKey.currentContext` looks keys up in the app's main
  `BuildOwner`, not the offscreen one, so widgets that rely on global keys
  (`Ink`, `Chip`, buttons) fail there. The zero-size image came from
  wrapping the boundary in a `RenderPositionedBox`, which loosens the
  constraints so an unsized child lays out at 0×0.
- **Fix:** in the offscreen tree, draw chips as a `DecoratedBox` + `Row`
  instead of `Chip`/`Ink`. Make the boundary the `RenderView`'s direct
  child so it's laid out at exactly the image size. See tapd's
  `widgetToPng` (`lib/utils/widget_image_utils.dart`) and `ShareScoreImage`. To check the output, call it
  in `tester.runAsync` with real fonts loaded via `FontLoader`.

### `PopupMenuButton` ripple draws behind its child and past its edges

- **Symptom:** tapping a chip (or other shaped child) wrapped in a
  `PopupMenuButton` shows a rectangular splash under the chip that spills
  past its rounded border; taps on the chip's own `onDeleted` icon open
  nothing.
- **Seen:** tapd, 2026-12-06.
- **Cause:** the button's own `InkWell` paints on the nearest `Material`
  behind the child, unclipped by the child's shape. A `Chip`'s delete icon
  wins the gesture arena, so the button never sees the tap.
- **Fix:** give the button a `GlobalKey<PopupMenuButtonState<T>>`, set
  `enabled: false`, and make the child an `ActionChip` whose `onPressed`
  calls `key.currentState?.showButtonMenu()`; put the arrow in the chip's
  label. See tapd's `_MenuState._buildDifficultyChip`.

### "ListTile wrapped in a ColoredBox" assertion

- **Symptom:** Flutter asserts that a `ListTile` is wrapped in a
  `ColoredBox`, although a `Material` ancestor exists.
- **Seen:** adair-flutter-lib (`lib/widgets/nav_rail_content.dart`).
- **Cause:** a `ColoredBox` (or `Container(color:)`) sits *between* the
  nearest `Material` and the `ListTile`. `ListTile` paints `tileColor` with
  `Ink` on its nearest `Material`, which the colored box would cover. It's
  about the path, not whether `Material` exists.
- **Fix:** make the nearest ancestor a `Material(color: ...)` instead of
  `Container(color: ...)` / `ColoredBox`.

### "RenderFlex overflowed" inside a scrollable IntrinsicHeight page

- **Symptom:** `A RenderFlex overflowed by 16 pixels on the bottom` in a
  `Column` that sits in a `SingleChildScrollView` > `IntrinsicHeight`
  (tapd's `ScrollScaffold`), only at some screen sizes.
- **Seen:** tapd menu (2026-12-06), from a row of `Expanded` stat tiles
  whose labels ("Games (Normal)") could wrap.
- **Cause:** the intrinsic-height pass measured a label as one line, but
  real layout wrapped it to two, so the column came out taller than it was
  sized for. Swapping `Row.spacing` for `SizedBox` gaps didn't help.
- **Fix:** keep text that sits in `Expanded` children at a fixed height:
  `maxLines: 1` inside `FittedBox(fit: BoxFit.scaleDown)`. To find the
  culprit, remove one child of the column at a time and rerun the test.

### Bold text looks only slightly bolder (google_fonts, offline)

- **Symptom:** `fontWeight: FontWeight.w700` on theme text looks barely
  heavier than regular, even though `Quicksand-Bold.ttf` is bundled.
- **Seen:** tapd menu title, 2026-12-06.
- **Cause:** the theme sets `fontFamily: GoogleFonts.quicksand().fontFamily`,
  which registers only the regular face under that family name. Other
  weights are synthesized from it, not loaded from the bold file.
- **Fix:** build the style with `GoogleFonts.quicksand(textStyle: style,
  fontWeight: FontWeight.w700)` (tapd: `boldTitleStyle` in
  `lib/utils/theme.dart`), and preload that weight in
  `test/flutter_test_config.dart`.

## Flutter upgrades

### Flutter 3.50 / `material_ui` migration gotchas

- **Seen:** all projects, 2026-11-12 (Flutter 3.50 / Dart 3.14, moving from
  `package:flutter/material.dart` to `material_ui` / `cupertino_ui`).
- **Non-English Material strings fall back to English:** `flutter gen-l10n`
  still generates a `localizationsDelegates` list of the *legacy* Material
  delegates. Don't spread `X.localizationsDelegates` into a `MaterialApp`;
  use `X.delegate` + `...GlobalMaterialLocalizations.delegates`
  (material_ui).
- **Ambiguous-import errors in generated l10n after `dart fix --apply`:**
  it rewrites the generated files. Re-run `flutter gen-l10n` after any
  `dart fix --apply`. It also adds `pkg: any` deps to `pubspec.yaml` via
  `depend_on_referenced_packages`; revert those.
- **Legacy-material dependencies (Syncfusion, fl_chart, mapbox) can't find
  `Theme` / `MaterialLocalizations`:** apps wrap `MaterialApp` with
  `materialUiCompatibilityBuilder` (adair-flutter-lib `utils/widget.dart`).
  The bridge maps only colorScheme/textTheme/platform/visualDensity. Remove
  it once the deps migrate.
- **Android:** AGP 9.3.1 / Gradle 9.5.0 / KGP 2.4.20, but
  `android.builtInKotlin=false` stays until plugins (including our own
  `adair_install_attribution`) stop applying KGP.
- **Xcode 27 compile error `init(stringRepresentation:)` is ambiguous:**
  purchases-ios < ~5.90 (purchases_flutter 10.1–10.2). adair-flutter-lib
  now requires `purchases_flutter ^10.13.1`.
- **Related:** memory `project_flutter_350_material_ui_migration.md`.

## Formatting

### `dart format` in a new worktree reformats dozens of unrelated files

- **Seen:** tapd, crashlytics-triage fix worktree, 2026-11-26.
- **Cause:** before `flutter pub get`, `dart format` can't read the
  package's language version, so it applies the tall style and adds
  trailing commas. A later run in the short style keeps those commas.
- **Fix:** run `flutter pub get` before `dart format` in any new
  worktree. If it already happened, `git checkout -- .` and reapply only
  your edits.

## Tests & mocks

### sqflite in unit tests: "databaseFactory not initialized", or a second test uses the first test's folder

- **Symptom:** "Bad state: databaseFactory not initialized" from `openDb()`;
  then the first test passes but later ones fail with PathNotFoundException on
  the first test's (deleted) temp folder. Each passes when run alone.
- **Seen:** anglers-log, 2026-12-24.
- **Cause:** the plugin isn't registered in unit tests, and sqflite caches
  `getDatabasesPath()` for the whole test process.
- **Fix:** set `databaseFactory = databaseFactorySqflitePlugin`, mock the
  `com.tekartik.sqflite` method channel, and call
  `databaseFactory.setDatabasesPath(dir.path)` in every test. See `stubReplace`
  in `anglers-log/mobile/test/local_database_manager_test.dart`.

### `flutter test` exits 1 with "Failed to get the install name of LocalFile"

- **Symptom:** a run ends without running any test, with `Failed to get the
  install name of LocalFile: '.../build/native_assets/macos/objective_c.dylib'`
  and `otool-classic: can't open file`.
- **Seen:** activity-log, 2026-12-26, two shards started together.
- **Cause:** two `flutter test` processes in one project rebuild the same
  `build/native_assets` folder at the same time.
- **Fix:** rerun the failed shard on its own. Run different projects in
  parallel instead of shards of one project.

### `flutter test --total-shards` fails with PathNotFoundException

- **Symptom:** `PathNotFoundException: Cannot open file, path =
  'test/resources/legacy_importer/tmp/...'` in "Import Android images".
- **Seen:** anglers-log, 2026-12-24.
- **Cause:** shards run at the same time in one checkout share the tests'
  temp folders and delete each other's files.
- **Fix:** run anglers-log as one `flutter test` process. Run different
  projects in parallel instead.

### Widget test hangs forever awaiting a `Completer` inside `tester.runAsync`

- **Symptom:** `flutter test` never finishes (`--timeout` doesn't stop it);
  with a `.timeout()` on the future: `TimeoutException ... Future not
  completed`, although the code completing the completer should have run.
- **Seen:** tapd, 2026-12-08.
- **Cause:** the `Completer` was created in the test's fake async zone. Its
  future notifies listeners with a microtask in that zone, which never runs
  while `runAsync` is waiting.
- **Fix:** poll a flag set by the stub, with real `Future.delayed` calls
  inside `runAsync`; see tapd's `tapAndShare` in
  `test/test_utils/test_utils.dart`. Separately, `ensureVisible` needs a
  `pump()` before a tap, or the tap misses.

### Animation test passes without the fix when a stream starts the animation

- **Symptom:** a widget test pumps past an animation's duration and expects
  it to still be running or finished, and passes with or without the change.
- **Seen:** tapd, 2026-12-07.
- **Cause:** an animation started by a stream event starts timing on its
  first frame, so the first timed `pump` after the event advances it by
  nothing.
- **Fix:** `await tester.pump()` after adding the event, then pump the
  duration. Confirm the test fails without the fix.

### Mock of a generic method returns the wrong type ("is not a subtype of")

- **Symptom:** `type 'MockAndroidFlutterLocalNotificationsPlugin' is not a
  subtype of type 'IOSFlutterLocalNotificationsPlugin?'` from
  `resolvePlatformSpecificImplementation`.
- **Seen:** tapd, 2026-12-06.
- **Cause:** mockito matches calls without their type arguments, so two
  `when(m.method<A>())` / `when(m.method<B>())` stubs collapse into one, and
  the last wins.
- **Fix:** one stub that answers by type:
  `when(m.method()).thenAnswer((i) => i.typeArguments.single == A ? a : b)`.
  See tapd's `notification_manager_test.dart`.

### Confusing mockito failures after adding a manager/wrapper member

- **Symptom:** `MissingStubError`, `noSuchMethod`, a type-cast error on a
  mock, or cascading "Cannot call `when` within a stub response" errors in
  unrelated tests.
- **Cause:** `test/mocks/mocks.mocks.dart` is stale; a member added to the
  real class doesn't appear in the generated mock.
- **Fix:** regenerate (`./gen_mocks.sh` in the app, or
  `dart run build_runner build` in adair-flutter-lib). Never hand-edit the
  generated file.
- **Related:** `adair-code-audit` Step 8.

### build_runner: "Cannot recurse at later or equal phase"

- **Symptom:** build_runner 2.16+ fails with
  `Cannot recurse at later or equal phase`.
- **Cause:** mockito's builder running over files other than
  `test/mocks/mocks.dart`.
- **Fix:** keep each project's `build.yaml` limiting mockito's builder to
  `test/mocks/mocks.dart`.

### "Won't compile" claims from read-only review agents

- **Symptom:** an Explore agent reports code that won't compile (often an
  extension method like `firstWhereOrNull`).
- **Cause:** agents can't run the analyzer and miss extensions resolved via
  re-exports.
- **Fix:** run `dart analyze lib test` from the Flutter root before
  reporting any compile-error finding.

### More space below a card's buttons than beside them

- **Symptom:** buttons at the bottom of a card with equal padding sit about
  4px further from the bottom edge than from the side.
- **Cause:** on mobile, a 40px Material button has a 48px tap target, which
  adds 4px of invisible space above and below it.
- **Fix:** reduce the card's bottom padding by 4 when it ends in buttons,
  keeping the tap target (see tapd's `RewardCard`).
- **In widget tests:** a `Card` holding a `Column` stretches to the whole
  `Scaffold` body; wrap it in a `Column` before measuring its bottom edge.

### Badge `offset` or `alignment` does nothing on a dot badge

- **Symptom:** setting `offset` on a `Badge` with no `label` doesn't move the
  dot, e.g. it floats outside a pill-shaped button's corner.
- **Seen:** tapd, 2026-12-07.
- **Cause:** `Badge` passes `Offset.zero` to its layout when `label` is null.
- **Fix:** pass `label: const SizedBox()`, `largeSize: <dot size>` and
  `padding: insetsZero`, then set `offset` (Flutter adds 8 to its y).

### Equal widget spacing around icons looks unequal

- **Symptom:** the gap between a label and a trailing
  `Icons.arrow_drop_down` looks different from the gap after the leading
  icon, even when the widget spacing is set deliberately.
- **Seen:** tapd, 2026-12-07.
- **Cause:** each icon glyph has its own blank space inside its box; the
  drop-down arrow's is large (7 of 24 units on each side).
- **Fix:** set the spacing by what's visible (4 before the arrow, against 8
  after an 18px leading icon), and measure the gaps in a device screenshot's
  pixels.

### `IconButton.filled` renders as a plain icon button

- **Symptom:** `IconButton.filled` (or a `style:` background) shows no fill in
  an app, although widget tests pass.
- **Seen:** anglers-log, 2026-12-14.
- **Cause:** adair-flutter-lib's theme sets `useMaterial3: false`, and
  Material 2 ignores the filled variant.
- **Fix:** use an `ElevatedButton` (the app theme colours it), and check the
  look on a device.

### iOS shows the full keyboard for a signed number field

- **Symptom:** `TextInputType.numberWithOptions(signed: true)` opens the
  numbers and punctuation keyboard on iOS.
- **Seen:** anglers-log, 2026-12-14.
- **Cause:** the iOS number pad and decimal pad have no minus key.
- **Fix:** `TextInput.number` asks for the unsigned pad and adds a `±` button
  when `signed` is true. Use it rather than a signed keyboard type.

### Temporary `verify_main.dart` fails with duplicate-library errors

- **Symptom:** `flutter run -t verify_main.dart` fails with "Error when reading
  'utils/string_utils.dart'" or "X is from 'package:mobile/...' vs 'lib/...'".
- **Seen:** anglers-log, 2026-12-17.
- **Cause:** the entry point was at the app root (`mobile/`) and imported
  `lib/main.dart` or `package:mobile/main.dart`, so the app's libraries were
  loaded under two different URIs.
- **Fix:** put it in `mobile/lib/` and use `import 'main.dart' as app;`, clear
  `.dart_tool/flutter_build`, and run with `-t lib/verify_main.dart`. On macOS,
  `sed -i` needs `-i ''`; without it the edit silently fails.

