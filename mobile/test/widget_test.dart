import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:qr_hak_takip/main.dart';
import 'package:qr_hak_takip/services/feedback_audio_service.dart';
import 'package:qr_hak_takip/state/app_state.dart';

class _FakeAssetRunner implements AudioAssetRunner {
  final bool shouldFail;
  final List<String> played = [];

  _FakeAssetRunner({this.shouldFail = false});

  @override
  Future<void> playAsset(String assetPath) async {
    if (shouldFail) throw Exception('Asset missing: $assetPath');
    played.add(assetPath);
  }
}

class _FakeTtsRunner implements TtsRunner {
  final List<String> spoken = [];

  @override
  Future<void> speakTurkishFemale(String text) async {
    spoken.add(text);
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('FeedbackAudioService prioritizes local assets over TTS fallback', () async {
    final asset = _FakeAssetRunner(shouldFail: false);
    final tts = _FakeTtsRunner();
    final service = FeedbackAudioService(assetRunner: asset, ttsRunner: tts);

    final approvedResult = await service.playApproved();
    expect(approvedResult, 'asset:audio/onaylandi.mp3');
    expect(asset.played, ['audio/onaylandi.mp3']);
    expect(tts.spoken, isEmpty);

    final failAsset = _FakeAssetRunner(shouldFail: true);
    final fallbackService = FeedbackAudioService(assetRunner: failAsset, ttsRunner: tts);
    final invalidResult = await fallbackService.playInvalid();
    expect(invalidResult, 'tts:İşlem geçersiz');
    expect(tts.spoken, ['İşlem geçersiz']);
  });

  testWidgets('Theme cycling and login screen smoke test', (WidgetTester tester) async {
    SharedPreferences.setMockInitialValues({});
    final appState = AppState(
      audioService: FeedbackAudioService(
        assetRunner: _FakeAssetRunner(),
        ttsRunner: _FakeTtsRunner(),
      ),
    );
    await appState.init();

    expect(appState.themeMode, ThemeMode.system);
    await appState.cycleThemeMode();
    expect(appState.themeMode, ThemeMode.light);
    await appState.cycleThemeMode();
    expect(appState.themeMode, ThemeMode.dark);
    await appState.cycleThemeMode();
    expect(appState.themeMode, ThemeMode.system);

    await tester.pumpWidget(QrHakTakipApp(appState: appState));
    await tester.pumpAndSettle();

    expect(find.text('QR Hak Takip'), findsOneWidget);
    expect(find.text('Giriş Yap'), findsOneWidget);
    expect(find.text('Üye Ol'), findsOneWidget);
    expect(find.text('Doğrula'), findsOneWidget);
  });

  testWidgets('HomeScreen opens in Dükkan mode for OWNER with 5 tabs and switches to Müşteri',
      (WidgetTester tester) async {
    SharedPreferences.setMockInitialValues({});
    final appState = AppState(
      audioService: FeedbackAudioService(
        assetRunner: _FakeAssetRunner(),
        ttsRunner: _FakeTtsRunner(),
      ),
    );
    appState.seedSessionForTest(
      token: 'test-token',
      user: {
        'id': 'u-1',
        'email': 'owner@example.com',
        'full_name': 'Patron',
        'email_verified': true,
      },
      memberships: [
        {
          'merchant_id': 'm-1',
          'merchant_name': 'Bira Adam',
          'merchant_slug': 'bira-adam',
          'role': 'OWNER',
          'status': 'ACTIVE',
        }
      ],
    );

    await tester.pumpWidget(QrHakTakipApp(appState: appState));
    await tester.pumpAndSettle();

    expect(find.text('Bira Adam'), findsOneWidget);
    expect(find.text('QR Üret'), findsOneWidget);
    expect(find.text('Yükle'), findsOneWidget);
    expect(find.text('Ürünler'), findsOneWidget);
    expect(find.text('Yetkiler'), findsOneWidget);
    expect(find.text('Geçmiş'), findsOneWidget);

    await tester.tap(find.text('Müşteri'));
    await tester.pumpAndSettle();

    expect(find.text('Haklarım'), findsOneWidget);
    expect(find.text('QR Oku'), findsOneWidget);
    expect(find.text('Geçmiş'), findsOneWidget);
    // Main wallet screen shows only current rights, NOT Loaded/Used summary cards
    expect(find.text('Yüklenen'), findsNothing);
    expect(find.text('Kullanılan'), findsNothing);
  });
}
