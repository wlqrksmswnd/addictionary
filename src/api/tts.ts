import { createAudioPlayer, type AudioPlayer } from 'expo-audio';
import * as Speech from 'expo-speech';
import { apiFetch, hasBackend } from './client';

/**
 * 문장·단어 읽어주기.
 * 1순위: 백엔드 `POST /tts` (backend/docs/api_schema.md 9절) — 서버가 Google Cloud TTS로 만든 wav 주소를 준다.
 *        같은 문장은 서버가 캐시. API 키는 서버(.env 의 GOOGLE_TTS_API_KEY)에만 있다.
 *        "느리게"는 서버에 speed를 보내 Google TTS가 처음부터 느리게 만든 음성을 받는다(속도마다 따로 캐시).
 * 2순위: 기기 내장 TTS (expo-speech) — 서버가 없거나 TTS 호출이 실패할 때. 미국 영어 음성을 직접 골라서 사용
 */
/** 보통 속도. 느리게 속도는 설정(src/api/settings.ts의 slowRate) */
export const TTS_RATE = { normal: 1.0 } as const;

/** 화면에 보여줄 음성 출처 (학습자용 짧은 말) */
export function ttsSourceLabel() {
  return hasBackend() ? 'AI 음성' : '기계 음성';
}
/** 설정 화면 데이터 출처용 정식 이름 */
export function ttsProviderName() {
  return hasBackend() ? 'Google Cloud TTS (서버)' : '기기 TTS';
}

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

// ---- 서버 TTS ----
const cache = new Map<string, string>(); // 문장 + 속도 → wav 주소 (같은 요청은 다시 보내지 않음)

type TtsResponse = { text: string; voice: 'male' | 'female'; speed: number; audio_url: string; cached: boolean };

/**
 * 문장의 서버 TTS 음성 주소.
 * voice를 생략하면 서버 기본 목소리 — 보통 속도(1.0)는 /evaluate 가 억양 기준으로 쓰는 것과 같은 캐시 파일이라
 * 결과 화면의 "AI 음성" 비교도 이 주소를 쓴다.
 * speed(서버 범위 0.25~2.0)가 1이 아닐 때만 서버에 보낸다.
 */
export async function ttsAudioUrl(text: string, speed: number = TTS_RATE.normal): Promise<string> {
  const clean = text.trim().replace(/\s+/g, ' ');
  const rate = Math.round(speed * 100) / 100;
  const key = `${rate}|${clean}`;
  const hit = cache.get(key);
  if (hit) return hit;
  const res = await apiFetch<TtsResponse>('/tts', {
    method: 'POST',
    body: JSON.stringify(rate === 1 ? { text: clean } : { text: clean, speed: rate }),
    timeoutMs: 15000,
  });
  cache.set(key, res.audio_url);
  return res.audio_url;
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

  if (!hasBackend()) {
    speakDevice(text, rate, handlers, seq);
    return;
  }

  ttsAudioUrl(text, rate)
    .then((uri) => {
      if (seq !== requestSeq) return; // 그 사이 다른 재생을 눌렀음
      const p = getPlayer();
      p.replace(uri);
      p.setPlaybackRate(1); // 속도는 서버 음성에 이미 들어 있음 (재생 속도까지 낮추면 두 번 느려짐)
      p.play();
      handlers.onStart?.();
    })
    .catch((e) => {
      if (seq !== requestSeq) return;
      console.warn('[tts] 서버 TTS 실패, 기기 TTS로 재생:', e instanceof Error ? e.message : e);
      speakDevice(text, rate, handlers, seq);
    });
}

export function stopSpeaking() {
  requestSeq++;
  Speech.stop();
  player?.pause();
  finishCurrent();
}
