---
name: "flutter-bloc-provider"
description: "Use only when diagnosing or fixing a 'Could not find Provider' runtime error, when writing dialog/bottom sheet code that needs a cubit, or when using Navigator.push (not go_router) with a cubit. For all other cubit/BLoC work, use flutter-architecture instead."
---

# Flutter BLoC/Cubit provider boundaries

Goal: no `Could not find the correct Provider<XCubit> above this Widget`.
Rule: provide the cubit **above** the consuming subtree, and choose on purpose
between a new instance and the existing one. A pushed route, dialog or bottom
sheet is a new boundary: a parent route's provider is not visible there.

| Cubit scope | Where to provide |
|-------------|------------------|
| App-wide (auth, theme, locale) | App composition root (`app.dart`), resolved from `getIt` |
| Route-specific | `GoRoute` builder in the feature module (`<f>Routes(getIt)`), resolved from `getIt` |
| Pushed route (`Navigator.push`) | Cubit factory supplied by a composition root, injected via constructor |
| Dialog / bottom sheet | Inside the `showDialog` / `showModalBottomSheet` builder |
| Reuse an existing cubit | `BlocProvider.value(value: context.read<X>(), ...)` in the new subtree |
| Local subtree only | `BlocProvider` + `Builder` so consumers get a context below it |

**Locator policy:** `getIt` is resolved only in the composition roots —
`service_locator.dart`, `app.dart`, `app_router.dart` and each
`lib/features/<f>/<f>_module.dart` (enforced by `test/architecture_test.dart`).
Feature presentation code receives cubits or cubit factories through
constructors. Never make a feature cubit app-wide just to silence a provider
error.

## Pushed route with a new instance

The module resolves `getIt` and injects a factory; the pushed-screen builder
never touches `getIt`:

```dart
// home_module.dart (composition root)
GoRoute(
  path: Routes.home,
  builder: (BuildContext context, GoRouterState state) => HomeScreen(
    detailCubitFactory: (String detailId) => getIt<DetailCubit>(param1: detailId),
  ),
)

// HomeScreen (feature code)
final DetailCubit Function(String detailId) detailCubitFactory;

void _openDetails(BuildContext context, String detailId) {
  Navigator.push(
    context,
    MaterialPageRoute<void>(
      builder: (_) => BlocProvider<DetailCubit>(
        create: (_) => detailCubitFactory(detailId)..load(),
        child: const DetailScreen(),
      ),
    ),
  );
}
```

## Dialog reusing the existing instance

```dart
showDialog<void>(
  context: context,
  builder: (_) => BlocProvider<AuthCubit>.value(
    value: context.read<AuthCubit>(),
    child: const ConfirmLogoutDialog(),
  ),
);
```

Read `context.read<T>()` before any `await` (the
`use_build_context_synchronously` lint flags the rest). Broader structure and
DI: ../flutter-architecture/SKILL.md.
