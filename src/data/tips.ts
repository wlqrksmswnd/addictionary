import type { SoundPairId } from '../types/api';

/**
 * 교정법 (초안 — 팀 검토 필요). 기획서 "교정법 표 20~30개" 중 우선 대상 소리 6가지.
 * 서버 연동 후에는 GET /tips 로 받아도 되지만, 고정 내용이라 앱에 둬도 무방.
 */
export type Tip = {
  sound: SoundPairId;
  /** 한 줄 요약 (결과 화면·피드백 시트) */
  summary: string;
  /** 흔한 실수 */
  mistake: string;
  /** 고치는 순서 */
  steps: string[];
  /** 연습 단어 */
  examples: string[];
};

export const TIPS: Record<SoundPairId, Tip> = {
  TH: {
    sound: 'TH',
    summary: '혀끝을 윗니와 아랫니 사이에 살짝 내밀고 바람을 내보내요.',
    mistake: 'think를 sink(ㅅ)나 fink(ㅍ), they를 day(ㄷ)처럼 발음해요.',
    steps: [
      '혀끝을 앞니 사이로 2~3mm 내밀어요.',
      '윗니가 혀에 가볍게 닿게 해요.',
      'think의 θ는 바람만, they의 ð는 목을 울리며 소리 내요.',
    ],
    examples: ['think', 'three', 'mouth', 'they', 'mother'],
  },
  R_L: {
    sound: 'R_L',
    summary: 'L은 혀끝을 윗잇몸에 붙이고, R은 혀를 어디에도 붙이지 않고 뒤로 말아요.',
    mistake: 'right와 light를 둘 다 한국어 "ㄹ"로 발음해요.',
    steps: [
      'L: 혀끝을 윗니 뒤 잇몸에 꾹 붙이고 "을—" 하고 시작해요.',
      'R: 입술을 살짝 둥글게 모으고, 혀끝은 어디에도 닿지 않게 뒤로 당겨요.',
      'R 앞에 짧은 "우"를 붙인다고 생각하면 쉬워요 (우-라이트).',
    ],
    examples: ['right', 'light', 'road', 'load', 'correct'],
  },
  F_P: {
    sound: 'F_P',
    summary: 'F는 윗니로 아랫입술을 살짝 물고 바람을 내보내요. 두 입술이 붙으면 P가 돼요.',
    mistake: 'coffee를 커피(ㅍ)처럼 두 입술을 붙여서 발음해요.',
    steps: [
      '윗니를 아랫입술 안쪽에 가볍게 올려요.',
      '그 틈으로 바람을 길게 "ffff" 내보내요.',
      'P는 두 입술을 붙였다가 터뜨려요 — 둘을 번갈아 연습해요.',
    ],
    examples: ['fan', 'coffee', 'fine', 'leaf', 'full'],
  },
  V_B: {
    sound: 'V_B',
    summary: 'V는 F와 같은 입 모양에 목을 울려요. 두 입술이 붙으면 B가 돼요.',
    mistake: 'very를 베리(ㅂ)처럼 두 입술을 붙여서 발음해요.',
    steps: [
      '윗니를 아랫입술에 가볍게 올려요 (F와 같은 모양).',
      '목에 손을 대고 떨림이 느껴지게 "vvvv" 소리를 내요.',
      'B는 두 입술을 붙였다가 터뜨려요.',
    ],
    examples: ['very', 'vote', 'van', 'love', 'five'],
  },
  LONG_SHORT: {
    sound: 'LONG_SHORT',
    summary: '긴 iː(sheep)는 입꼬리를 양옆으로 당겨 길게, 짧은 ɪ(ship)는 힘을 빼고 짧게.',
    mistake: 'ship과 sheep을 둘 다 "쉽"으로 같은 길이로 발음해요.',
    steps: [
      'iː: "이—"를 웃듯이 입꼬리를 당기고 길게 내요.',
      'ɪ: "이"와 "에" 사이 소리를 힘 빼고 짧게 내요.',
      'uː(pool)는 입술을 동그랗게 길게, ʊ(pull)는 힘 빼고 짧게.',
    ],
    examples: ['sheep', 'ship', 'leave', 'live', 'pool'],
  },
  FINAL_CONSONANT: {
    sound: 'FINAL_CONSONANT',
    summary: '단어 끝 자음을 빼먹지도, 뒤에 "으"를 붙이지도 말고 짧게 닫아요.',
    mistake: 'seat를 "시"로 끝내거나, "시트"처럼 뒤에 모음을 붙여요.',
    steps: [
      't·d·k로 끝나면 그 자리에서 혀나 목을 막고 멈춰요 (터뜨리지 않아도 됨).',
      'f·s·v로 끝나면 바람 소리를 짧게 남겨요.',
      '"으" 소리가 나오면 너무 길게 터뜨린 거예요.',
    ],
    examples: ['seat', 'road', 'beef', 'date', 'note'],
  },
};
