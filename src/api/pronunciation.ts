import { SOUND_ORDER } from '../constants/sounds';
import type { SoundPairId } from '../types/api';

/**
 * CMU 발음 사전(미국식) → 학습자용 발음기호.
 * - 채점 모델(g2p_en)도 CMUdict 음소를 쓰므로, 화면 표기와 채점 기준이 같아진다.
 * - 데이터: src/data/cmudict.json (npm run build:cmudict 로 생성, 약 3.8MB) — 처음 조회할 때만 불러온다.
 * - 서버 연동 시 pronounce()를 서버 g2p_en 결과로 교체하면 사전에 없는 단어도 처리 가능.
 * - 1단계: 강세 기호는 표시하지 않음 (강세 음절 표시는 2단계).
 */

export type PhonemeToken = {
  /** CMUdict 음소 (강세 숫자 제외), 예: 'IY' */
  arpabet: string;
  /** 학습자용 발음기호, 예: 'iː' */
  ipa: string;
  /** 우선 대상 소리에 해당하면 그 소리 */
  sound?: SoundPairId;
};

const VOWELS: Record<string, string | [stressed: string, unstressed: string]> = {
  AA: 'ɑ',
  AE: 'æ',
  AH: ['ʌ', 'ə'],
  AO: 'ɔ',
  AW: 'aʊ',
  AY: 'aɪ',
  EH: 'ɛ',
  ER: ['ɝ', 'ɚ'],
  EY: 'eɪ',
  IH: 'ɪ',
  // 강세 없는 iː·uː는 짧게 (thirsty /θɝsti/, happy /hæpi/) — 일반 사전 표기와 같게
  IY: ['iː', 'i'],
  OW: 'oʊ',
  OY: 'ɔɪ',
  UH: 'ʊ',
  UW: ['uː', 'u'],
};

/** 장단모음 태그는 강세 있는 모음만 (강세 없는 모음은 길이 대비가 약해서 연습 대상 아님) */
const LONG_SHORT = new Set(['IY', 'IH', 'UW', 'UH']);

const CONSONANTS: Record<string, string> = {
  B: 'b', CH: 'tʃ', D: 'd', DH: 'ð', F: 'f', G: 'ɡ', HH: 'h', JH: 'dʒ', K: 'k', L: 'l', M: 'm', N: 'n',
  NG: 'ŋ', P: 'p', R: 'r', S: 's', SH: 'ʃ', T: 't', TH: 'θ', V: 'v', W: 'w', Y: 'j', Z: 'z', ZH: 'ʒ',
};

const SOUND_OF: Record<string, SoundPairId> = {
  TH: 'TH', DH: 'TH',
  R: 'R_L', L: 'R_L',
  F: 'F_P', P: 'F_P',
  V: 'V_B', B: 'V_B',
};

let dict: Record<string, string> | null = null;
function getDict() {
  // 큰 파일이라 앱 시작이 아니라 처음 쓸 때 불러온다
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  if (!dict) dict = require('../data/cmudict.json') as Record<string, string>;
  return dict;
}

/** CMUdict 음소 문자열("TH IH1 NG K")을 토큰으로 */
export function tokensFromArpabet(phones: string): PhonemeToken[] {
  const parts = phones.trim().split(/\s+/);
  const tokens = parts.map((raw): PhonemeToken => {
    const base = raw.replace(/\d/, '');
    const stress = raw.match(/\d/)?.[0];
    const v = VOWELS[base];
    const ipa = v === undefined ? CONSONANTS[base] ?? base.toLowerCase() : Array.isArray(v) ? (stress === '0' ? v[1] : v[0]) : v;
    const sound = LONG_SHORT.has(base) ? (stress !== '0' ? 'LONG_SHORT' : undefined) : SOUND_OF[base];
    return { arpabet: base, ipa, sound };
  });

  // 단어 끝 자음 (한국인이 자주 빠뜨리거나 모음을 붙이는 소리). 이미 다른 목표 소리면 그대로 둠
  const last = tokens[tokens.length - 1];
  if (last && VOWELS[last.arpabet] === undefined && !last.sound) last.sound = 'FINAL_CONSONANT';
  return tokens;
}

/** 단어 → 발음 토큰. 사전에 없으면 null */
export function pronounce(word: string): PhonemeToken[] | null {
  const phones = getDict()[word.trim().toLowerCase()];
  return phones ? tokensFromArpabet(phones) : null;
}

export function ipaString(tokens: PhonemeToken[]) {
  return `/${tokens.map((t) => t.ipa).join('')}/`;
}

/** 토큰에 들어 있는 목표 소리 (중복 제거) */
export function soundsIn(tokens: PhonemeToken[]): SoundPairId[] {
  return [...new Set(tokens.map((t) => t.sound).filter((s): s is SoundPairId => !!s))];
}

/**
 * 문장에서 많이 나오는 목표 소리 (단어 수 기준, 많은 순). 끝 자음은 거의 모든 문장에 있어서 뺀다.
 * 사전에 없는 단어는 건너뜀.
 */
export function mainSoundsInText(text: string, limit = 2): SoundPairId[] {
  const counts = new Map<SoundPairId, number>();
  for (const raw of text.split(/\s+/)) {
    const tokens = pronounce(raw.replace(/[^A-Za-z'-]/g, ''));
    if (!tokens) continue;
    for (const s of soundsIn(tokens)) if (s !== 'FINAL_CONSONANT') counts.set(s, (counts.get(s) ?? 0) + 1);
  }
  return SOUND_ORDER.filter((s) => counts.has(s))
    .sort((a, b) => counts.get(b)! - counts.get(a)!)
    .slice(0, limit);
}
