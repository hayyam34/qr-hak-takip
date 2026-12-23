import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:uuid/uuid.dart';

class ApiException implements Exception {
  final int statusCode;
  final String code;
  final String message;

  ApiException(this.statusCode, this.code, this.message);

  @override
  String toString() => message;
}

class ApiClient {
  final String baseUrl;
  final String deviceId;
  final String? token;
  final http.Client _client;
  static const _uuid = Uuid();

  ApiClient({
    required this.baseUrl,
    required this.deviceId,
    this.token,
    http.Client? client,
  }) : _client = client ?? http.Client();

  String get _cleanBase => baseUrl.trim().replaceAll(RegExp(r'/+$'), '');

  Map<String, String> _headers({bool jsonBody = false, bool idempotent = false, String? idempotencyKey}) {
    final headers = <String, String>{
      'X-Device-Id': deviceId,
    };
    if (token != null && token!.isNotEmpty) {
      headers['Authorization'] = 'Bearer $token';
    }
    if (jsonBody) {
      headers['Content-Type'] = 'application/json';
    }
    if (idempotent || idempotencyKey != null) {
      headers['Idempotency-Key'] = idempotencyKey ?? 'mob-${_uuid.v4()}';
    }
    return headers;
  }

  Future<dynamic> request(
    String path, {
    String method = 'GET',
    Map<String, dynamic>? body,
    bool idempotent = false,
    String? idempotencyKey,
  }) async {
    if (_cleanBase.isEmpty) {
      throw ApiException(0, 'NO_API_URL', 'Lütfen önce Ayarlar menüsünden API adresini (HTTPS) girin.');
    }
    final uri = Uri.parse('$_cleanBase$path');
    final headers = _headers(
      jsonBody: body != null,
      idempotent: idempotent,
      idempotencyKey: idempotencyKey,
    );

    late http.Response res;
    const timeout = Duration(seconds: 20);
    switch (method.toUpperCase()) {
      case 'POST':
        res = await _client
            .post(uri, headers: headers, body: body != null ? jsonEncode(body) : null)
            .timeout(timeout);
        break;
      case 'PATCH':
        res = await _client
            .patch(uri, headers: headers, body: body != null ? jsonEncode(body) : null)
            .timeout(timeout);
        break;
      default:
        res = await _client.get(uri, headers: headers).timeout(timeout);
    }

    if (res.statusCode < 200 || res.statusCode >= 300) {
      var code = 'HTTP_ERROR';
      var message = 'İşlem başarısız (${res.statusCode})';
      try {
        final decoded = jsonDecode(utf8.decode(res.bodyBytes));
        final detail = decoded['detail'];
        if (detail is String) {
          message = detail;
        } else if (detail is Map) {
          code = '${detail['code'] ?? code}';
          message = '${detail['detail'] ?? message}';
        }
      } catch (_) {}
      throw ApiException(res.statusCode, code, message);
    }

    if (res.bodyBytes.isEmpty) return null;
    return jsonDecode(utf8.decode(res.bodyBytes));
  }
}
