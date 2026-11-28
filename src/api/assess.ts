import type { AssessResult, PhonemeScore, WordScore } from '../types/api';
import { pronounce } from './pronunciation';

/**
 * 발음 검사 — **지금은 예시 결과(mock)**. AI 모델이 없어 실제 녹음을 듣지 않는다.
 * 서버가 나오면 이 함수를 `POST /assess` (multipart: audio + text)로 교체 (frontend-plan.md 6장).
 *
 * 예시 결과 규칙: 문장·녹음마다 같은 결과가 나오도록 해시로 점수를 만들고,
 * 우선 대상 소리(TH, R/L …)는 점수를 낮게 줘서 화면 흐름(약한 소리 → 교정법)을 보여준다.
 */

const MIN_DURATION_MS = 800;
const MOCK_DELAY_MS = 2700;

/** 한국인이 자주 헷갈리는 대체 소리 (예시 결과의 "들린 소리") */
const CONFUSED_WITH: Record<string, string> = {
  θ: 's',
  ð: 'd',
  r: 'l',
  l: 'r',
  f: 'p',
  v: 'b',
  p: 'f',
  b: 'v',
  iː: 'ɪ',
  ɪ: 'iː',
  uː: 'ʊ',
  ʊ: 'uː',
};

function hash(str: string) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

/** 0~1 사이 고정 난수 */
const rand = (seed: string) => (hash(seed) % 10000) / 10000;

export async function assessPronunciation({
  text,
  audioUri,
  durationMs,
}: {
  text: string;
  audioUri: string | null;
  durationMs: number;
}): Promise<AssessResult> {
  await new Promise((r) => setTimeout(r, MOCK_DELAY_MS));

  if (durationMs < MIN_DURATION_MS) {
    return { status: 'retry', score: null, isReference: false, isMock: true, words: [] };
  }

  const seedBase = `${text}|${audioUri ?? ''}|${Math.round(durationMs / 100)}`;
  const rawWords = text.split(/\s+/).filter(Boolean);
  const perWord = durationMs / Math.max(rawWords.length, 1);

  const words: WordScore[] = rawWords.map((raw, wi) => {
    const clean = raw.replace(/[^A-Za-z'-]/g, '');
    const tokens = clean ? pronounce(clean) : null;
    const startMs = Math.round(wi * perWord);
    const endMs = Math.round((wi + 1) * perWord);

    if (!tokens) return { text: raw, score: null, startMs, endMs, phonemes: [] };

    const step = (endMs - startMs) / tokens.length;
    const phonemes: PhonemeScore[] = tokens.map((t, pi) => {
      const r = rand(`${seedBase}|${wi}|${pi}`);
      // 목표 소리는 35~90점, 나머지는 72~99점
      const score = Math.round(t.sound ? 35 + r * 55 : 72 + r * 27);
      return {
        symbol: t.arpabet,
        ipa: t.ipa,
        score,
        heard: score < 60 ? (t.sound === 'FINAL_CONSONANT' ? '(빠짐)' : CONFUSED_WITH[t.ipa]) : undefined,
        sound: t.sound,
        startMs: Math.round(startMs + pi * step),
        endMs: Math.round(startMs + (pi + 1) * step),
      };
    });
    const score = Math.round(phonemes.reduce((n, p) => n + p.score, 0) / phonemes.length);
    return { text: raw, score, startMs, endMs, phonemes };
  });

  const scored = words.filter((w) => w.score !== null);
  const score = scored.length ? Math.round(scored.reduce((n, w) => n + (w.score ?? 0), 0) / scored.length) : null;
  return { status: 'ok', score, isReference: false, isMock: true, words };
}
