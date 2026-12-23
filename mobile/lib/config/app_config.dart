import 'package:shared_preferences/shared_preferences.dart';

class AppConfig {
  static const _apiUrlKey = 'qht_api_base_url';
  static const _themeKey = 'qht_theme_mode';
  static const _tokenKey = 'qht_access_token';
  static const defaultApiUrl = String.fromEnvironment('API_BASE_URL', defaultValue: '');

  static String normalizeUrl(String raw) {
    return raw.trim().replaceAll(RegExp(r'/+$'), '');
  }

  static String validateApiUrl(String raw) {
    final clean = normalizeUrl(raw);
    if (clean.isEmpty) {
      throw const FormatException('API adresi boş olamaz.');
    }
    final uri = Uri.tryParse(clean);
    if (uri == null || !uri.hasScheme || uri.host.isEmpty) {
      throw const FormatException('Geçerli bir URL girin (örn. https://api.alanadiniz.com).');
    }
    final isLocal = uri.host == 'localhost' || uri.host == '127.0.0.1' || uri.host == '::1';
    if (uri.scheme == 'https' || (uri.scheme == 'http' && isLocal)) {
      return clean;
    }
    throw const FormatException('Güvenlik için yalnızca HTTPS API adreslerine izin verilir.');
  }

  static Future<String> loadApiUrl() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = normalizeUrl(prefs.getString(_apiUrlKey) ?? defaultApiUrl);
    if (saved.isEmpty) return '';
    try {
      return validateApiUrl(saved);
    } catch (_) {
      await prefs.remove(_apiUrlKey);
      return '';
    }
  }

  static Future<String> saveApiUrl(String url) async {
    final clean = validateApiUrl(url);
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
