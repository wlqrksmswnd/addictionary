import type { SoundPairId } from '../types/api';

/** 우선 대상 소리 6가지의 표시 이름 (태그·게임 등에서 공통 사용) */
export const SOUND_LABELS: Record<SoundPairId, string> = {
  TH: 'TH',
  R_L: 'R / L',
  F_P: 'F / P',
  V_B: 'V / B',
  LONG_SHORT: '장단모음',
  FINAL_CONSONANT: '끝 자음',
};

/**
 * 소리를 대표하는 발음기호 (학습 탭 배지). 짧고 폭이 일정해 작은 배지에 들어감.
 * 앱의 다른 발음기호(PhonemeText)처럼 시스템 글꼴로 표시 — Nunito에는 θ·ɪ 같은 IPA 글자가 없음
 */
export const SOUND_IPA: Record<SoundPairId, string> = {
  TH: 'θ ð',
  R_L: 'r l',
  F_P: 'f p',
  V_B: 'v b',
  LONG_SHORT: 'iː ɪ',
  FINAL_CONSONANT: 't d',
};

/** 태그 표시 순서 */
export const SOUND_ORDER: SoundPairId[] = ['TH', 'R_L', 'F_P', 'V_B', 'LONG_SHORT', 'FINAL_CONSONANT'];
