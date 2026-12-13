---
name: "flutter-testing"
description: "Test conventions for Flutter apps built from the FlutterForge template: what to test per layer (repository, cubit, screen, domain service, app state, feature flow, DI smoke), what not to test, where fakes live, the Completer-based async-lifecycle pattern, and the ftest/fverify workflow. Use whenever writing, fixing or reviewing Flutter tests, or deciding whether something needs one, even if the user just says 'add coverage' or 'test this'. Pair with flutter-architecture for repository and async-lifecycle rules."
---

# Flutter Testing

The single source for this project's test conventions (`test/README.md` only
points here). Written for FlutterForge apps (`.flutterforge.json` at the
root); if a file named below is missing, say so rather than inventing it. `test/` mirrors `lib/`. For the code under test, read only the
flutter-architecture sections you need: reference.md → Repository Pattern
(error mapping) and → Async Lifecycle in Cubits (ordering, reset, close).

## What to write

A test is worth the regression it catches: before keeping one, name the
realistic bug it would fail on. A new test should fail on the code it guards
(break the code once to check).

| Kind | Where | Write it when | Covers |
| --- | --- | --- | --- |
| Flow | `features/<f>/<f>_flow_test.dart` | Always (`fgen` writes it) | The module's real registrations and route over a scripted fake data source |
| DI smoke | `core/di/service_locator_test.dart` | Every registration (`fgen` adds its lines) | Each type resolves; each route cubit resolves as a fresh instance (`expectFreshInstances<T>()`). The architecture test rejects singleton cubit registrations |
| Navigation | the feature's flow test | Route state must survive go, pop and go again | A real router round trip, not a module-level pump |
| Repository | `features/<f>/data/repositories/` | Real mapping or error classification | Mapped values; known errors, timeouts and malformed payloads becoming a typed `Failure` |
| Data source | `features/<f>/data/datasources/` | It parses, builds queries or decodes | Against a fake HTTP client or in-memory store, never the network |
| Domain service | `features/<f>/domain/services/` | It exists (a service with no rules should be deleted) | Every rule and its edges, with real models, no mocks |
| Cubit | `features/<f>/presentation/bloc/` | Branching, validation, ordering, retries, fallbacks or several sources | The transitions this cubit owns |
| App state | `app_state/` | Same bar as a cubit | Same as a cubit; fake the repositories/services it reads |
| Screen | `features/<f>/presentation/screens/` | A state renders non-trivially, or a user action does something | What each state renders; what each action calls |
| Shared mechanism | `core/` | Once, where defined | Exception mapper, `LatestRequestWins`, `localizeFailure` |

A cubit that only maps loading → repository → loaded/failure is forwarding
code: the flow test already covers it.

