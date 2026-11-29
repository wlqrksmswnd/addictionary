import { audioFileInfo } from './assess';
import { apiUpload } from './client';

/**
 * 말하고 맞히기 판정 = 백엔드 `POST /game/speak` (multipart: audio, target, alternative).
 * 서버가 같은 녹음을 두 단어의 음소열에 각각 정렬해 어느 쪽에 더 가깝게 들렸는지 알려준다.
 */
export type SpeakJudgement = {
  status: 'ok' | 'retry';
  retryReason: string | null;
  /** target = 제시한 단어로 들림(정답), alternative = 헷갈리는 짝으로 들림, unclear = 판단하기 어려움 */
  heard: 'target' | 'alternative' | 'unclear' | null;
  targetScore: number | null;
  alternativeScore: number | null;
  isMock: boolean;
};

type RawSpeak = {
  status: 'ok' | 'retry';
  retry_reason: string | null;
  heard: 'target' | 'alternative' | 'unclear' | null;
  target_score: number | null;
  alternative_score: number | null;
  meta: { model_backend: string; latency_ms: number };
};

export async function judgeSpoken(audioUri: string, target: string, alternative: string): Promise<SpeakJudgement> {
  const { ext, mimeType } = audioFileInfo(audioUri);
  const raw = await apiUpload<RawSpeak>(
    '/game/speak',
    { uri: audioUri, fieldName: 'audio', mimeType, fileName: `word.${ext}` },
    { target, alternative },
    30000,
  );
  return {
    status: raw.status,
    retryReason: raw.retry_reason,
    heard: raw.heard,
    targetScore: raw.target_score,
    alternativeScore: raw.alternative_score,
    isMock: raw.meta.model_backend === 'mock' || raw.meta.model_backend === 'fake',
  };
}
