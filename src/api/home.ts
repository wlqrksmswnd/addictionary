import { SOUND_LABELS, SOUND_ORDER } from '../constants/sounds';
import { pickRecommended } from '../data/recommendations';
import type { HomeSummary, SoundPairId } from '../types/api';
import { dailyAccuracy, listHistory, streakDays, testedSoundCount, todayCount, weakSounds } from './history';
import { getSettings } from './settings';

/**
 * 홈 요약 — 기기에 쌓인 학습 기록(history.ts)으로 계산.
 * 서버 연동 후에는 GET /recommend + GET /history 로 교체 (frontend-plan.md 6-1).
 */
export async function getHomeSummary(): Promise<HomeSummary> {
  const entries = await listHistory();
  const weak = weakSounds(entries);

  // 추천 문장: 가장 약한 소리, 기록이 없으면 날짜마다 소리를 돌아가며
  const focus: SoundPairId = weak[0]?.id ?? SOUND_ORDER[Math.floor(Date.now() / 86_400_000) % SOUND_ORDER.length];
  const rec = pickRecommended(focus);

  return {
    recommended: {
      ...rec,
      focusSound: focus,
      reason: weak[0] ? `약한 소리 ${SOUND_LABELS[focus]} 연습` : `${SOUND_LABELS[focus]} 소리 연습`,
    },
    weakSounds: weak,
    testedSounds: testedSoundCount(entries),
    recentScores: dailyAccuracy(entries),
    streakDays: streakDays(entries),
    dailyGoal: { done: todayCount(entries), target: getSettings().dailyGoal },
  };
}
