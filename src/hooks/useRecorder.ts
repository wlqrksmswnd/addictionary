import { useCallback, useEffect, useRef, useState } from 'react';
import {
  RecordingPresets,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
  useAudioRecorder,
} from 'expo-audio';

export type RecorderPhase = 'idle' | 'recording' | 'stopped';
export type MicPermission = 'unknown' | 'granted' | 'denied';

type Result = { uri: string | null; durationMs: number };

/**
 * 발음 검사 녹음 (expo-audio). 최대 길이가 지나면 자동으로 멈춘다.
 * 녹음 파일은 서버로 보낼 때(POST /evaluate, /game/speak) 그대로 쓰면 됨 — 서버가 16kHz로 변환.
 */
export function useRecorder({ maxMs = 15000, onAutoStop }: { maxMs?: number; onAutoStop?: (r: Result) => void } = {}) {
  const recorder = useAudioRecorder({ ...RecordingPresets.HIGH_QUALITY, isMeteringEnabled: true });
  const [phase, setPhase] = useState<RecorderPhase>('idle');
  const [permission, setPermission] = useState<MicPermission>('unknown');
  const [elapsedMs, setElapsedMs] = useState(0);
  const [level, setLevel] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  /** 녹음 시작 시각. 안드로이드는 getStatus().durationMillis 갱신이 늦어 짧은 녹음이 0초로 잡힐 수 있어 실제 경과 시간과 함께 본다 */
  const startedAt = useRef<number | null>(null);
  const autoStop = useRef(onAutoStop);
  autoStop.current = onAutoStop;

  const clearTimer = () => {
    if (timer.current) clearInterval(timer.current);
    timer.current = null;
  };

  const stop = useCallback(async (): Promise<Result> => {
    clearTimer();
    const wallMs = startedAt.current ? Date.now() - startedAt.current : 0;
    startedAt.current = null;
    let durationMs = wallMs;
    try {
      durationMs = Math.max(recorder.getStatus().durationMillis ?? 0, wallMs);
      await recorder.stop();
    } catch {
      // 이미 멈춘 경우
    }
    await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true }).catch(() => {});
    setPhase('stopped');
    setLevel(0);
    return { uri: recorder.uri ?? null, durationMs };
  }, [recorder]);

  const start = useCallback(async () => {
    setError(null);
    const perm = await requestRecordingPermissionsAsync();
    if (!perm.granted) {
      setPermission('denied');
      return false;
    }
    setPermission('granted');
    try {
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
    } catch (e) {
      setError(e instanceof Error ? e.message : '녹음을 시작하지 못했어요.');
      return false;
    }
    startedAt.current = Date.now();
    setElapsedMs(0);
    setPhase('recording');
    timer.current = setInterval(async () => {
      const s = recorder.getStatus();
      const ms = Math.max(s.durationMillis ?? 0, startedAt.current ? Date.now() - startedAt.current : 0);
      setElapsedMs(ms);
      // 데시벨(-160~0)을 0~1로 (조용함 -60dB 이하 = 0)
      if (typeof s.metering === 'number') setLevel(Math.max(0, Math.min(1, (s.metering + 60) / 60)));
      if (ms >= maxMs) {
        const r = await stop();
        autoStop.current?.(r);
      }
    }, 150);
    return true;
  }, [recorder, maxMs, stop]);

  const reset = useCallback(() => {
    setPhase('idle');
    setElapsedMs(0);
  }, []);

  // 화면을 떠나면 녹음 중지
  useEffect(
    () => () => {
      clearTimer();
      if (recorder.getStatus().isRecording) recorder.stop().catch(() => {});
    },
    [recorder],
  );

  return { phase, permission, elapsedMs, level, error, start, stop, reset };
}
