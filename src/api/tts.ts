import { Platform } from 'react-native';
import { createAudioPlayer, type AudioPlayer } from 'expo-audio';
import * as Speech from 'expo-speech';

/**
 * 문장·단어 읽어주기.
 * 1순위: Google Cloud Text-to-Speech (Neural2 미국 영어) — `.env.local`의 EXPO_PUBLIC_GOOGLE_TTS_API_KEY 필요
 * 2순위: 기기 내장 TTS (expo-speech) — 키가 없거나 Google 호출이 실패할 때. 미국 영어 음성을 직접 골라서 사용
 *
 * 주의: EXPO_PUBLIC_ 값은 앱 안에 그대로 들어가므로 시연용으로만 쓰고,
 *       Google Cloud 콘솔에서 키를 Text-to-Speech API 전용으로 제한할 것.
 * 서버 TTS가 준비되면 synthesizeGoogle()을 서버 호출로 바꾸면 된다 (키도 서버로 이동).
 */
/** 보통 속도. 느리게 속도는 설정(src/api/settings.ts의 slowRate) */
export const TTS_RATE = { normal: 1.0 } as const;

const GOOGLE_KEY = process.env.EXPO_PUBLIC_GOOGLE_TTS_API_KEY;
const GOOGLE_URL = 'https://texttospeech.googleapis.com/v1/text:synthesize';
/** 미국 영어 신경망 음성 (speakingRate 지원). 월 100만 자 무료, 이후 과금 — 결제 정보 등록 필요 */
const GOOGLE_VOICE = { languageCode: 'en-US', name: 'en-US-Neural2-F' };
const TIMEOUT_MS = 8000;

/** iOS 재생기는 data: 주소를 못 틀어서 기기 TTS 사용 (시연은 Android 기준) */
export const usesGoogleTts = !!GOOGLE_KEY && Platform.OS !== 'ios';
/** 화면에 보여줄 음성 출처 (학습자용 짧은 말) */
export const TTS_SOURCE_LABEL = usesGoogleTts ? 'AI 음성' : '기계 음성';
/** 설정 화면 데이터 출처용 정식 이름 */
export const TTS_PROVIDER_NAME = usesGoogleTts ? 'Google Cloud TTS' : '기기 TTS';

type Handlers = { onStart?: () => void; onEnd?: () => void };

// ---- 재생 상태 (한 번에 하나만 재생) ----
let player: AudioPlayer | null = null;
let current: Handlers | null = null;
let requestSeq = 0;

function finishCurrent() {
  const h = current;
  current = null;
  h?.onEnd?.();
}

function getPlayer() {
  if (!player) {
    player = createAudioPlayer(null);
    player.addListener('playbackStatusUpdate', (s) => {
      if (s.didJustFinish) finishCurrent();
    });
  }
  return player;
}

// ---- Google Cloud TTS ----
const cache = new Map<string, string>(); // `${rate}|${text}` → data URI (같은 문장은 다시 요청하지 않음)

async function synthesizeGoogle(text: string, rate: number): Promise<string> {
  const key = `${rate}|${text}`;
  const hit = cache.get(key);
  if (hit) return hit;

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(`${GOOGLE_URL}?key=${GOOGLE_KEY}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        input: { text },
        voice: GOOGLE_VOICE,
        audioConfig: { audioEncoding: 'MP3', speakingRate: rate },
      }),
      signal: controller.signal,
    });
    if (!res.ok) throw new Error(`Google TTS ${res.status}`);
    const { audioContent } = (await res.json()) as { audioContent?: string };
    if (!audioContent) throw new Error('Google TTS: 빈 응답');
    const uri = `data:audio/mpeg;base64,${audioContent}`;
    cache.set(key, uri);
    return uri;
  } finally {
    clearTimeout(timer);
  }
}

// ---- 기기 TTS (예비) ----
let deviceVoice: string | null | undefined; // undefined = 아직 안 찾음, null = 영어 음성 없음

/** 기기에 설치된 음성 중 미국 영어(가능하면 고품질)를 고른다. 언어만 지정하면 한국어 음성이 영어를 읽는 경우가 있음 */
async function pickDeviceVoice() {
  if (deviceVoice !== undefined) return deviceVoice;
  try {
    const voices = await Speech.getAvailableVoicesAsync();
    const us = voices.filter((v) => /^en[-_]US$/i.test(v.language));
    const en = us.length ? us : voices.filter((v) => /^en/i.test(v.language));
    const best = en.find((v) => v.quality === Speech.VoiceQuality.Enhanced) ?? en[0];
    deviceVoice = best?.identifier ?? null;
  } catch {
    deviceVoice = null;
  }
  return deviceVoice;
}

async function speakDevice(text: string, rate: number, h: Handlers, seq: number) {
  const voice = await pickDeviceVoice();
  if (seq !== requestSeq) return;
  // 이전 문장의 onStopped가 늦게 와서 새 재생을 끝내버리지 않도록, 이 요청일 때만 종료 처리
  const end = () => {
    if (seq === requestSeq) finishCurrent();
  };
  Speech.speak(text, {
    language: 'en-US',
    voice: voice ?? undefined,
    rate,
    onStart: h.onStart,
    onDone: end,
    onStopped: end,
    onError: end,
  });
}

// ---- 공개 함수 ----
export function speak(text: string, rate: number = TTS_RATE.normal, handlers: Handlers = {}) {
  stopSpeaking();
  const seq = ++requestSeq;
  current = handlers;

  if (!usesGoogleTts) {
    speakDevice(text, rate, handlers, seq);
    return;
  }

  synthesizeGoogle(text, rate)
    .then((uri) => {
      if (seq !== requestSeq) return; // 그 사이 다른 재생을 눌렀음
      const p = getPlayer();
      p.replace(uri);
      p.play();
      handlers.onStart?.();
    })
    .catch((e) => {
      if (seq !== requestSeq) return;
      console.warn('[tts] Google TTS 실패, 기기 TTS로 재생:', e instanceof Error ? e.message : e);
      speakDevice(text, rate, handlers, seq);
    });
}

export function stopSpeaking() {
  requestSeq++;
  Speech.stop();
  player?.pause();
  finishCurrent();
}
