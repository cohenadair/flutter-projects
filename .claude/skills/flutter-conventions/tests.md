# Test conventions

Part of the `flutter-conventions` skill ([SKILL.md](SKILL.md)). Patterns
and examples (StubbedManagers shapes, mockito reference) are in the
`flutter-test` skill.

## Cover existing behavior before changing it

Applies to every change to existing code: features, bug fixes, refactors,
moves to `adair-flutter-lib`, and dependency upgrades. The goal is that old
behavior only ever changes on purpose.

1. **Find the changing area**: the functions, widgets and pages the change
   will edit, move or delete, plus the callers whose behavior depends on
   them, in every app that uses the code. Not the rest of the file.
2. **Find what's untested there.** Run the area's tests with `--coverage`,
   then read the tests too. A covered line can still have no assertion on
   its result: the trip page's date pickers were covered, but no test
   changed a trip's date, which hid a time zone bug.
3. **Write the missing tests first, against the unchanged code**, and run
   them. They must pass before the change starts. Test what the user sees
   or what gets saved, not internals, so the tests survive a refactor.
4. **If a test shows the current behavior is wrong**, don't lock the bug in.
   Fix it if it's within the request, and keep the failing test as its
   regression test. Otherwise report it and leave the behavior alone.
5. **Make the change, then rerun the same tests.** A failure is a regression
   until shown otherwise: fix the code, not the test. Only change an old
   assertion when the request calls for the new behavior, and list each one
   in the report as old behavior → new behavior. Updating a test for a
   renamed or moved API is fine if what it asserts stays the same.

Tests move with the code they cover; never delete one without a replacement
unless its behavior was removed on purpose. If something can't be tested
(e.g. native code, or a wrapper, per the rule below), say so in the report.

**If the change is already made**, write the missing tests now and check the
ones for old behavior against the old code too, in a sibling worktree at the
base commit (never `git stash`).

## Rules

- **No `group()`** — use a flat list of `test()` / `testWidgets()` calls inside
  `void main()`.
- **One test per branch** — every `if/else`, `??`, ternary, and `switch` case gets
  its own `test()`. Do not combine branches in a single test.
- Before writing tests, read the implementation and call out any branch that can
  never be reached, explaining why.
- **Never construct real managers in tests.** Always inject mocks via
  `StubbedManagers`. Access lib-level mocks through `managers.lib.*`.
- **Never modify `mocks.mocks.dart`** — it is generated. To regenerate, run
  `./gen_mocks.sh` from the Flutter root (e.g. `pro-iq/`, `tapd/mobile/`).
  Each project's `build.yaml` limits mockito's builder to
  `test/mocks/mocks.dart`; keep it, or build_runner 2.16+ fails with
  "Cannot recurse at later or equal phase".
- Widget tests always use **`pumpContext`** (from
  `adair-flutter-lib/test/test_utils/testable.dart`) — never
  `tester.pumpWidget(Testable(...))`. `pumpContext` wraps `Testable` internally;
  `tester.pumpAndSettle()` is still called separately after the pump:
  ```dart
  // Bad:
  await tester.pumpWidget(Testable((_) => MyWidget()));
  await tester.pumpAndSettle();

  // Good:
  await pumpContext(tester, (_) => MyWidget());
  await tester.pumpAndSettle();
  ```
- **A pumped widget fills the test view.** `pumpContext` gives it the whole
  screen as tight constraints, so a fixed-height `Container` (e.g. tapd's
  `Scoreboard` bar) is stretched and centres its children down the screen.
  When a test checks positions or overlaps, wrap the widget in
  `Align(alignment: Alignment.topCenter, child: ...)` so it lays out at its
  own size, as it does in the app.
- **A regression test must fail without its fix.** Revert the fix briefly
  (copy the file aside first, never `git stash`), run the test, then restore
  it. A test of an overlap or a tap that passes either way proves nothing.
- Use `tester.pumpAndSettle()` after tap / scroll / stream events.
- Compare colours with `isSameColorAs(color)`, not `equals`: `Paint.color`
  and other computed colours are rebuilt objects that don't compare `==`.
- tapd widget tests run in the `en_CA` locale, so expected strings use
  Canadian spelling ("Colour", not "Color").
- Stub sync values with `thenReturn`; stub futures/streams with
  `thenAnswer((_) async => ...)` / `thenAnswer((_) => Stream.value(...))`.
- **Test description casing** — descriptions must start with a capital letter, unless
  the first word is a method or function name being exercised (e.g. `"capitalize returns
  empty string when input is empty"` is fine; `"widget renders without errors"` is not).
- **Test names/descriptions must never be split across lines.** Keep the
  `test()`/`testWidgets()` description as a single string literal, as concise
  as possible. If it exceeds the 80-character line limit, that's fine — do not
  wrap it with string concatenation (`"foo " "bar"`) or a multi-line literal:
  ```dart
  // Bad:
  test(
    "Activity panel still shows the selected player after they're removed "
    "from the live players map",
    () async { ... },
  );

  // Good:
  test(
    "Activity panel still shows the selected player after removal",
    () async { ... },
  );
  ```
- **Test helper functions** — declare as local functions inside `main()`, after
  `setUp`/`tearDown` and before the first `test()`. This placement applies even when
  adding helpers to an existing file — insert them before the first test, not at the
  bottom of `main()`. Name them with a plain lowercase identifier (no leading
  underscore). See `colorCircle` and `openTeamDropdown` in
  `pro-iq/test/pages/all_users_page_test.dart` as the reference example.
- **`*AndSettle` helpers** — use `tapAndSettle`, `ensureVisibleAndSettle`, and
  `enterTextAndSettle` (from `adair-flutter-lib/test/test_utils/widget.dart`)
  instead of the raw `tester.*()` + `tester.pumpAndSettle()` two-liner.
- **No tests for wrappers** — wrappers are thin, 1:1 SDK delegations with no
  business logic. They are made testable by injecting mocks at the call site;
  the wrappers themselves do not have unit test files.
- **Widget callback parameters** — when a widget's functional parameters (e.g.
  `DropTarget.onDragDone`) cannot be triggered via `tester.tap` or similar gestures,
  find the widget in the tree and invoke the callback directly:
  ```dart
  final dropTarget = tester.widget<DropTarget>(find.byType(DropTarget).first);
  dropTarget.onDragDone!(DropDoneDetails(...));
  await tester.pumpAndSettle();
  ```
- **Mock generation** — when a class used in production code has no mock yet (e.g.
  `UploadTask`), add it to the appropriate `mocks.dart` file under
  `@GenerateMocks([...])` and regenerate with `gen_mocks.sh` (pro-iq) or
  `dart run build_runner build` (adair-flutter-lib). Never write mock classes by hand.
