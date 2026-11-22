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

/** 태그 표시 순서 */
export const SOUND_ORDER: SoundPairId[] = ['TH', 'R_L', 'F_P', 'V_B', 'LONG_SHORT', 'FINAL_CONSONANT'];
