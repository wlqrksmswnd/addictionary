/** 한국인 우선 대상 오류(소리 쌍) */
export type SoundPairId = 'R_L' | 'F_P' | 'V_B' | 'TH' | 'LONG_SHORT' | 'FINAL_CONSONANT';

export type RecommendedSentence = {
  id: string;
  text: string;
  focusSound: SoundPairId;
  /** 추천 이유 (예: "TH 소리 연습") */
  reason: string;
  /** 이 문장이 속한 학습 카테고리 (진행률 반영용) */
  categoryId?: string;
};

export type WeakSound = {
  id: SoundPairId;
  label: string;
  /** 0~100, 최근 연습에서의 해당 소리 평균 점수 */
  score: number;
  example: string;
};

export type ScorePoint = {
  /** ISO 날짜 (YYYY-MM-DD) */
  date: string;
  score: number;
};

/** 홈 화면용 요약 — 서버 연동 시 GET /recommend + GET /history 조합 */
export type HomeSummary = {
  recommended: RecommendedSentence | null;
  /** 정답률 80% 미만인 소리 (낮은 순, 최대 3개) */
  weakSounds: WeakSound[];
  /** 3문제 이상 풀어 본 소리 수 — 0이면 아직 약한 소리를 판단할 기록이 없음 */
  testedSounds: number;
  recentScores: ScorePoint[];
  streakDays: number;
  /** 오늘 목표: 오늘 연습 횟수 / 목표 횟수 (게임 한 판·발음 검사 한 번 = 1회) */
  dailyGoal: { done: number; target: number };
};

/** 내 단어·문장 (2.5) */
export type StudyItemType = 'word' | 'sentence';

export type StudyItem = {
  id: string;
  type: StudyItemType;
  text: string;
  /** 단어만: Free Dictionary 발음기호 (예: /θɪŋk/) */
  ipa?: string;
  /** 단어만: 원어민 음성 mp3. 없으면 나중에 서버 TTS로 생성 */
  audioUrl?: string;
  createdAt: string;
  /** 마지막 발음 검사 점수 (아직 연습 전이면 없음) */
  lastScore?: number;
};

/** Free Dictionary 조회 결과 중 앱에서 쓰는 부분 (뜻은 쓰지 않음) */
export type WordLookup = {
  word: string;
  ipa?: string;
  audioUrl?: string;
};

/**
 * 2.3 발음 검사 결과. 서버 `POST /evaluate` 응답(backend/docs/api_schema.md)을 src/api/assess.ts가 이 형태로 바꾼다.
 * 시간은 녹음 시작 기준 밀리초.
 */
export type PhonemeErrorType = 'substitution' | 'deletion' | 'insertion';

export type PhonemeScore = {
  /** CMU 음소 (예: 'TH'). 덧붙인 소리(insertion)는 들린 음소 */
  symbol: string;
  /** 학습자용 발음기호 (예: 'θ') */
  ipa: string;
  /** 0~100 */
  score: number;
  /** 실제로 들린 소리 (틀렸을 때). 빠뜨린 소리는 '(빠짐)' */
  heard?: string;
  /** 서버가 판정한 오류 유형. 없으면 오류로 판정하지 않음(점수는 낮을 수 있음) */
  errorType?: PhonemeErrorType;
  /** 서버가 준 한국어 교정 팁 */
  tip?: string;
  /** 우선 대상 소리면 그 소리 → 교정법 연결 */
  sound?: SoundPairId;
  startMs: number;
  endMs: number;
};

export type WordScore = {
  text: string;
  /** 0~100. 발음 사전에 없는 단어는 null */
  score: number | null;
  startMs: number;
  endMs: number;
  phonemes: PhonemeScore[];
};

/** 억양 곡선의 한 점: 시각(초) · 반음 */
export type PitchPoint = { t: number; semitone: number };

export type Intonation = {
  /** 0~100 */
  score: number;
  /** native = 원어민 녹음 기준(총점 반영), tts = AI 음성 기준(참고용) */
  reference: 'native' | 'tts';
  countsTowardTotal: boolean;
  /** 같은 길이, i번째 점끼리 대응 */
  userCurve: PitchPoint[];
  refCurve: PitchPoint[];
};

export type AssessResult = {
  /** retry = 녹음 품질 문제로 채점 불가 → 다시 녹음 안내 */
  status: 'ok' | 'retry';
  /** retry일 때 이유 코드 (no_speech, too_short …). 화면 문구는 assess.ts의 retryMessage() */
  retryReason?: string | null;
  score: number | null;
  /** 실제 AI 모델이 아닌 결과 (서버 mock 모델 또는 개발용 예시) */
  isMock: boolean;
  words: WordScore[];
  /** 억양 비교. 분석할 수 없으면 null */
  intonation: Intonation | null;
};

/**
 * 학습 카테고리 (소리별·상황별). 지금은 앱 안 임시 데이터(src/data/categories.ts),
 * 백엔드 완성 후 GET /categories 응답 형식 — 백엔드와 합의 필요.
 */
export type CategoryKind = 'sound' | 'situation';

export type CategoryIcon = 'user' | 'cup' | 'plane' | 'briefcase' | 'chat';

export type CategoryItem = {
  /** 고정 id — 학습 기록(PracticeAttempt.itemId)과 연결되므로 바꾸지 않음 */
  id: string;
  type: StudyItemType;
  text: string;
};

export type Category = {
  id: string;
  kind: CategoryKind;
  title: string;
  description: string;
  /** 소리별 카테고리만: 대상 소리 */
  sound?: SoundPairId;
  /** 상황별 카테고리만: 아이콘 */
  icon?: CategoryIcon;
  items: CategoryItem[];
};
