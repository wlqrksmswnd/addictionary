import { useSyncExternalStore } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';

/**
 * 앱 설정 (기기 안에 저장). 화면 밖 코드(tts, Button3D)도 getSettings()로 읽을 수 있게 단순한 저장소로 만듦.
 * 서버 연동 후에도 기기별 설정이라 그대로 기기에 둔다.
 */
export type Settings = {
  /** 오늘 목표 문장 수 */
  dailyGoal: number;
  /** 기본 말하기 속도 (듣기·속도 버튼이 이 값에서 시작). 이름은 예전 "느리게 속도" 저장값과 호환하려고 유지 */
  slowRate: number;
  /** 버튼 누를 때 진동 */
  haptics: boolean;
  /** 백엔드 서버 주소. 비우면 빌드할 때 넣은 EXPO_PUBLIC_API_BASE_URL (src/api/client.ts) */
  serverUrl: string;
};

export const DEFAULT_SETTINGS: Settings = { dailyGoal: 3, slowRate: 1, haptics: true, serverUrl: '' };

export const DAILY_GOAL_RANGE = { min: 1, max: 10 } as const;
/** 말하기 속도 단계 — 설정의 기본 속도 선택지이자 듣기 옆 속도 버튼이 도는 순서 */
export const SPEED_STEPS: readonly number[] = [0.5, 0.7, 0.85, 1];

/** 속도 버튼을 한 번 누르면 다음 단계로 (끝이면 처음으로). 단계에 없는 값이면 처음 단계 */
export function nextSpeed(rate: number) {
  const i = SPEED_STEPS.indexOf(rate);
  return SPEED_STEPS[(i + 1) % SPEED_STEPS.length];
}

const STORAGE_KEY = 'addictionary.settings.v1';

let settings: Settings = DEFAULT_SETTINGS;
const listeners = new Set<() => void>();

function emit() {
  listeners.forEach((l) => l());
}

/** 앱 시작 시 한 번 */
export async function loadSettings() {
  try {
    const raw = await AsyncStorage.getItem(STORAGE_KEY);
    if (raw) settings = { ...DEFAULT_SETTINGS, ...(JSON.parse(raw) as Partial<Settings>) };
  } catch {
    settings = DEFAULT_SETTINGS;
  }
  emit();
}

export function getSettings() {
  return settings;
}

export async function updateSettings(patch: Partial<Settings>) {
  settings = { ...settings, ...patch };
  emit();
  try {
    await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
  } catch {
    // 저장 실패해도 이번 실행 동안은 적용됨
  }
}

export async function resetSettings() {
  // 서버 주소는 학습 설정이 아니라서 유지
  await updateSettings({ ...DEFAULT_SETTINGS, serverUrl: settings.serverUrl });
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useSettings() {
  return useSyncExternalStore(subscribe, getSettings, getSettings);
}
