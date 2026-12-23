/**
 * Turkish female voice feedback helper for GitHub Pages web client.
 * Priority 1: Local bundled audio in ./audio/ (.mp3 first, then .wav)
 * Priority 2: Browser Web Speech API (`speechSynthesis`) with `tr-TR` female voice
 */

export interface AudioFeedbackDeps {
  tryPlayFile: (url: string) => Promise<void>;
  speakTurkish: (text: string) => Promise<void>;
}

async function defaultTryPlayFile(url: string): Promise<void> {
  if (typeof Audio === 'undefined') throw new Error('Audio unavailable');
  const audio = new Audio(url);
  await audio.play();
}

async function defaultSpeakTurkish(text: string): Promise<void> {
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) return;
  const synth = window.speechSynthesis;
  synth.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = 'tr-TR';
  utter.rate = 0.96;
  utter.pitch = 1.05;
  const voices = synth.getVoices();
  const trVoices = voices.filter((v) => v.lang.toLowerCase().startsWith('tr'));
  const femaleHint = trVoices.find((v) =>
    /emel|yelda|filiz|seda|female|kadın/i.test(v.name),
  );
  if (femaleHint) utter.voice = femaleHint;
  else if (trVoices[0]) utter.voice = trVoices[0];
  synth.speak(utter);
}

export async function playFeedback(
  kind: 'approved' | 'invalid',
  deps: AudioFeedbackDeps = { tryPlayFile: defaultTryPlayFile, speakTurkish: defaultSpeakTurkish },
): Promise<'asset' | 'tts'> {
  const candidates =
    kind === 'approved'
      ? ['./audio/onaylandi.mp3', './audio/onaylandi.wav']
      : ['./audio/islem_gecersiz.mp3', './audio/islem_gecersiz.wav'];
  const phrase = kind === 'approved' ? 'Onaylandı' : 'İşlem geçersiz';

  for (const url of candidates) {
    try {
      await deps.tryPlayFile(url);
      return 'asset';
    } catch {
      // Try next file or TTS fallback
    }
  }
  await deps.speakTurkish(phrase);
  return 'tts';
}
