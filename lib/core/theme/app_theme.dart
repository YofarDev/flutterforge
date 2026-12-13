import 'package:material_ui/material_ui.dart';

/// App theme configuration (Material 3).
/// Customize seedColor and other properties here.
class AppTheme {
  AppTheme._();

  /// Bundled font (assets/fonts/Inter, declared in pubspec.yaml). Layout tests
  /// measure text with the font the theme selects.
  static const String _fontFamily = 'Inter';

  /// Light theme configuration.
  ///
  /// Use this for light mode theming.
  static ThemeData get lightTheme {
    return ThemeData(
      useMaterial3: true,
      brightness: Brightness.light,
      fontFamily: _fontFamily,
      colorScheme: ColorScheme.fromSeed(
        seedColor: Colors.blue,
        brightness: Brightness.light,
      ),
    );
  }

  /// Dark theme configuration.
  ///
  /// Use this for dark mode theming.
  static ThemeData get darkTheme {
    return ThemeData(
      useMaterial3: true,
      brightness: Brightness.dark,
      fontFamily: _fontFamily,
      colorScheme: ColorScheme.fromSeed(
        seedColor: Colors.blue,
        brightness: Brightness.dark,
      ),
    );
  }
}