Do not write: tests of framework or config (theme brightness, "uses
Material 3"); tests that a widget or provider exists (a behavior test fails
anyway if it is missing); forwarding tests ("service delegates to
repository"); per-feature copies of shared mechanics; assertions on another
cubit's state.

## What to fake

| Test | Fake | Keep real |
| --- | --- | --- |
| Flow | The data source (scripted) | DI, router, repository, services, cubits, screen |
| Repository | The data source (mocktail or scripted) | Exception mapper |
| Cubit / app state | The repository **interface** (mocktail, or a hand-written fake to hold `Completer`s) | Domain services |
| Screen | The cubit: a fake with `pushState()`, or `MockCubit` + `whenListen` | Localization |

Domain services are never mocked: they are pure rules, so a mock re-states
the rule in the test and passes when the real rule breaks. Assert resulting
states, not `verify` calls on services.

## Working examples

Compiled and run on every gate; copy their shape. (The Counter files go away
with `./remove_counter.sh`; generated features follow the same patterns.)

| Pattern | File |
| --- | --- |
| Single-feature flow: `GetIt.asNewInstance()`, module + routes, router disposed via `addTearDown`; loading, error and retry in one scenario with a held retry response | `scripts/feature_templates/flow_test.dart.tpl` → every `fgen` feature's `<f>_flow_test.dart` |
| Cross-feature flow through `setupServiceLocator(...Override)`, `Completer`-held responses, unmount with a request in flight | `test/features/home/home_flow_test.dart` |
| Scripted data-source fake (shared fakes live in `test/support/`) | `test/support/fake_home_data_source.dart` |
| Repository mapping and failures | `test/features/home/data/repositories/home_repository_test.dart`; timeout and malformed-DTO cases: flutter-architecture reference.md → Repository Pattern |
| Cubit with its own rules, plus overlap, reset and close-in-flight with a `Completer` fake | `test/features/counter/presentation/bloc/counter_cubit_test.dart` (group `async lifecycle`) |
| Stale-result ordering (once, in core) | `test/core/bloc/latest_request_wins_test.dart` |
| Domain service | `test/features/counter/domain/services/counter_service_test.dart` |
| Fake cubit with `pushState()`, localized app shell | `test/features/home/presentation/screens/home_screen_test.dart` |

There is no shared `pumpApp` helper. Every widget test that reads
`AppLocalizations` pumps this shell (a bare `MaterialApp` throws):

```dart
MaterialApp(
  localizationsDelegates: appLocalizationsDelegates, // core/l10n/app_localization_delegates.dart
  supportedLocales: AppLocalizations.supportedLocales,
  locale: const Locale('en'),
  home: BlocProvider<XCubit>.value(value: fakeCubit, child: const XScreen()),
)
```

Assert text through the ARB key, not by calling production mapping:
`final AppLocalizations en = lookupAppLocalizations(const Locale('en'));`
then `find.text(en.failureNetwork)`. Which failure maps to which key is
tested once in `test/core/l10n/failure_localization_test.dart`.

## Rules

- **Never wait on the clock**: no `Future.delayed`/`sleep`, and no
  `pumpAndSettle` to wait for I/O. Clock waits are slow and flaky under the
  shared queue, and they hide the ordering you meant to test. Hold the
  response in a `Completer` and complete it when the test says so; use
  `pump(duration)` or `fakeAsync` for real timers. `pumpAndSettle` is fine
  for finishing animations (route transitions).
- **No global-state leaks**: full runs share one isolate per shard, so a
  leak fails some other file. `await getIt.reset()` in tearDown, restore
  `AppLogger`/`debugPrint` overrides, no static mutable state. A file that
  passes alone but fails in a full run leaks: fix it, or as a last resort add
  a `// ftest:isolate` line. (A `main` that returns a Future is not shared:
  ftest runs it in its own isolate. Prefer a synchronous `main` with
  `setUpAll` for async setup.)
- `Failure` has no user-facing message: assert its type in repository tests
  (`isA<FailureNetwork>()`), and the localized ARB text in screen/flow tests.
- Drive widget states with a fake cubit's `pushState()` or `MockCubit` +
  `whenListen`; never `emit()` from the test body. A fake that
  `implements XCubit` for a cubit using `LatestRequestWins` must add
  `with LatestRequestWins<XState>`.
- mocktail, not mockito (no codegen). `any()` on a custom type needs
  `registerFallbackValue` in `setUpAll`.
- Goldens: none ship. Add one only for a visual regression a behavior test
  cannot catch. Pixels differ across OSes and font setups, so generate and
  compare on one platform (the one CI runs); update with
  `./scripts/ftest.sh --update-goldens <file>`. Use `testWidgets` +
  `matchesGoldenFile` (no `testGoldens`, that is another package), fix the
  surface with `tester.binding.setSurfaceSize` and reset it in teardown.
  `ftest` runs golden files in their own isolate.

## Layout tests

Write one when a screen has real content that can overflow: long text or lists in
a row, a form, anything shown in several languages or at large text scale. Not
for a static page of one short line, and not as a substitute for a screen test
of behavior. `testLayout('Screen', () => widget)` from
`test/support/layout_matrix.dart` pumps it at 320x568, 390x844 (two languages),
a long-text language, text scale 1.5 and right-to-left, and fails on overflows
and layout assertions. Start the file with `// ftest:isolate`; give the screen
a fixed fake cubit (see `test/features/home/home_layout_test.dart`). Run with
`./scripts/flayout.sh [files]`: it names the screen, size, language and scale
that fail. A theme font that is not bundled fails the first test: bundle it, or
pass `fontCheck: false` knowing widths are approximate.

The `rtl*` profile is a fake RTL (the template language forced to
`TextDirection.rtl`) when the app supports no RTL language. It catches
overflows and widgets that need a `Directionality`; it does not catch
`EdgeInsets.only(left:)` or `Alignment.centerLeft`: use `EdgeInsetsDirectional`
and `AlignmentDirectional`. It is not an RTL review.

## Running

- Iterating: `./scripts/ftest.sh --changed` (the tests the git diff can
  affect: the feature's and its consumers'; the full suite when unsure, with
  the reason printed; `--changed=REF` compares with `git merge-base REF HEAD`)
  or `./scripts/ftest.sh <paths>`. `./scripts/fmap.sh
  <feature>` prints a feature's tests and a ready test command.
- Slow suite: `./scripts/ftest.sh --slowest[=N]` first; per-file compile
  usually dominates, so fewer files beat faster tests.
- Before finishing: `./scripts/fverify.sh --fix` (always the full gate; it
  refuses `--changed`).
