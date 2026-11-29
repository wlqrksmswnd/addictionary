import AsyncStorage from '@react-native-async-storage/async-storage';
import { SOUND_LABELS, SOUND_ORDER } from '../constants/sounds';
import { MINIMAL_PAIRS } from '../data/minimalPairs';
import type { AssessResult, Category, ScorePoint, SoundPairId, WeakSound } from '../types/api';
import { clearRecordings, keepRecording } from './recordings';

/**
 * 학습 기록 (기기 안 저장). 게임 결과와 발음 검사 시도를 쌓아서 홈·기록 화면이 계산한다.
 * - 백엔드에는 게임 기록 API가 없어서 기기에 둔다.
 * - 발음 검사는 로그인(서버 토큰) 상태면 서버도 /evaluate 때 자동으로 기록(/me/history)하지만,
 *   기록 상세(결과 전체·녹음 구간 재생)는 서버가 돌려주지 않아서 기기 기록을 쓴다.
 */

export type GameAnswer = { sound: SoundPairId; word: string; correct: boolean };

export type GameSession = {
  kind: 'game';
  id: string;
  /** ISO 시각 */
  at: string;
  /** listen = 듣고 고르기, speak = 말하고 맞히기 */
  mode: 'listen' | 'speak';
  sound: SoundPairId | 'MIXED';
  total: number;
  correct: number;
  bestCombo: number;
  answers: GameAnswer[];
};

export type PracticeAttempt = {
  kind: 'practice';
  id: string;
  at: string;
  text: string;
  itemId?: string;
  /** 학습 카테고리에서 연습했으면 그 카테고리 id */
  categoryId?: string;
  /** 발음 점수. mock(예시 결과)이면 통계에서 제외 */
  score: number | null;
  isMock: boolean;
  /** 결과 전체 (기록 상세용). 2026-11-28 이전 기록에는 없음 */
  result?: AssessResult;
  /** 보관한 녹음 파일 주소 (recordings.ts) */
  audioUri?: string | null;
};

export type HistoryEntry = GameSession | PracticeAttempt;

const STORAGE_KEY = 'addictionary.history.v1';
const listeners = new Set<() => void>();

async function readAll(): Promise<HistoryEntry[]> {
  try {
    const raw = await AsyncStorage.getItem(STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? (parsed as HistoryEntry[]) : [];
  } catch {
    return [];
  }
}

async function append(entry: HistoryEntry) {
  const all = await readAll();
  all.push(entry);
  await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(all));
  listeners.forEach((l) => l());
}

