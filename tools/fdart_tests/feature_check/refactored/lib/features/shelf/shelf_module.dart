import 'package:flutter/widgets.dart';
import 'package:get_it/get_it.dart';
import 'package:go_router/go_router.dart';

import '../../core/l10n/generated/app_localizations.dart';
import 'data/shelf_store.dart';
import 'presentation/shelf_screen.dart';

/// A feature refactored away from the scaffold: extra named arguments, no
/// placeholder data source, renamed files, a custom route path, localized text
/// handed to the screen as a field. `fgen --check` must accept all of it.
void registerShelfFeature(
  GetIt getIt, {
  IShelfStore? store,
  bool verbose = false,
  Duration timeout = const Duration(seconds: 3),
}) {
  getIt.registerLazySingleton<IShelfStore>(
    () => store ?? ShelfStore(verbose: verbose, timeout: timeout),
  );
}

List<RouteBase> shelfRoutes(GetIt getIt) => <RouteBase>[
  GoRoute(
    path: '/library/shelves',
    name: 'Shelves',
    builder: (BuildContext context, GoRouterState state) => ShelfScreen(
      l10n: AppLocalizations.of(context),
      store: getIt<IShelfStore>(),
    ),
  ),
];
