import 'package:flutter/material.dart';

/// Dawnlist house colours. Teal ground, gold figure, cream paper.
/// Matches brand-dawnlist/mark-tile.svg.
class Dawn {
  static const Color teal = Color(0xFF1E4B45);
  static const Color tealDark = Color(0xFF163833);
  static const Color gold = Color(0xFFC98A3F);
  static const Color cream = Color(0xFFF0ECE4);
  static const Color paper = Color(0xFFFAF8F4);
  static const Color ink = Color(0xFF1C1C1C);
  static const Color mute = Color(0xFF5C635F);
  static const Color line = Color(0xFFD9D3C8);
  static const Color reject = Color(0xFF8A4A3B);
  static const Color accept = Color(0xFF2F6B4F);

  static ThemeData theme() {
    final scheme = ColorScheme.fromSeed(
      seedColor: teal,
      brightness: Brightness.light,
      primary: teal,
      onPrimary: cream,
      secondary: gold,
      surface: paper,
    );
    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: cream,
      appBarTheme: const AppBarTheme(
        backgroundColor: teal,
        foregroundColor: cream,
        elevation: 0,
      ),
      navigationRailTheme: const NavigationRailThemeData(
        backgroundColor: teal,
        selectedIconTheme: IconThemeData(color: gold),
        unselectedIconTheme: IconThemeData(color: cream),
        selectedLabelTextStyle: TextStyle(
          color: gold,
          fontWeight: FontWeight.w600,
        ),
        unselectedLabelTextStyle: TextStyle(color: cream),
        indicatorColor: Color(0x332C2C2C),
      ),
      cardTheme: CardThemeData(
        color: paper,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(12),
          side: const BorderSide(color: line),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: teal,
          foregroundColor: cream,
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: paper,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(8)),
      ),
    );
  }
}
