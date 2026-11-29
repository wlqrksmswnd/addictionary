import type { AssessResult, Intonation, PhonemeErrorType, PhonemeScore, WordScore } from '../types/api';
import { apiUpload } from './client';
import { pronounce, tokensFromArpabet, type PhonemeToken } from './pronunciation';

/**
 * 발음 검사 = 백엔드 `POST /evaluate` (multipart: audio + text, backend/docs/api_schema.md).
 * 로그인(서버 토큰)이면 client.ts가 Authorization 헤더를 붙이고, 서버가 내 기록(/me/history)에 저장한다.
 * 서버 응답(ARPAbet 음소, 초 단위)을 화면용 AssessResult(학습자용 발음기호, 밀리초, 목표 소리 태그)로 바꾼다.
 */

// ---- 서버 응답 (api_schema.md 1~6절) ----
type RawPhoneme = {
  expected: string | null;
  heard: string | null;
  start_sec: number;
  end_sec: number;
  gop: number | null;
  score: number;
  error_type: PhonemeErrorType | null;
  tip: string | null;
};
type RawWord = { word: string; score: number; error_prob: number; phonemes: RawPhoneme[] };
type RawEvaluate = {
  status: 'ok' | 'retry';
  retry_reason: string | null;
  sentence: { text: string; score: number; score_source: string } | null;
  words: RawWord[] | null;
  intonation: {
    score: number;
    reference: 'native' | 'tts';
    counts_toward_total: boolean;
    distance: number;
    user_curve: { t: number; semitone: number }[];
    ref_curve: { t: number; semitone: number }[];
  } | null;
  meta: { model_backend: 'fake' | 'mock' | 'public' | 'custom' | string; latency_ms: number };
};

/** retry_reason → 안내 문구 (api_schema.md 1절 표). 모르는 코드는 일반 문구 */
const RETRY_MESSAGES: Record<string, string> = {
  unsupported_format: '녹음 파일을 읽을 수 없어요. 다시 녹음해 주세요.',
  no_speech: '목소리가 들리지 않아요. 다시 녹음해 주세요.',
  too_short: '문장을 끝까지 읽어 주세요.',
  too_long: '조금 더 짧게 녹음해 주세요.',
  too_slow: '조금 더 자연스러운 속도로 읽어 주세요.',
  text_mismatch: '화면의 문장을 그대로 읽어 주세요.',
  too_noisy: '조용한 곳에서 다시 녹음해 주세요.',
  clipping: '마이크에서 조금 떨어져서 녹음해 주세요.',
};

export function retryMessage(reason?: string | null) {
  return (reason && RETRY_MESSAGES[reason]) || '또박또박 다시 읽어 주세요.';
}

const ms = (sec: number) => Math.round(sec * 1000);
const one = (arpabet: string) => tokensFromArpabet(arpabet)[0];

/**
 * 단어의 정답 음소들에 학습자용 발음기호·목표 소리를 붙인다.
 * 앱 CMU 사전(강세 있음) 결과와 음소 수가 같으면 그걸 쓰고, 아니면 서버 음소열로 만든다.
 */
