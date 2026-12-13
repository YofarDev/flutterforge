---
name: "flutter-architecture"
description: "Architecture rules and workflow for Flutter apps built from the FlutterForge template: feature layout (presentation/domain/data, public barrels), get_it wiring in service_locator.dart and feature modules, Cubit/BLoC state with freezed, Either<Failure, T> repositories, and the architecture-test + fgen/fverify gate. Use whenever adding or changing a feature, cubit, repository, route or DI registration, refactoring code that touches more than one feature, or when the user mentions clean architecture, BLoC patterns or dependency injection while changing code, even if they don't say 'architecture'. For deep audits, architecture reviews or migration plans, use flutter-audit; for widget-only cleanups with no state, routing or DI change, flutter-widget-refactor; for a 'Could not find Provider' error or a cubit in a dialog/sheet, flutter-bloc-provider."
---

# Flutter Architecture & Coding Standards

Core rules. Details, long examples and rationale live in
[reference.md](reference.md) (contents at its top; read the section you need)
and [examples.md](examples.md) (routing, before/after corrections).

**Scope.** Written for apps generated from FlutterForge: `scripts/fgen.sh`,
`scripts/fverify.sh`, `lib/core/bloc/latest_request_wins.dart`,
`lib/core/errors/exception_mapper.dart` and `test/architecture_test.dart` ship
with them, and `.flutterforge.json` at the root marks such an app. Without
that marker, apply the rules, say which tools are missing, and don't recreate
them unless asked. If the marker is there but a tool or file named here is
not, the app predates this skill: say so and suggest flutterforge-upgrade.

## Quick Reference

| Task | Standard |
|------|----------|
| Layers | `presentation → domain ← data`; dependencies point inward only |
| New feature | `./scripts/fgen.sh name [--with-service] [--with-dto]` — scaffolds, wires, tests |
| Cross-feature | Import only the other feature's barrel `lib/features/<f>/<f>.dart` |
| DI | `get_it`; app-wide in `service_locator.dart`, per feature in `<f>_module.dart` |
| State | Cubit by default; BLoC when events/concurrency transformers clarify the flow |
| State shape | Union state for load lifecycles; flat `copyWith` state for interactive state |
| Models | `freezed` (annotation 3 / generator 4: `sealed`/`abstract` classes; the generated `when`/`map` and Dart `switch` both work), only in a `models/` or `bloc/` folder (`build.yaml` limits codegen there) |
| Errors | Repos return `Either<Failure, T>` (fpdart); unknown exceptions → `mapExceptionToFailure` |
| Reads in cubits | `LatestRequestWins` mixin (`core/bloc/`) — never hand-rolled request ids |
| Cubit deps | Cubits never depend on cubits — share a domain service |
| Gate | `./scripts/fverify.sh --fix` before finishing |

## Structure

```
lib/
├── main.dart              # await setupServiceLocator(); runApp(...) — nothing else
├── app.dart               # MaterialApp.router + app-scoped providers
├── core/
│   ├── bloc/              # LatestRequestWins
│   ├── di/service_locator.dart   # app-wide registrations + one call per feature module
│   ├── router/            # app_router.dart (spreads module routes), route_constants.dart
│   ├── errors/ l10n/ models/ theme/ utils/
└── features/<f>/
    ├── <f>.dart           # public barrel: domain models/contracts/services only
    ├── <f>_module.dart    # registerXFeature(GetIt, {overrides}) + xRoutes(GetIt)
    ├── data/              # datasources/, models/ (DTOs), repositories/ (impls)
    ├── domain/            # models/, repositories/ (interfaces), services/
    └── presentation/      # bloc/, screens/, widgets/
```

`core/` is infrastructure, not a dumping ground: shared *business* logic gets
its own feature/module with a barrel. Extract a package only when it has a
stable API or is reused across apps.

App-wide state used by several features (a wallet, session or progress cubit
read by many screens) lives in `lib/app_state/`: it may import `core/` and
feature public barrels only, is provided from `app.dart`, and only presentation
code, other app state and the composition roots may import it (never domain,
data or core). A cubit used by one feature stays in that feature.

## Wiring

- **Registration** happens only in `service_locator.dart` (app-wide
  infrastructure) and feature modules. A module receives the `GetIt`, registers
  its data source (with an optional override for tests), repository, services
  and cubits, and returns its routes. `fgen` inserts new modules at the
  `// fgen:` markers; keep those markers.
- **Resolution** (`getIt<T>()`) happens only in composition roots: `app.dart`,
  `app_router.dart`, `service_locator.dart`, feature modules (route builders).
  Everything else gets dependencies through constructors.
- **Lifetimes:** `registerLazySingleton` for data sources, repositories and
  shared services; `registerFactory`/`registerFactoryParam` for cubits.
- **Provider scope:** the route builder provides a screen's cubit
  (`BlocProvider(create: (_) => getIt<XCubit>()..load())`); screens only
  consume. App-wide providers only for truly app-wide state.
- **Cubits never depend on cubits** (fields, constructor args, or a service
  holding a cubit, even via an interface). Coordination goes in a domain
  service both depend on; service → UI signals go through a stream the cubit
  subscribes to. See reference.md → Service → UI Communication.

```dart
// ❌ second wiring layer, cubit-to-cubit coupling
BlocProvider(create: (context) => MyCubit(repo: getIt<MyRepo>(), other: context.read<OtherCubit>()))
// ✅ resolved from DI, coordination via a domain service
BlocProvider(create: (_) => getIt<MyCubit>()..load())
```

## State

