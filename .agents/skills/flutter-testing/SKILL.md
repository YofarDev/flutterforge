---
name: "flutter-testing"
description: "Use when writing tests for Flutter projects, including unit tests, widget tests, bloc tests, or when the user asks how to test specific components (cubits, repositories, screens, domain services). Triggers include: 'write tests for this', 'add unit tests', 'test my cubit', 'test my repository', 'write widget tests', 'improve test coverage', 'write a bloc_test', 'mock this dependency', 'add golden tests', 'how do I test X in Flutter', 'how should I test navigation', 'how do I test a freezed state', 'should I use mockito or mocktail', 'test my domain service'. Always use alongside flutter-architecture when writing tests for existing features."
---

# Flutter Testing

Read `flutter-architecture` first: tests mirror its boundaries and lifecycles.
`test/` mirrors `lib/`. Snippets (mocktail, `blocTest`, repository, widget,
golden): [mocktail-cheatsheet.md](mocktail-cheatsheet.md). Full patterns:
`test/README.md`.

## What to write

| Kind | Where | Covers |
| --- | --- | --- |
| Architecture gate | `architecture_test.dart` | Layering rules (one test; keep it green) |
| DI smoke | `core/di/service_locator_test.dart` | Every registration resolves; cubit factories return fresh instances |
| Repository | `features/<f>/data/repositories/` | Mapped values, and exceptions/malformed payloads becoming a typed `Failure` |
| Cubit | `features/<f>/presentation/bloc/` | The state transitions this cubit owns (success, failure, its own rules) |
| Screen | `features/<f>/presentation/screens/` | What each state renders, and user actions |
| Flow | `features/<f>/<f>_flow_test.dart` | The module's real registrations and route over a fake data source |
| Shared mechanism | `core/` | Tested once where defined (exception mapper, `LatestRequestWins`, `localizeFailure`) |

Repository, cubit and screen tests are added only when real mapping, rules or
interaction logic lands; for scaffolded/forwarding code the one flow test is
enough.

Do not write: tests of framework or config (theme brightness, "uses
Material 3"); tests that a widget or provider exists; forwarding tests
("service delegates to repository"); per-feature copies of shared mechanics;
assertions on another cubit's state.

## Rules

- **Never wait on the clock**: no `Future.delayed`/`sleep`/`pumpAndSettle` to
  wait. Await the real future, inject the I/O seam, use `pump(duration)` or
  `fakeAsync`.
- **Never mock pure domain logic**: use real domain services; fake only I/O
  seams (data sources, platform channels). Assert resulting states, not
  `verify` calls on services.
- **No global-state leaks**: full runs share one isolate per shard.
  `await getIt.reset()` in tearDown, restore `AppLogger`/`debugPrint`
  overrides, no static mutable state.
- `Failure` has no user-facing message: assert its type in repository tests,
  and the localized text (`localizeFailure` output for the test locale) in
  screen tests.
- Drive widget states with `MockCubit` + `whenListen` or a fake cubit with a
  test-only `pushState()`; never call `emit()` from the test body.
- Prefer `mocktail` (no codegen) unless the project standardizes on another
  library. Add `bloc_test`/`mocktail` only if missing, matching existing
  constraints.
- Goldens use `testWidgets` + the built-in `matchesGoldenFile`; there is no
  `testGoldens` (that is `alchemist`/`golden_toolkit`, not used here). Fix the
  surface size with `tester.binding.setSurfaceSize` and reset it in teardown.

## Feature-flow tests

Real dependency chain (DI composition, router, repositories, services,
cubits), with only the **data-source seam** replaced by a scripted fake. One
feature: `registerXFeature(GetIt.asNewInstance(), remoteDataSource: fake)` and
route with `xRoutes(getIt)` (what `fgen` generates). Across features: the
data-source override parameters of `setupServiceLocator()`. Never re-register
the graph by hand. Fresh `AppRouter.createRouter()` per test, disposed in
teardown, plus `await getIt.reset()`.

`fgen` adds each generated feature to the DI smoke test at its marker; add a
line yourself for hand-written registrations.

## Running

- Iterating: `./scripts/ftest.sh <paths>`.
- Slow suite: `./scripts/ftest.sh --slowest[=N]` first; per-file compile
  usually dominates, so fewer files beat faster tests.
- Before finishing: `./scripts/fverify.sh --fix`.
