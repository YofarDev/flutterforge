import 'dart:convert';
import 'dart:ui' as ui;

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:my_flutter_app/core/l10n/app_localization_delegates.dart';
import 'package:my_flutter_app/core/l10n/generated/app_localizations.dart';
import 'package:my_flutter_app/core/theme/app_theme.dart';

/// Layout matrix: pumps one screen under several window sizes, languages,
/// text scales and directions, and fails on what Flutter reports (overflows,
/// layout assertions).
///
/// Start the test file with `// ftest:isolate` (font loading changes state
/// for the whole isolate) and run it with `./scripts/flayout.sh`:
///
/// ```dart
/// // ftest:isolate
/// import '../../support/layout_matrix.dart';
///
/// void main() {
///   testLayout('SettingsScreen', () => const SettingsScreen());
/// }
/// ```
///
/// Widths are measured with the font the theme selects (every family in
/// `FontManifest.json` is loaded). If the theme font is not bundled the first
/// test of the file fails; pass `fontCheck: false` to accept approximate
/// widths (apps that use a platform font on purpose).
///
/// The `rtl*` profile is a fake RTL: when no right-to-left language is
/// supported it forces `TextDirection.rtl` on the template language. It
/// catches overflows and assertions from widgets that need a Directionality.
/// It does NOT catch `EdgeInsets.only(left: 16)` or `Alignment.centerLeft`,
/// which render without an error: prefer `EdgeInsetsDirectional` and
/// `AlignmentDirectional`. It is a robustness check, not an RTL review.
class LayoutProfile {
  const LayoutProfile({
    required this.size,
    required this.locale,
    this.textScale = 1.0,
    this.rtl = false,
    this.fakeRtl = false,
  });

  /// Logical size in pixels (the device pixel ratio is forced to 1.0).
  final Size size;
  final Locale locale;
  final double textScale;

  /// The profile's direction is right-to-left (real or [fakeRtl]).
  final bool rtl;

  /// RTL forced on a left-to-right language (see the class doc of the file).
  final bool fakeRtl;

  /// `320x568 en x1.0`, with ` rtl` or ` rtl*` (fake) appended for RTL.
  String get label {
    final String direction = rtl ? (fakeRtl ? ' rtl*' : ' rtl') : '';
    return '${size.width.toInt()}x${size.height.toInt()} '
        '${locale.toLanguageTag()} x${textScale.toStringAsFixed(1)}'
        '$direction';
  }

  /// Compact, standard, long text, accessibility and rtl, resolved against
  /// [AppLocalizations.supportedLocales]. Profiles that resolve to the same
  /// combination appear once.
  static List<LayoutProfile> get defaults {
    final List<Locale> supported = AppLocalizations.supportedLocales;
    final Locale template = supported.firstWhere(
      (Locale l) => l.languageCode == 'en',
      orElse: () => supported.first,
    );
    final Locale second = supported.firstWhere(
      (Locale l) => l.languageCode != template.languageCode,
      orElse: () => template,
    );
    final Locale longText = _firstSupported(
      const <String>[
        'de', 'fi', 'nl', 'ru', 'pt', 'fr', 'es', 'it', //
      ],
      supported,
      second,
    );
    final Locale? rtlLocale = _firstSupportedOrNull(const <String>[
      'ar', 'he', 'fa', 'ur', //
    ], supported);

    final List<LayoutProfile> all = <LayoutProfile>[
      LayoutProfile(size: const Size(320, 568), locale: template),
      LayoutProfile(size: const Size(390, 844), locale: second),
      LayoutProfile(size: const Size(360, 740), locale: longText),
      LayoutProfile(
        size: const Size(390, 844),
        locale: template,
        textScale: 1.5,
      ),
      LayoutProfile(
        size: const Size(390, 844),
        locale: rtlLocale ?? template,
        rtl: true,
        fakeRtl: rtlLocale == null,
      ),
    ];
    final Set<String> seen = <String>{};
    return <LayoutProfile>[
      for (final LayoutProfile p in all)
        if (seen.add(p.label)) p,
    ];
  }

  static Locale? _firstSupportedOrNull(
    List<String> preferred,
    List<Locale> supported,
  ) {
    for (final String code in preferred) {
      for (final Locale l in supported) {
        if (l.languageCode == code) return l;
      }
    }
    return null;
  }