function expectedTokens(word: string, expected: string[]): PhonemeToken[] {
  const local = pronounce(word.replace(/[^A-Za-z'-]/g, ''));
  if (local && local.length === expected.length && local.every((t, i) => t.arpabet === expected[i])) return local;
  return expected.length ? tokensFromArpabet(expected.join(' ')) : [];
}

function toWord(raw: RawWord): WordScore {
  const expected = raw.phonemes.filter((p) => p.error_type !== 'insertion' && p.expected).map((p) => p.expected!);
  const tokens = expectedTokens(raw.word, expected);
  let ei = 0;
  const phonemes: PhonemeScore[] = raw.phonemes.map((p) => {
    const base = { score: Math.round(p.score), startMs: ms(p.start_sec), endMs: ms(p.end_sec), tip: p.tip ?? undefined };
    if (p.error_type === 'insertion' || !p.expected) {
      const h = one(p.heard ?? 'AH');
      return { ...base, symbol: h.arpabet, ipa: h.ipa, errorType: 'insertion' };
    }
    const t = tokens[ei++] ?? one(p.expected);
    const heard =
      p.error_type === 'deletion' ? '(빠짐)' : p.heard && p.heard !== p.expected ? one(p.heard).ipa : undefined;
    return { ...base, symbol: t.arpabet, ipa: t.ipa, sound: t.sound, heard, errorType: p.error_type ?? undefined };
  });
  const startMs = phonemes[0]?.startMs ?? 0;
  const endMs = phonemes[phonemes.length - 1]?.endMs ?? startMs;
  return { text: raw.word, score: Math.round(raw.score), startMs, endMs, phonemes };
}

export function fromEvaluateResponse(raw: RawEvaluate): AssessResult {
  const isMock = raw.meta.model_backend === 'mock' || raw.meta.model_backend === 'fake';
  if (raw.status === 'retry') {
    return { status: 'retry', retryReason: raw.retry_reason, score: null, isMock, words: [], intonation: null };
  }
  const i = raw.intonation;
  return {
    status: 'ok',
    score: raw.sentence ? Math.round(raw.sentence.score) : null,
    isMock,
    words: (raw.words ?? []).map(toWord),
    intonation: i
      ? {
          score: Math.round(i.score),
          reference: i.reference,
          countsTowardTotal: i.counts_toward_total,
          userCurve: i.user_curve,
          refCurve: i.ref_curve,
        }
      : null,
  };
}

/** 녹음 파일 확장자 → MIME (서버는 wav, m4a, webm, mp3 지원) */
export function audioFileInfo(uri: string) {
  const ext = uri.split('?')[0].split('.').pop()?.toLowerCase() || 'm4a';
  const mimeType = ext === 'wav' ? 'audio/wav' : ext === 'mp3' ? 'audio/mpeg' : ext === 'webm' ? 'audio/webm' : 'audio/mp4';
  return { ext: ['wav', 'mp3', 'webm'].includes(ext) ? ext : 'm4a', mimeType };
}

/** 서버에서 채점. 녹음이 없거나 너무 짧으면 서버에 보내지 않고 바로 다시 녹음 안내 */
export async function assessPronunciation({
  text,
  audioUri,
  durationMs,
}: {
  text: string;
  audioUri: string | null;
  durationMs: number;
}): Promise<AssessResult> {
  if (!audioUri || durationMs < MIN_DURATION_MS) {
    return { status: 'retry', retryReason: 'too_short', score: null, isMock: false, words: [], intonation: null };
  }
  const { ext, mimeType } = audioFileInfo(audioUri);
  // 첫 요청은 모델·사전 준비로 느릴 수 있음
  const raw = await apiUpload<RawEvaluate>(
    '/evaluate',
    { uri: audioUri, fieldName: 'audio', mimeType, fileName: `recording.${ext}` },
    { text },
    60000,
  );
  return fromEvaluateResponse(raw);
}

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

/** 개발용 예시 결과 (설정 → 컴포넌트 미리보기). 실제 녹음을 듣지 않는다 */
export async function mockAssessment({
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
    return { status: 'retry', retryReason: 'too_short', score: null, isMock: true, words: [], intonation: null };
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
  return { status: 'ok', score, isMock: true, words, intonation: mockIntonation(durationMs) };
}

/** 예시 억양 곡선 (미리보기용) */
function mockIntonation(durationMs: number): Intonation {
  const n = 40;
  const sec = durationMs / 1000;
  const refCurve = Array.from({ length: n }, (_, i) => ({ t: (i / n) * sec, semitone: 3 * Math.sin((i / n) * Math.PI * 1.6) }));
  const userCurve = refCurve.map((p, i) => ({ t: p.t, semitone: p.semitone * 0.55 + 0.4 * Math.sin(i / 3) }));
  return { score: 72, reference: 'tts', countsTowardTotal: false, userCurve, refCurve };
}
