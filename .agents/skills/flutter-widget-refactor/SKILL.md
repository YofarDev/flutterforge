---
name: flutter-widget-refactor
description: Use when the user wants to improve widget structure, screen readability, or presentation-layer organization in an existing Flutter codebase — WITHOUT changing behavior or touching state/data layers. Triggers include: "refactor my widgets", "clean up my screen", "split this widget", "my build method is too big", "organize my UI code", "extract widgets", "improve readability", "widget structure", "presentation layer cleanup". Do NOT use for BLoC/Cubit changes, routing, DI, or repository work — use flutter-architecture or flutter-audit for those. If the user shares a screen or widget file and asks for feedback or improvement, use this skill.
license: MIT
---

# Flutter Widget Refactor

Presentation-layer surgery: widget structure, rebuild scope, file placement and
naming — **no behavior change, nothing below `presentation/`**. Cubit logic,
state models, DI, routing or layer violations → `flutter-audit` /
`flutter-architecture`.

## Decide per widget or `_buildX()` helper

| Action | When |
|--------|------|
| **Keep** | Extracting would add no clarity |
| **Extract** | It has a clear specific name **and** a reason to change apart from the screen (own rebuild scope, local state, reuse). Line count alone is not a reason. |
| **Merge** | Micro-widgets that always appear together and share all their state |
| **Move** | Right abstraction, wrong place: screen-specific → `features/<f>/presentation/widgets/`; `core/widgets/` only when reuse is certain |
| **Rename** | The name does not say what it renders |

Also look for: a `BlocBuilder`/`BlocConsumer` wrapping a `Scaffold` or a big
static subtree (wrap only what reads the state, add `buildWhen` on multi-field
states), nested `BlocListener`s (→ `MultiBlocListener`), missing `const`, and
`_buildX()` helpers that should be `const` widget classes.

## Verify behavior is unchanged

1. Before editing, run the feature's tests (`./scripts/ftest.sh
   test/features/<f>/`). If the screen has no widget test covering what you
   touch, add one first (or a golden) so the refactor has a baseline.
2. Refactor in place.
3. Re-run the same tests, then `./scripts/fverify.sh --fix`. When the UI is
   visible on a device/simulator, compare a screenshot before and after.

Report the decisions (action, file:line, one-line reason) and what verified
them.
