import type { HomeSummary } from '../types/api';

/**
 * 서버 완성 전까지 쓰는 mock.
 * 화면 상태 확인용으로 'normal' | 'empty' | 'error' 중 하나로 바꿔 보세요.
 */
const MOCK_SCENARIO: 'normal' | 'empty' | 'error' = 'normal';

const MOCK_DELAY_MS = 600;

const normal: HomeSummary = {
  recommended: {
    id: 's-001',
    text: 'I think three of them are thirsty.',
    focusSound: 'TH',
    reason: 'TH 소리 연습',
  },
  weakSounds: [
    { id: 'TH', label: 'TH', score: 48, example: 'think / sink' },
    { id: 'R_L', label: 'R / L', score: 61, example: 'right / light' },
    { id: 'V_B', label: 'V / B', score: 72, example: 'very / berry' },
  ],
  recentScores: [
    { date: '2026-11-10', score: 58 },
    { date: '2026-11-11', score: 63 },
    { date: '2026-11-12', score: 60 },
    { date: '2026-11-13', score: 68 },
    { date: '2026-11-14', score: 71 },
    { date: '2026-11-15', score: 69 },
    { date: '2026-11-16', score: 76 },
  ],
  streakDays: 4,
  dailyGoal: { done: 2, target: 3 },
};

const empty: HomeSummary = {
  recommended: {
    id: 's-000',
    text: 'The weather is really nice today.',
    focusSound: 'R_L',
    reason: '첫 연습 추천 문장',
  },
  weakSounds: [],
  recentScores: [],
  streakDays: 0,
  dailyGoal: { done: 0, target: 3 },
};

export async function getHomeSummary(): Promise<HomeSummary> {
  await new Promise((r) => setTimeout(r, MOCK_DELAY_MS));
  if (MOCK_SCENARIO === 'error') throw new Error('서버에 연결할 수 없어요.');
  return MOCK_SCENARIO === 'empty' ? empty : normal;
}
