import { useCallback, useEffect, useRef, useState } from 'react';
import { useAudioPlayer } from 'expo-audio';
import { stopSpeaking } from '../api/tts';

/** 짧은 음소도 들리게 앞뒤로 조금 더 튼다 */
const PAD_MS = 80;

/**
 * 녹음 파일의 한 구간(시작~끝, 밀리초)만 재생 — 결과 화면의 단어·음소 구간 듣기.
 * 서버(/evaluate)의 start_sec·end_sec은 녹음 시작 기준이라 그대로 쓴다.
 * expo-audio에는 "여기까지 재생"이 없어서 시작점으로 이동 → 재생 → 구간 길이만큼 지나면 멈춘다.
 */
export function useSegmentPlayer(uri: string | null) {
  const player = useAudioPlayer(uri);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [activeKey, setActiveKey] = useState<string | null>(null);

  const clear = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  };

  const stop = useCallback(() => {
    clear();
    try {
      player.pause();
    } catch {
      // 이미 해제됨
    }
    setActiveKey(null);
  }, [player]);

  useEffect(() => () => clear(), []);

  const playSegment = useCallback(
    async (startMs: number, endMs: number, key: string) => {
      if (!uri) return;
      stopSpeaking();
      clear();
      const from = Math.max(0, startMs - PAD_MS);
      const to = endMs + PAD_MS;
      try {
        await player.seekTo(from / 1000);
        player.play();
        setActiveKey(key);
        timer.current = setTimeout(() => {
          player.pause();
          setActiveKey(null);
        }, to - from);
      } catch {
        setActiveKey(null);
      }
    },
    [player, uri],
  );

  return { playSegment, stop, activeKey, available: !!uri };
}