  static Locale _firstSupported(
    List<String> preferred,
    List<Locale> supported,
    Locale fallback,
  ) => _firstSupportedOrNull(preferred, supported) ?? fallback;
}

/// Declares one `testWidgets` per profile, named `'<subject> [<label>]'`.
///
/// [build] returns the screen (wrapped in its providers); the app's real theme
/// and localization delegates are applied around it. [interact] runs after the
/// first settle, then the screen is pumped again. Pass `settle: false` for
/// screens with endless animations (one frame is pumped instead).
void testLayout(
  String subject,
  Widget Function() build, {
  List<LayoutProfile>? profiles,
  Future<void> Function(WidgetTester tester)? interact,
  bool settle = true,
  bool fontCheck = true,
}) {
  setUpAll(loadAppFonts);
  for (final LayoutProfile profile in profiles ?? LayoutProfile.defaults) {
    testWidgets('$subject [${profile.label}]', (WidgetTester tester) async {
      tester.view.physicalSize = profile.size;
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      String? themeFont;
      await tester.pumpWidget(
        MaterialApp(
          debugShowCheckedModeBanner: false,
          theme: AppTheme.lightTheme,
          localizationsDelegates: appLocalizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          locale: profile.locale,
          builder: (BuildContext context, Widget? child) {
            themeFont = Theme.of(context).textTheme.bodyMedium?.fontFamily;
            final MediaQueryData media = MediaQuery.of(context);
            Widget content = MediaQuery(
              data: media.copyWith(
                textScaler: TextScaler.linear(profile.textScale),
              ),
              child: child!,
            );
            if (profile.fakeRtl) {
              content = Directionality(
                textDirection: ui.TextDirection.rtl,
                child: content,
              );
            }
            return content;
          },
          home: build(),
        ),
      );
      if (fontCheck) _checkThemeFont(themeFont);
      await _settle(tester, settle);
      if (interact != null) {
        await interact(tester);
        await _settle(tester, settle);
      }
    });
  }
}

Future<void> _settle(WidgetTester tester, bool settle) async {
  if (!settle) {
    await tester.pump();
    return;
  }
  try {
    await tester.pumpAndSettle(
      const Duration(milliseconds: 100),
      EnginePhase.sendSemanticsUpdate,
      const Duration(seconds: 5),
    );
  } on FlutterError catch (e) {
    if (e.message.contains('pumpAndSettle timed out')) {
      fail(
        'the screen did not settle within 5 s: pass settle: false for '
        'screens with endless animations.',
      );
    }
    rethrow;
  }
}

final Set<String> _loadedFamilies = <String>{};
Future<void>? _fontsLoading;

/// Registers every family of `FontManifest.json` (once per isolate), so text
/// is measured with the fonts the app really ships instead of the test font.
Future<void> loadAppFonts() => _fontsLoading ??= _loadAppFonts();

Future<void> _loadAppFonts() async {
  TestWidgetsFlutterBinding.ensureInitialized();
  final String manifest;
  try {
    manifest = await rootBundle.loadString('FontManifest.json');
  } on FlutterError {
    return; // No bundled fonts: the font check then names the theme's font.
  }
  final List<dynamic> families = json.decode(manifest) as List<dynamic>;
  for (final dynamic entry in families) {
    final Map<String, dynamic> family = entry as Map<String, dynamic>;
    final String name = family['family'] as String;
    final FontLoader loader = FontLoader(name);
    for (final dynamic font in family['fonts'] as List<dynamic>) {
      final String asset = (font as Map<String, dynamic>)['asset'] as String;
      loader.addFont(rootBundle.load(asset));
    }
    await loader.load();
    _loadedFamilies.add(name);
  }
}

void _checkThemeFont(String? family) {
  if (family == null) return;
  final bool loaded = _loadedFamilies.any(
    (String f) => f == family || family.endsWith('/$f'),
  );
  if (!loaded) {
    fail(
      "layout tests would measure with the test font: the theme's font "
      "'$family' is not bundled. Set ThemeData.fontFamily to a bundled "
      'family, or pass fontCheck: false to accept approximate widths.',
    );
  }
}
