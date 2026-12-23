"""Generate Turkish female feedback audio assets for mobile and web.

Tries `edge-tts` with Turkish female voice `tr-TR-EmelNeural` first:
  - onaylandi.mp3 ("Onaylandı")
  - islem_gecersiz.mp3 ("İşlem geçersiz")

If `edge-tts` is unavailable or offline, generates clean valid PCM WAV
placeholder chimes (`onaylandi.wav`, `islem_gecersiz.wav`) so local playback
always succeeds, while Flutter/Web still support Turkish TTS fallback.
"""
from __future__ import annotations

import asyncio
import math
from pathlib import Path
import shutil
import struct
import wave

ROOT = Path(__file__).resolve().parents[1]
MOBILE_AUDIO = ROOT / "mobile" / "assets" / "audio"
WEB_AUDIO = ROOT / "web" / "public" / "audio"

PHRASES = {
    "onaylandi": "Onaylandı",
    "islem_gecersiz": "İşlem geçersiz",
}
EDGE_VOICE = "tr-TR-EmelNeural"


async def _try_edge_tts() -> list[Path]:
    import edge_tts  # type: ignore

    created: list[Path] = []
    for key, text in PHRASES.items():
        out = MOBILE_AUDIO / f"{key}.mp3"
        communicate = edge_tts.Communicate(text=text, voice=EDGE_VOICE, rate="+0%")
        await communicate.save(str(out))
        if not out.exists() or out.stat().st_size < 1000:
            raise RuntimeError(f"Generated MP3 is too small: {out}")
        created.append(out)
    return created


def _write_tone_wav(path: Path, notes: list[tuple[float, float, float]], sample_rate: int = 22050) -> None:
    """Create a pleasant soft chime WAV file (freq Hz, duration sec, volume)."""
    frames = bytearray()
    for freq, dur, vol in notes:
        total = int(sample_rate * dur)
        attack = max(1, int(sample_rate * 0.015))
        release = max(1, int(sample_rate * 0.04))
        for i in range(total):
            env = 1.0
            if i < attack:
                env = i / attack
            elif i > total - release:
                env = max(0.0, (total - i) / release)
            sample = vol * env * math.sin(2.0 * math.pi * freq * (i / sample_rate))
            pcm = max(-32767, min(32767, int(sample * 32767)))
            frames.extend(struct.pack("<h", pcm))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))


def _generate_wav_placeholders() -> list[Path]:
    approved = MOBILE_AUDIO / "onaylandi.wav"
    invalid = MOBILE_AUDIO / "islem_gecersiz.wav"
    # Rising pleasant two-note chime for "Onaylandı"
    _write_tone_wav(approved, [(587.33, 0.14, 0.42), (880.0, 0.24, 0.45)])
    # Descending double buzz-tone for "İşlem geçersiz"
    _write_tone_wav(invalid, [(330.0, 0.18, 0.42), (0.0, 0.06, 0.0), (246.94, 0.26, 0.45)])
    return [approved, invalid]


def main() -> None:
    MOBILE_AUDIO.mkdir(parents=True, exist_ok=True)
    WEB_AUDIO.mkdir(parents=True, exist_ok=True)

    mode = "edge-tts"
    try:
        files = asyncio.run(_try_edge_tts())
        # Remove old wav placeholders if mp3 succeeded
        for old in ("onaylandi.wav", "islem_gecersiz.wav"):
            p = MOBILE_AUDIO / old
            if p.exists():
                p.unlink()
            wp = WEB_AUDIO / old
            if wp.exists():
                wp.unlink()
    except Exception as exc:
        mode = f"wav-placeholder ({type(exc).__name__}: {exc})"
        files = _generate_wav_placeholders()

    for f in files:
        dest = WEB_AUDIO / f.name
        shutil.copy2(f, dest)
        print(f"Created: {f} ({f.stat().st_size} bytes) -> {dest}")

    readme = MOBILE_AUDIO / "README.md"
    readme.write_text(
        "# Sesli Geri Bildirim Dosyaları\n\n"
        f"Son üretim modu: `{mode}`\n\n"
        "Uygulama öncelikle bu klasördeki yerel ses dosyalarını çalar:\n"
        "- `onaylandi.mp3` veya `onaylandi.wav` -> Kadın sesiyle **\"Onaylandı\"**\n"
        "- `islem_gecersiz.mp3` veya `islem_gecersiz.wav` -> Kadın sesiyle **\"İşlem geçersiz\"**\n\n"
        "Dosya bulunamazsa veya çalınamazsa uygulama otomatik olarak Türkçe `flutter_tts` "
        "(web tarafında `speechSynthesis` `tr-TR`) yedeğine düşer.\n\n"
        "Doğal Türkçe kadın sesi (`tr-TR-EmelNeural`) ile yeniden üretmek için:\n"
        "```bash\n"
        "pip install edge-tts\n"
        "python scripts/generate_audio_assets.py\n"
        "```\n",
        encoding="utf-8",
    )
    print(f"Mode: {mode}")


if __name__ == "__main__":
    main()
