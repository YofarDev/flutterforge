import 'package:__APP__/core/l10n/generated/app_localizations_en.dart';
import 'package:__APP__/fdart_fixture/fixture_usage.dart';
import 'package:__APP__/fdart_fixture/other_localizations.dart' as other;
import 'package:flutter_test/flutter_test.dart';

/// A test double outside the generated folder: its overrides are renamed with
/// the key, like every reference to it.
class FakeL10n extends AppLocalizationsEn {
  @override
  String get fixtureTitle => 'stub title';

  @override
  String fixtureCount(Object count) => 'stub $count';
}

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

  test('a test double overriding the keys is renamed too', () {
    final FakeL10n fake = FakeL10n();

    expect(fake.fixtureTitle, 'stub title');
    expect(fake.fixtureCount(2), 'stub 2');
    expect(HoldsL10n(fake).countTearOff(5), 'stub 5');
  });

  test('the other AppLocalizations keeps its own members', () {
    expect(viaOtherClass(other.AppLocalizations()), 'other titleother 1');
  });
}
