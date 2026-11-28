import { useEffect, useState } from 'react';
import { listHistory, onHistoryChange, streakDays, todayCount } from '../api/history';
import { useSettings } from '../api/settings';

export type TodayStats = { streak: number; done: number; target: number };

/** 연속 학습 일수와 오늘 목표 진행 (상단 바). 기록이 쌓이면 다시 계산 */
export function useTodayStats(): TodayStats | null {
  const { dailyGoal } = useSettings();
  const [counts, setCounts] = useState<{ streak: number; done: number } | null>(null);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const entries = await listHistory();
        if (alive) setCounts({ streak: streakDays(entries), done: todayCount(entries) });
      } catch (e) {
        console.warn('오늘 기록 계산 실패', e); // 상단 숫자만 빠지고 화면은 그대로
      }
    };
    load();
    const off = onHistoryChange(load);
    return () => {
      alive = false;
      off();
    };
  }, []);

  return counts ? { ...counts, target: dailyGoal } : null;
}
