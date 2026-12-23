# Sesli Geri Bildirim Dosyaları

Son üretim modu: `wav-placeholder (ModuleNotFoundError: No module named 'edge_tts')`

Uygulama öncelikle bu klasördeki yerel ses dosyalarını çalar:
- `onaylandi.mp3` veya `onaylandi.wav` -> Kadın sesiyle **"Onaylandı"**
- `islem_gecersiz.mp3` veya `islem_gecersiz.wav` -> Kadın sesiyle **"İşlem geçersiz"**

Dosya bulunamazsa veya çalınamazsa uygulama otomatik olarak Türkçe `flutter_tts` (web tarafında `speechSynthesis` `tr-TR`) yedeğine düşer.

Doğal Türkçe kadın sesi (`tr-TR-EmelNeural`) ile yeniden üretmek için:
```bash
pip install edge-tts
python scripts/generate_audio_assets.py
```
