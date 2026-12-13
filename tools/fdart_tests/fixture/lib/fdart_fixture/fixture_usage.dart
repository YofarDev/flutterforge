// Fixture for tools/fdart_tests: every form of reference that
// `fstr.sh --rename fixtureTitle ...` and `--rename fixtureCount ...` must
// handle. `__APP__` (test file only) is replaced by the app's package name.
import 'package:flutter/widgets.dart';

import '../core/l10n/generated/app_localizations.dart';
import '../core/l10n/generated/app_localizations_en.dart';
import 'other_localizations.dart' as other;

/// Getter through a local variable.
String viaLocal(BuildContext context) {
  final AppLocalizations l10n = AppLocalizations.of(context);
  return l10n.fixtureTitle;
}

/// Getter and method through `AppLocalizations.of(context)`.
String viaOf(BuildContext context) =>
    '${AppLocalizations.of(context).fixtureTitle} ${AppLocalizations.of(context).fixtureCount(2)}';

/// Getter, method with a placeholder and tear-off through a field.
class HoldsL10n {
  HoldsL10n(this.l10n);

  final AppLocalizations l10n;

  String title() => l10n.fixtureTitle;

  String count(int n) => l10n.fixtureCount(n);

  String Function(int) get countTearOff => l10n.fixtureCount;
}

/// The member as overridden in a generated subclass.
String viaGeneratedSubclass() =>
    AppLocalizationsEn().fixtureTitle + AppLocalizationsEn().fixtureCount(1);

/// The other `AppLocalizations`: must stay as it is.
String viaOtherClass(other.AppLocalizations o) => o.fixtureTitle + o.fixtureCount(1);

/// A `dynamic` receiver: listed "to check by hand", never edited.
String viaDynamic(dynamic d) => (d.fixtureTitle as String) + (d.fixtureCount(1) as String);

/// A string literal equal to a key: listed, never edited.
const String titleKeyName = 'fixtureTitle';