```dart
@freezed
sealed class ProfileState with _$ProfileState {
  const factory ProfileState.initial() = _Initial;
  const factory ProfileState.loading() = _Loading;
  const factory ProfileState.loaded(Profile profile) = _Loaded;
  const factory ProfileState.failure({required Failure failure}) = _Failure;
}
// UI: exhaustive state.when(...); failure text = localizeFailure(l10n, failure)
```

Compiled, tested examples: `lib/features/home/` (union state, repository
straight from the cubit) and `lib/features/counter/` (flat state, real domain
service, write policy), while the Counter demo has not been removed.

- A screen that loads data **must** expose a failure state — never swallow an
  error branch. The state carries the typed `Failure`, never a message string;
  diagnostic text is for logs only.
- Don't mix idioms in one screen. Split cubits along user-visible state
  boundaries, not SRP micro-splits (reference.md → Cubit Sizing).
- Listeners: one `BlocListener` is fine, several → `MultiBlocListener`, never
  nested. Navigate from listeners, never from `build()`. `BlocBuilder` wraps
  only what needs the state.

## Repositories and errors

```dart
Future<Either<Failure, User>> login(String email, String password) async {
  try {
    final AuthDto dto = await _api.login(email: email, password: password);
    return Right<Failure, User>(dto.toDomain()); // conversion inside the try
  } on ApiException catch (e) {
    return Left<Failure, User>(_mapApiException(e)); // known errors first
  } catch (e, st) {
    return Left<Failure, User>(mapExceptionToFailure(e, stackTrace: st, tag: 'AuthRepository'));
  }
}
```

Nothing escapes the `Either` contract; `mapExceptionToFailure` logs once at
this boundary. Full example and its tests: reference.md → Repository Pattern.

## Async in cubits

- Reads: `with LatestRequestWins<S>` and `runLatest(request, onStart: ...,
  onResult: ...)` — stale results and post-close results are dropped (not
  cancelled). Tested once in core; don't re-test it per cubit.
- Every `emit` after an `await` is guarded by `isClosed` (the mixin does it
  for reads). Writes and resets need their own explicit policy (see
  `lib/features/counter/presentation/bloc/counter_cubit.dart` and
  reference.md → Async Lifecycle).
- Capture `context.read<T>()` before an `await`; cancel owned subscriptions
  and await the cancellation in `close()`; never dispose shared services from
  a cubit.

## Adding or changing a feature

How much structure a screen gets:
- A screen that belongs to an existing flow joins that feature: a new route in
  its module and its own screen file, no new feature.
- A standalone page with no data (help, legal, about) gets a module with its
  route, a localized screen and a test of its one useful action: no
  repository, model or cubit. `./scripts/fgen.sh <name> --screen-only`
  generates it (module routes, screen, flow test; no DI registration).
- A feature that reads or writes data gets the default scaffold below.

1. New feature → `./scripts/fgen.sh` (lean by default; `--with-dto` only for a
   real transport schema, `--with-service` only for real shared rules — a
   forwarding service must grow logic or be deleted). Several features in one
   task: `./scripts/fgen.sh --batch features.yaml` (`features:` items with
   `name`, `screen_only`, `service`, `dto`) wires and generates once. Batch
   only the features this task implements; nothing is rolled back after
   publication, so after a failure run `./scripts/fgen.sh --check`.
2. Design the state first; define the repository interface before the impl.
   New user-facing strings: `./scripts/fstr.sh key "French" "English"`.
3. Run codegen after touching freezed/JSON classes or ARB files:
   `./scripts/fcodegen.sh` (`--models`, `--l10n`; one summary line, the log
   path on failure).
4. Another feature's data needed? Import its barrel; if the barrel lacks it,
   export the domain contract there — never reach into `data/`/`presentation/`.
5. Split a file when it has more than one reason to change, not by line count.
   After moving or splitting files, `./scripts/fimp.sh` (preview, then
   `--apply`) repairs broken imports.
6. Tests: the flow test `fgen` wrote; add others only where the
   flutter-testing matrix says so (real mapping, rules, interactions).
7. Before finishing: each abstraction has a responsibility you can name;
   names use the product's vocabulary (no surviving `getData` or generic
   names such as item or data); comments explain non-obvious decisions, not operations; each test
   protects a behaviour that could regress; scaffold leftovers are deleted;
   and a real path through the app reaches the new screen.
8. After a refactor that touches wiring (modules, DI, router, route constants,
   renamed or moved files): `./scripts/fgen.sh --check` (every feature; `✗`
   fails, `!` is a warning). Then `./scripts/fverify.sh --fix`; keep `test/architecture_test.dart` green.

## Changing existing code

Orient with `./scripts/fmap.sh` (one line per feature: routes, wiring,
layers, barrel dependencies) before opening files; `./scripts/fmap.sh <feature>
--api` prints a feature's public contracts instead of reading its barrel and files.
Apply these rules to the code you touch; don't migrate neighbouring code that
works. Name the violations you saw but left. A migration across several
features is a plan, not a side effect: hand it to flutter-audit.

## Enforced vs review guidance

`test/architecture_test.dart` enforces imports and placement: layer direction,
domain purity, feature boundaries and barrels, file locations, `app_state/`
access, stored cubit fields, where get_it is used, and that Cubits/Blocs are
registered as factories (app-wide ones belong in `lib/app_state/`). When it fails, read its
message: it names the rule, file and line (full list: reference.md →
Executable Rules). It cannot see naming, cubit sizing, listener nesting,
rebuild scope, lifetimes of non-Bloc types, or a cubit passed through an
interface: those are
yours to check. Add a negative test with any new rule.
