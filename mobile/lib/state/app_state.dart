import 'package:flutter/material.dart';
import '../config/app_config.dart';
import '../services/api_client.dart';
import '../services/device_service.dart';
import '../services/feedback_audio_service.dart';

class AppState extends ChangeNotifier {
  final DeviceService _deviceService = DeviceService();
  final FeedbackAudioService audioService;

  ThemeMode _themeMode = ThemeMode.system;
  String _apiUrl = '';
  String _deviceId = '';
  String? _token;
  Map<String, dynamic>? _user;
  List<Map<String, dynamic>> _memberships = [];
  String? _activeMerchantId;
  bool _initialized = false;

  AppState({FeedbackAudioService? audioService})
      : audioService = audioService ?? FeedbackAudioService();

  ThemeMode get themeMode => _themeMode;
  String get apiUrl => _apiUrl;
  String get deviceId => _deviceId;
  String? get token => _token;
  Map<String, dynamic>? get user => _user;
  List<Map<String, dynamic>> get memberships => _memberships;
  String? get activeMerchantId => _activeMerchantId;
  bool get initialized => _initialized;
  bool get isLoggedIn => _token != null && _user != null;

  Map<String, dynamic>? get activeMembership {
    if (_activeMerchantId == null) return null;
    for (final m in _memberships) {
      if (m['merchant_id'] == _activeMerchantId) return m;
    }
    return null;
  }

  ApiClient get api => ApiClient(baseUrl: _apiUrl, deviceId: _deviceId, token: _token);

  Future<void> init() async {
    final themePref = await AppConfig.loadThemePref();
    _themeMode = _parseThemeMode(themePref);
    _apiUrl = await AppConfig.loadApiUrl();
    _deviceId = await _deviceService.getOrCreateDeviceId();
    _token = await AppConfig.loadToken();
    if (_token != null && _apiUrl.isNotEmpty) {
      try {
        await refreshMe();
      } catch (_) {
        await logout();
      }
    }
    _initialized = true;
    notifyListeners();
  }

  ThemeMode _parseThemeMode(String raw) {
    switch (raw) {
      case 'light':
        return ThemeMode.light;
      case 'dark':
        return ThemeMode.dark;
      default:
        return ThemeMode.system;
    }
  }

  Future<void> setThemeMode(ThemeMode mode) async {
    _themeMode = mode;
    final key = mode == ThemeMode.light
        ? 'light'
        : mode == ThemeMode.dark
            ? 'dark'
            : 'system';
    await AppConfig.saveThemePref(key);
    notifyListeners();
  }

  Future<void> cycleThemeMode() async {
    final next = _themeMode == ThemeMode.system
        ? ThemeMode.light
        : _themeMode == ThemeMode.light
            ? ThemeMode.dark
            : ThemeMode.system;
    await setThemeMode(next);
  }

  Future<void> setApiUrl(String raw) async {
    final next = await AppConfig.saveApiUrl(raw);
    if (_apiUrl.isNotEmpty && _apiUrl != next) {
      await logout();
    }
    _apiUrl = next;
    notifyListeners();
  }

  void setActiveMerchant(String merchantId) {
    _activeMerchantId = merchantId;
    notifyListeners();
  }

  Future<void> login(String email, String password) async {
    final data = await api.request(
      '/api/v1/auth/login',
      method: 'POST',
      body: {'email': email.trim(), 'password': password},
    ) as Map<String, dynamic>;
    _token = data['access_token'] as String;
    _user = Map<String, dynamic>.from(data['user'] as Map);
    _memberships = (data['memberships'] as List<dynamic>)
        .map((e) => Map<String, dynamic>.from(e as Map))
        .toList();
    if (_memberships.isNotEmpty) {
      _activeMerchantId = _memberships.first['merchant_id'] as String;
    }
    await AppConfig.saveToken(_token);
    notifyListeners();
  }

  Future<void> refreshMe() async {
    final data = await api.request('/api/v1/auth/me') as Map<String, dynamic>;
    _user = Map<String, dynamic>.from(data['user'] as Map);
    _memberships = (data['memberships'] as List<dynamic>)
        .map((e) => Map<String, dynamic>.from(e as Map))
        .toList();
    if (_memberships.isNotEmpty &&
        (_activeMerchantId == null ||
            !_memberships.any((m) => m['merchant_id'] == _activeMerchantId))) {
      _activeMerchantId = _memberships.first['merchant_id'] as String;
    }
    notifyListeners();
  }

  Future<void> logout() async {
    _token = null;
    _user = null;
    _memberships = [];
    _activeMerchantId = null;
    await AppConfig.saveToken(null);
    notifyListeners();
  }

  @visibleForTesting
  void seedSessionForTest({
    required String token,
    required Map<String, dynamic> user,
    List<Map<String, dynamic>> memberships = const [],
  }) {
    _token = token;
    _user = user;
    _memberships = List<Map<String, dynamic>>.from(memberships);
    _activeMerchantId =
        _memberships.isNotEmpty ? _memberships.first['merchant_id'] as String : null;
    _initialized = true;
    notifyListeners();
  }
}
