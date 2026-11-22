/** 한국인 우선 대상 오류(소리 쌍) */
export type SoundPairId = 'R_L' | 'F_P' | 'V_B' | 'TH' | 'LONG_SHORT' | 'FINAL_CONSONANT';

export type RecommendedSentence = {
  id: string;
  text: string;
  focusSound: SoundPairId;
  /** 추천 이유 (예: "TH 소리 연습") */
  reason: string;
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
  weakSounds: WeakSound[];
  recentScores: ScorePoint[];
  streakDays: number;
  /** 오늘 목표: 연습한 문장 수 / 목표 문장 수 */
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
