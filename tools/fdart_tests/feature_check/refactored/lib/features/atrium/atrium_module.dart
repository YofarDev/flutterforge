import 'package:flutter/widgets.dart';
import 'package:get_it/get_it.dart';
import 'package:go_router/go_router.dart';

/// Stands in for the feature's service: the smoke test resolves it.
class AtriumPlaza {
  const AtriumPlaza();
}

/// A register function that is only ever tear-off referenced (a list of
/// register functions is iterated by setupServiceLocator).
void registerAtriumFeature(GetIt getIt) {
  getIt.registerLazySingleton<AtriumPlaza>(AtriumPlaza.new);
}

/// A routes function returning a single `StatefulShellRoute`, not a list: it is
/// reached through a list of tear-offs in the router. Mentions [Routes.nope],
/// which this file does not import: a doc comment is not a use.
StatefulShellRoute atriumRoutes(GetIt getIt) => StatefulShellRoute.indexedStack(
  builder: (BuildContext context, GoRouterState state, StatefulNavigationShell shell) => shell,
  branches: <StatefulShellBranch>[
    StatefulShellBranch(
      routes: <RouteBase>[
        GoRoute(
          path: '/atrium',
          builder: (BuildContext context, GoRouterState state) => const SizedBox.shrink(),
        ),
      ],
    ),
  ],
);
