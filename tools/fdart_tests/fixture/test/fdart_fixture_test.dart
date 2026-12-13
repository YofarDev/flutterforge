import 'package:__APP__/core/l10n/generated/app_localizations_en.dart';
import 'package:__APP__/fdart_fixture/fixture_usage.dart';
import 'package:__APP__/fdart_fixture/other_localizations.dart' as other;
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('the renamed keys still resolve in the app and its tests', () {
    final AppLocalizationsEn l10n = AppLocalizationsEn();
    final HoldsL10n holder = HoldsL10n(l10n);

    expect(holder.title(), 'Fixture title');
    expect(holder.count(3), '3 fixture items');
    expect(holder.countTearOff(4), '4 fixture items');
    expect(viaGeneratedSubclass(), 'Fixture title1 fixture items');
    expect(l10n.fixtureTitle, 'Fixture title');
  });

  test('the other AppLocalizations keeps its own members', () {
    expect(viaOtherClass(other.AppLocalizations()), 'other titleother 1');
  });
}
