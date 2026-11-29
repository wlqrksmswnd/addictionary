import type { WordLookup } from '../types/api';
import { apiFetch, ApiError } from './client';

/**
 * 단어 발음 조회 = 백엔드 `GET /words/{word}` (backend/docs/api_schema.md 8절).
 * 서버가 Free Dictionary를 조회·캐시하고, 사전 음성이 없으면 서버 TTS 음성으로 대신 준다.
 * - 뜻은 쓰지 않는다 (2026-11-22 결정). 학습자용 발음기호는 앱의 CMU 사전(pronunciation.ts)으로 만든다.
 * - 데이터 출처: Wiktionary (CC BY-SA) → 앱에 출처 표시.
 */
export class WordNotFoundError extends Error {
  constructor(word: string) {
    super(`'${word}'을(를) 사전에서 찾지 못했어요.`);
    this.name = 'WordNotFoundError';
  }
}

type WordResponse = {
  word: string;
  phonetic: string | null;
  audio_url: string | null;
  audio_source: 'dictionary' | 'tts' | null;
  audio_error: string | null;
};

const cache = new Map<string, WordLookup>();

/** 영어 단어 한 개인지 (문자, 아포스트로피, 하이픈만) */
export function isSingleEnglishWord(text: string) {
  return /^[A-Za-z]+(?:['-][A-Za-z]+)*$/.test(text.trim());
}

/**
 * Free Dictionary가 주는 api.dictionaryapi.dev/media/… 주소는 404/403으로 막혀 있다(2026-11-22 확인).
 * 그런 주소는 버리고 앱이 TTS로 읽게 한다.
 */
function usableAudio(url: string | null) {
  if (!url) return undefined;
  if (/api\.dictionaryapi\.dev\/media\//i.test(url)) return undefined;
  return url;
}

export async function lookupWord(input: string): Promise<WordLookup> {
  const word = input.trim().toLowerCase();
  const cached = cache.get(word);
  if (cached) return cached;

  let data: WordResponse;
  try {
    data = await apiFetch<WordResponse>(`/words/${encodeURIComponent(word)}`, { timeoutMs: 12000 });
  } catch (e) {
    if (e instanceof ApiError && e.code === 'word_not_found') throw new WordNotFoundError(word);
    if (e instanceof ApiError && e.code === 'dictionary_unavailable') {
      throw new Error('사전 서비스에 연결할 수 없어요. 잠시 후 다시 시도해 주세요.');
    }
    throw e;
  }

  const result: WordLookup = {
    word: data.word ?? word,
    ipa: data.phonetic ?? undefined,
    // 서버 TTS로 대신 만든 음성은 '원어민 음성'이 아니므로 버리고, 듣기 버튼이 TTS(tts.ts)로 읽게 한다
    audioUrl: data.audio_source === 'dictionary' ? usableAudio(data.audio_url) : undefined,
  };
  cache.set(word, result);
  return result;
}
