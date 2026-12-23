import 'package:shared_preferences/shared_preferences.dart';

class AppConfig {
  static const _apiUrlKey = 'qht_api_base_url';
  static const _themeKey = 'qht_theme_mode';
  static const _tokenKey = 'qht_access_token';
  static const defaultApiUrl = String.fromEnvironment('API_BASE_URL', defaultValue: '');

  static String normalizeUrl(String raw) {
    return raw.trim().replaceAll(RegExp(r'/+$'), '');
  }

  static Future<String> loadApiUrl() async {
    final prefs = await SharedPreferences.getInstance();
    return normalizeUrl(prefs.getString(_apiUrlKey) ?? defaultApiUrl);
  }

  static Future<String> saveApiUrl(String url) async {
    final clean = normalizeUrl(url);
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_apiUrlKey, clean);
    return clean;
  }

  static Future<String> loadThemePref() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(_themeKey) ?? 'system';
  }

  static Future<void> saveThemePref(String mode) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_themeKey, mode);
  }

  static Future<String?> loadToken() async {
    final prefs = await SharedPreferences.getInstance();
    final t = prefs.getString(_tokenKey);
    return (t != null && t.isNotEmpty) ? t : null;
  }

  static Future<void> saveToken(String? token) async {
    final prefs = await SharedPreferences.getInstance();
    if (token == null || token.isEmpty) {
      await prefs.remove(_tokenKey);
    } else {
      await prefs.setString(_tokenKey, token);
    }
  }
}