const newId = () => `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

export async function addGameSession(s: Omit<GameSession, 'kind' | 'id' | 'at'>) {
  await append({ kind: 'game', id: newId(), at: new Date().toISOString(), ...s });
}

/** 저장하고 기록 id를 돌려줌. 녹음은 문서 폴더로 복사해 보관 */
export async function addPracticeAttempt(p: Omit<PracticeAttempt, 'kind' | 'id' | 'at'>) {
  const id = newId();
  const audioUri = p.audioUri !== undefined ? keepRecording(p.audioUri, id) : undefined;
  await append({ kind: 'practice', id, at: new Date().toISOString(), ...p, audioUri });
  return id;
}

export async function getPracticeAttempt(id: string): Promise<PracticeAttempt | null> {
  const found = (await readAll()).find((e) => e.id === id);
  return found?.kind === 'practice' ? found : null;
}

export async function listHistory(): Promise<HistoryEntry[]> {
  return (await readAll()).sort((a, b) => b.at.localeCompare(a.at));
}

export async function clearHistory() {
  await AsyncStorage.removeItem(STORAGE_KEY);
  clearRecordings();
  listeners.forEach((l) => l());
}

/** 기록이 바뀌면 알림 (홈·기록 화면 새로고침용) */
export function onHistoryChange(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

// ---- 계산 ----

/** 기기 시간대 기준 YYYY-MM-DD */
export function dayKey(d: Date | string) {
  const date = typeof d === 'string' ? new Date(d) : d;
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

/** 오늘 연습 횟수 (게임 한 판 = 1, 발음 검사 한 번 = 1) */
export function todayCount(entries: HistoryEntry[], now = new Date()) {
  const today = dayKey(now);
  return entries.filter((e) => dayKey(e.at) === today).length;
}

/** 연속 학습 일수 (오늘 또는 어제까지 이어진 날 수) */
export function streakDays(entries: HistoryEntry[], now = new Date()) {
  const days = new Set(entries.map((e) => dayKey(e.at)));
  const cursor = new Date(now);
  if (!days.has(dayKey(cursor))) cursor.setDate(cursor.getDate() - 1); // 오늘 아직 안 했어도 어제까지 이어졌으면 유지
  let count = 0;
  while (days.has(dayKey(cursor))) {
    count++;
    cursor.setDate(cursor.getDate() - 1);
  }
  return count;
}

export type SoundStat = { sound: SoundPairId; total: number; correct: number; accuracy: number };

/** 소리별 게임 정답률 */
export function soundStats(entries: HistoryEntry[]): SoundStat[] {
  const acc = new Map<SoundPairId, { total: number; correct: number }>();
  for (const e of entries) {
    if (e.kind !== 'game') continue;
    for (const a of e.answers) {
      const s = acc.get(a.sound) ?? { total: 0, correct: 0 };
      s.total++;
      if (a.correct) s.correct++;
      acc.set(a.sound, s);
    }
  }
  return SOUND_ORDER.filter((s) => acc.has(s)).map((sound) => {
    const { total, correct } = acc.get(sound)!;
    return { sound, total, correct, accuracy: Math.round((correct / total) * 100) };
  });
}

/** 이 정답률 미만이면 "약한 소리" (점수 3단계의 good 기준과 같음) */
export const WEAK_THRESHOLD = 80;

/** 3문제 이상 풀어서 정답률을 믿을 만한 소리 수 */
export function testedSoundCount(entries: HistoryEntry[]) {
  return soundStats(entries).filter((s) => s.total >= 3).length;
}

/** 약한 소리 (정답률 낮은 순, 3문제 이상 푼 소리 중 80% 미만만) */
export function weakSounds(entries: HistoryEntry[], limit = 3): WeakSound[] {
  return soundStats(entries)
    .filter((s) => s.total >= 3 && s.accuracy < WEAK_THRESHOLD)
    .sort((a, b) => a.accuracy - b.accuracy)
    .slice(0, limit)
    .map((s) => {
      const [a, b] = MINIMAL_PAIRS[s.sound][0];
      return { id: s.sound, label: SOUND_LABELS[s.sound], score: s.accuracy, example: `${a} / ${b}` };
    });
}

/** 날짜별 게임 정답률 (최근 7일 중 기록 있는 날) */
export function dailyAccuracy(entries: HistoryEntry[], days = 7): ScorePoint[] {
  const byDay = new Map<string, { total: number; correct: number }>();
  for (const e of entries) {
    if (e.kind !== 'game') continue;
    const k = dayKey(e.at);
    const d = byDay.get(k) ?? { total: 0, correct: 0 };
    d.total += e.total;
    d.correct += e.correct;
    byDay.set(k, d);
  }
  return [...byDay.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .slice(-days)
    .map(([date, d]) => ({ date, score: Math.round((d.correct / d.total) * 100) }));
}

/** 연습한 적 있는 항목 id (예시 결과여도 "연습함"으로 셈 — 점수 통계에는 안 들어감) */
export function practicedItemIds(entries: HistoryEntry[]): Set<string> {
  const ids = new Set<string>();
  for (const e of entries) if (e.kind === 'practice' && e.itemId) ids.add(e.itemId);
  return ids;
}

export type CategoryProgress = { done: number; total: number; ratio: number };

/** 카테고리 진행률: 항목 중 연습한 개수 */
export function categoryProgress(category: Category, practiced: Set<string>): CategoryProgress {
  const total = category.items.length;
  const done = category.items.filter((i) => practiced.has(i.id)).length;
  return { done, total, ratio: total ? done / total : 0 };
}
