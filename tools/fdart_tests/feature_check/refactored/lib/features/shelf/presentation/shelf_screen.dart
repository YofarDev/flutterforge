import 'package:material_ui/material_ui.dart';

import '../../../core/l10n/generated/app_localizations.dart';
import '../../../core/router/route_constants.dart';
import '../data/shelf_store.dart';

/// The localizations arrive as a field and are also copied to a local variable:
/// both forms must be recognised as uses of the generated class.
class ShelfScreen extends StatelessWidget {
  const ShelfScreen({super.key, required this.l10n, required this.store});

  final AppLocalizations l10n;
  final IShelfStore store;

  @override
  Widget build(BuildContext context) {
    final AppLocalizations strings = l10n;
    return Scaffold(
      appBar: AppBar(title: Text(l10n.shelfTitle)),
      body: Center(child: Text(strings.shelfCount(store.load().length))),
      floatingActionButton: FloatingActionButton(
        onPressed: () => Navigator.of(context).pushNamed(Routes.home),
        child: const Icon(Icons.home),
      ),
    );
  }
}
