import 'package:audioplayers/audioplayers.dart';
import 'package:flutter_tts/flutter_tts.dart';

abstract class AudioAssetRunner {
  Future<void> playAsset(String assetPath);
}

abstract class TtsRunner {
  Future<void> speakTurkishFemale(String text);
}

class DefaultAudioAssetRunner implements AudioAssetRunner {
  final AudioPlayer _player = AudioPlayer();

  @override
  Future<void> playAsset(String assetPath) async {
    await _player.stop();
    await _player.play(AssetSource(assetPath));
  }
}

class DefaultTtsRunner implements TtsRunner {
  final FlutterTts _tts = FlutterTts();
  bool _configured = false;

  Future<void> _ensureConfigured() async {
    if (_configured) return;
    await _tts.setLanguage('tr-TR');
    await _tts.setSpeechRate(0.48);
    await _tts.setPitch(1.06);
    try {
      final voices = await _tts.getVoices;
      if (voices is List) {
        final femalePattern = RegExp(
          r'tr.*(female|woman|emel|yelda|filiz|seda|tfa|tfb|tfd)|((female|emel|yelda|filiz|seda).*tr)',
          caseSensitive: false,
        );
        for (final v in voices) {
          if (v is Map) {
            final name = '${v['name'] ?? ''}';
            final locale = '${v['locale'] ?? ''}';
            if (locale.toLowerCase().startsWith('tr') &&
                femalePattern.hasMatch('$name $locale')) {
              await _tts.setVoice({
                'name': name,
                'locale': locale,
              });
              break;
            }
          }
        }
      }
    } catch (_) {
      // Keep default tr-TR voice if voice enumeration is unavailable
    }
    _configured = true;
  }

  @override
  Future<void> speakTurkishFemale(String text) async {
    await _ensureConfigured();
    await _tts.stop();
    await _tts.speak(text);
  }
}

/// Plays local audio files in `assets/audio/` first (.mp3 then .wav).
/// Falls back to Turkish female `flutter_tts` if no local file succeeds.
class FeedbackAudioService {
  final AudioAssetRunner _assetRunner;
  final TtsRunner _ttsRunner;

  FeedbackAudioService({
    AudioAssetRunner? assetRunner,
    TtsRunner? ttsRunner,
  })  : _assetRunner = assetRunner ?? DefaultAudioAssetRunner(),
        _ttsRunner = ttsRunner ?? DefaultTtsRunner();

  Future<String> playApproved() => _playWithFallback(
        candidates: const ['audio/onaylandi.mp3', 'audio/onaylandi.wav'],
        phrase: 'Onaylandı',
      );

  Future<String> playInvalid() => _playWithFallback(
        candidates: const ['audio/islem_gecersiz.mp3', 'audio/islem_gecersiz.wav'],
        phrase: 'İşlem geçersiz',
      );

  Future<String> _playWithFallback({
    required List<String> candidates,
    required String phrase,
  }) async {
    for (final path in candidates) {
      try {
        await _assetRunner.playAsset(path);
        return 'asset:$path';
      } catch (_) {
        // Try next candidate or TTS fallback
      }
    }
    await _ttsRunner.speakTurkishFemale(phrase);
    return 'tts:$phrase';
  }
}
