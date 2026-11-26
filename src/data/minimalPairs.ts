import type { SoundPairId } from '../types/api';

/**
 * 발음 맞추기 게임용 최소대립쌍 — 한 소리만 다른 단어 두 개.
 * 각 쌍은 [한국인이 자주 틀리는 쪽, 헷갈리는 쪽] 순서 (화면에서는 섞어서 보여줌).
 * 끝 자음(FINAL_CONSONANT)은 "끝 자음이 있는 단어 / 없는 단어" 쌍.
 * 모든 단어는 CMU 발음 사전에 있음 (scripts에서 확인).
 */
export type MinimalPair = readonly [string, string];

export const MINIMAL_PAIRS: Record<SoundPairId, MinimalPair[]> = {
  TH: [
    ['think', 'sink'],
    ['thick', 'sick'],
    ['thank', 'sank'],
    ['thumb', 'sum'],
    ['mouth', 'mouse'],
    ['path', 'pass'],
    ['faith', 'face'],
    ['three', 'free'],
    ['they', 'day'],
    ['then', 'den'],
  ],
  R_L: [
    ['right', 'light'],
    ['rice', 'lice'],
    ['road', 'load'],
    ['rock', 'lock'],
    ['red', 'led'],
    ['grass', 'glass'],
    ['fry', 'fly'],
    ['correct', 'collect'],
    ['pray', 'play'],
    ['rake', 'lake'],
  ],
  F_P: [
    ['fan', 'pan'],
    ['fine', 'pine'],
    ['fork', 'pork'],
    ['fill', 'pill'],
    ['coffee', 'copy'],
    ['fast', 'past'],
    ['full', 'pull'],
    ['leaf', 'leap'],
    ['face', 'pace'],
    ['feel', 'peel'],
  ],
  V_B: [
    ['very', 'berry'],
    ['vote', 'boat'],
    ['van', 'ban'],
    ['vest', 'best'],
    ['curve', 'curb'],
    ['vet', 'bet'],
    ['vase', 'base'],
    ['veil', 'bail'],
    ['vowel', 'bowel'],
    ['vow', 'bow'],
  ],
  LONG_SHORT: [
    ['sheep', 'ship'],
    ['leave', 'live'],
    ['feet', 'fit'],
    ['seat', 'sit'],
    ['heat', 'hit'],
    ['cheap', 'chip'],
    ['sleep', 'slip'],
    ['steal', 'still'],
    ['fool', 'full'],
    ['pool', 'pull'],
  ],
  FINAL_CONSONANT: [
    ['seat', 'sea'],
    ['tight', 'tie'],
    ['beef', 'bee'],
    ['peak', 'pea'],
    ['goat', 'go'],
    ['road', 'row'],
    ['date', 'day'],
    ['mine', 'my'],
    ['note', 'no'],
    ['wait', 'way'],
  ],
};

export const QUESTIONS_PER_GAME = 10;

export type GameQuestion = {
  sound: SoundPairId;
  /** 화면에 보이는 순서 */
  choices: [string, string];
  /** 정답 인덱스 (0 또는 1) */
  answer: 0 | 1;
};

function shuffle<T>(arr: T[]): T[] {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

/** 게임 문제 만들기. sound가 'MIXED'면 모든 소리에서 고루 섞음 */
export function buildQuestions(sound: SoundPairId | 'MIXED', count = QUESTIONS_PER_GAME): GameQuestion[] {
  const pool: { sound: SoundPairId; pair: MinimalPair }[] =
    sound === 'MIXED'
      ? (Object.keys(MINIMAL_PAIRS) as SoundPairId[]).flatMap((s) => MINIMAL_PAIRS[s].map((pair) => ({ sound: s, pair })))
      : MINIMAL_PAIRS[sound].map((pair) => ({ sound, pair }));

  return shuffle(pool)
    .slice(0, count)
    .map(({ sound: s, pair }) => {
      const choices = (Math.random() < 0.5 ? [pair[0], pair[1]] : [pair[1], pair[0]]) as [string, string];
      return { sound: s, choices, answer: Math.random() < 0.5 ? 0 : 1 };
    });
}
