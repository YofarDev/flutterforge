import 'package:material_ui/material_ui.dart';

import '../../../../core/l10n/generated/app_localizations.dart';

/// Standalone page with no data: a localized title and body, no cubit. Add a
/// cubit and a repository (fgen without --screen-only) once it loads data.
class {{FEATURE_PASCAL}}Screen extends StatelessWidget {
  const {{FEATURE_PASCAL}}Screen({super.key});

  @override
  Widget build(BuildContext context) {
    final AppLocalizations l10n = AppLocalizations.of(context);

    return Scaffold(
      appBar: AppBar(title: Text(l10n.{{L10N_TITLE_KEY}})),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Text(l10n.{{L10N_BODY_KEY}}),
      ),
    );
  }
}
