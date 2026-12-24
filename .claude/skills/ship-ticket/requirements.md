# Feature requirements

Used by Step 3 of [SKILL.md](SKILL.md) for features. Explore the code, then
write the requirements that Step 4 implements and `verify-feature` tests.
Don't change code in this step.

## Explore the codebase

Keep it focused; two or three targeted searches are usually enough. Find:

1. **Relevant files**: models, pages, widgets, managers and wrappers the
   feature will touch.
2. **Existing patterns to reuse**: similar features (e.g. a boolean flag
   already filtered from stats, a matching database migration). For UI, grep
   for widgets that already do the same thing, so the requirements can name
   them exactly (e.g. `showOkDialog`).
3. **Dependencies** already in `pubspec.yaml` that matter to this feature.
4. **Data layer**: how the data is stored (SQLite, Firestore, proto, plain
   model), and any migration or serialization change needed.
5. **Pro/free gating**: whether the app has a paid tier (look for
   `SubscriptionManager` or similar). If so, consider whether the feature
   should be Pro only, and what happens for lapsed subscribers (their data is
   kept; they just can't change it). A Pro feature also needs an entry on the
   app's `*ProPage`. Include this even if the issue doesn't mention it.
6. **Reference example**: the most similar existing code, with its line range.
7. **Untested behavior in the changing area**, which Step 4 covers first.

## Template

Write plain Markdown, with no fence around it:

```
Implement [FEATURE NAME] in [APP].

## Context
* **App:** [name, and one sentence on what it does]
* **Relevant files:** [key files]
* **Dependencies available:** [only those relevant]

## Requirements
* [One bullet per distinct behavior]

## Technical implementation details
* [Specific classes, methods, field names and migrations, and the existing
   pattern each should mirror]

## Existing behavior to cover first
* [Untested behavior in the changing area, or "Already covered"]

## Acceptance criteria
- [ ] [Specific and testable on its own]

## Reference examples
* `path/to/similar_feature.dart:start-end`

## Caveats
* [See below, or "None"]
```

- **Feature name**: short and imperative, from the issue title.
- **Requirements**: turn the issue into concrete bullets. If it says "hide
  from stats", spell out which queries and pages that means.
- **Acceptance criteria**: use the issue's own word for word when it has
  them, then add what it implied but didn't state.
- **Reference examples**: one per distinct pattern. Omit the section if
  nothing relevant exists.

## Caveats

Note any that apply. SKILL.md Step 3 says which ones mean stop and ask.

- A new pub package is likely needed (suggest candidates).
- The scope is ambiguous in a way that affects the implementation.
- `adair-flutter-lib` must change as well as the app.
- A database migration or breaking serialization change is needed.
