# addictionary — 기본 프론트엔드 요소 기획

## Context
`pronunciation_app_plan.md`(2026-11-11 정리)의 확정 내용을 바탕으로, 앱(React Native + Expo + TypeScript) 쪽에서 무엇을 만들어야 하는지 화면·컴포넌트·상태·API 단위로 정리한다.
- 프론트 담당: 김우찬 / 구현 기간: 11월 3~4주 / 마감: 11-27
- 시연 전용(Android APK·Expo Go), 미국식 발음, 문장 20단어 이내
- 계산은 음소 단위, **화면은 단어 단위로 묶어 표시**하는 것이 기본 원칙

---

## 1. 내비게이션 구조 (React Navigation)

```
RootStack
├─ Onboarding (최초 1회: 마이크 권한, 조용한 환경 안내)
└─ MainTabs (하단 탭 4개)
   ├─ 홈        HomeStack:   Home → Practice(발음 검사) → Result → PhonemeDetail
   ├─ 내 문장   LibraryStack: MyList → AddItem → (Practice 재사용)
   ├─ 게임      GameStack:   GameHome → GameListen / GameSpeak → GameResult
   └─ 기록      HistoryStack: History → SessionDetail
```
- Practice·Result 화면은 홈/내 문장 양쪽에서 같은 컴포넌트를 쓴다(파라미터로 문장 전달).

## 2. 화면별 요소

### 2.1 홈
- 오늘의 추천 문장 카드 (취약 소리 기반, 기록 API)
- 내 취약 소리 Top 3 칩 (예: `R/L`, `TH`, `V/B`) → 누르면 해당 게임으로 이동
- 최근 점수 미니 그래프 (react-native-svg)
- 빠른 시작 버튼: "문장 연습", "게임 하기"

### 2.2 발음 검사 (Practice) — 핵심
- 목표 문장 표시 (단어별 분리, 탭하면 발음기호·뜻 툴팁)
- **예시 듣기** 버튼 (사전 음성 또는 TTS, 속도 0.75x/1x)
- **녹음 버튼** (상태: 대기 → 녹음 중(파형/레벨 애니메이션, 타이머) → 업로드·분석 중 → 완료)
  - 최대 녹음 길이 제한(예: 15초), 너무 짧으면 즉시 안내
- 내 녹음 다시 듣기
- 분석 중 로딩 상태 (단계 문구: "소리 나누는 중…", "채점 중…")

### 2.3 결과 (Result)
- **총점 0~100** 원형 게이지 + 등급 문구
  - 커스텀 문장 PCC 기준 미달 시: 총점 대신 "참고 결과" 배지 표시 (서버 플래그로 분기)
- **단어별 색상 하이라이트** 문장 (초록/노랑/빨강), 탭하면 PhonemeDetail로
- 틀린 소리 요약 리스트: "think — TH를 S처럼 발음" + 교정법 한 줄
- **억양 비교 그래프**(보조): 기준 pitch 곡선과 내 곡선 겹침, "참고용 억양 점수" 별도 표시 (총점에 합산 안 함)
- 하단 액션: 다시 녹음 / 예시 듣기 / 이 소리 게임으로 연습
- **재녹음 안내 상태:** 정렬 신뢰도 낮음 → 점수 대신 "다시 또박또박 읽어주세요" 화면

### 2.4 음소 상세 (PhonemeDetail, 바텀시트)
- 단어의 음소열 (예: `TH IH NG K`) 칩, 음소별 점수 색상
- 틀린 음소: 기대 소리 vs 실제로 들린 소리 (혼동 후보)
- 교정법 카드: 입모양/혀 위치 설명 텍스트(+이미지 선택), 예시 단어
- 해당 구간만 내 녹음 / 예시 음성 재생 (강제 정렬 시간 구간 사용)

### 2.5 내 문장 (MyList / AddItem)
- 목록: 단어·문장 탭 구분, 최근 점수 배지, 스와이프 삭제
- 추가 화면:
  - 입력창 + 글자/단어 수 카운터 (20단어 초과 시 비활성)
  - 단어 입력 시 Free Dictionary 조회 결과 미리보기 (뜻, 발음기호, 음성 재생)
  - 음성 없으면 "TTS로 생성됨" 표시
  - 저장 → 바로 연습 버튼

### 2.6 발음 맞추기 게임
- GameHome: 모드 선택(듣기/말하기), 소리 쌍 선택(R/L, F/P, V/B, TH, 장단모음, 어말 자음) — 취약 소리 우선 정렬
- **듣기 모드:** 음성 재생 → `ship` / `sheep` 2지선다 버튼 → 정답/오답 피드백
- **말하기 모드:** 제시 단어를 녹음 → 서버가 두 후보 확률 비교 → "sheep으로 들렸어요" 결과
- 공통: 진행 바(예: 10문제), 연속 정답 콤보, 하트/라이프(선택)
- GameResult: 정답률, 헷갈린 쌍, 다시 하기

### 2.7 학습 기록
- 기간별 평균 점수 꺾은선 그래프
- 취약 소리 랭킹 (막대)
- 세션 목록 → SessionDetail(당시 결과 화면 재사용, 읽기 전용)

### 2.8 공통/설정 (최소)
- 마이크 권한 거부 시 안내 화면 + 설정 이동
- 네트워크 오류 / 서버 분석 실패 토스트 + 재시도
- 사용자 식별: 로그인 없이 기기 UUID (시연용으로 충분)

## 3. 공통 컴포넌트

| 컴포넌트 | 역할 | 재사용처 |
|---|---|---|
| `RecordButton` | 녹음 상태 머신, 레벨 미터, 최대 길이 | Practice, GameSpeak |
| `AudioPlayButton` | URL/로컬 재생, 속도, 구간(start~end) 재생 | 전역 |
| `ScoreGauge` | 원형 점수 (svg) | Result, History |
| `HighlightedSentence` | 단어별 색상 + 탭 이벤트 | Result, SessionDetail |
| `PhonemeChip` | 음소 + 점수 색 | PhonemeDetail |
| `PitchChart` | 두 pitch 곡선 겹침 (svg) | Result |
| `TipCard` | 교정법 카드 | PhonemeDetail, Result |
| `MinimalPairButtons` | 2지선다 | GameListen |
| `LoadingSteps`, `ErrorState`, `EmptyState` | 상태 화면 | 전역 |

색 기준(점수): 80↑ 초록, 50~79 노랑, 50↓ 빨강 — 색맹 대비해 아이콘/밑줄도 함께.

## 4. 녹음·오디오 처리 (expo-audio)
- 녹음 포맷: 모노, 가능하면 16kHz (안 되면 그대로 업로드, 서버 FFmpeg 변환)
- 업로드: `multipart/form-data` (audio + sentence_id 또는 text)
- 재생: 결과의 단어/음소 `start_ms`, `end_ms`로 구간 재생

## 5. 상태 관리·폴더 구조
- 서버 데이터: TanStack Query(캐싱·재시도), 로컬 UI 상태: React state / 가벼운 Zustand
- 구조 예시:
```
src/
  api/        (client.ts, assess.ts, items.ts, game.ts, history.ts)
  navigation/
  screens/    (Home, Practice, Result, PhonemeDetail, MyList, AddItem, Game*, History*)
  components/ (위 표)
  hooks/      (useRecorder, useAudioPlayer)
  types/      (API 응답 타입)
  constants/  (색, 소리 쌍 목록)
```

## 6. 백엔드와 맞춰야 할 API 응답 (유성우 님과 합의 필요)
```ts
// POST /assess
type AssessResult = {
  status: 'ok' | 'retry';          // retry = 정렬 신뢰도 낮음
  score: number | null;             // PCC 기준 미달이면 null
  isReference: boolean;             // 참고 결과 여부
  words: { text: string; score: number; startMs: number; endMs: number;
           phonemes: { symbol: string; score: number; heard?: string; tipId?: string;
                       startMs: number; endMs: number }[] }[];
  intonation?: { ref: number[]; user: number[]; score: number }; // 참고용
  userAudioUrl: string; refAudioUrl: string;
};
```
그 외: `GET/POST/DELETE /items`(내 문장, 사전 조회 포함), `GET /tips`(교정법 표), `GET /game/questions`, `POST /game/speak`, `GET /history`, `GET /recommend`.
→ 서버 완성 전엔 **목(mock) JSON**으로 화면부터 개발.

## 7. 구현 우선순위 (11월 3~4주)
1. **P0 (3주 차):** 네비게이션 뼈대, Practice(녹음·재생) → Result(총점·단어 하이라이트·재녹음 상태), mock API
2. **P0:** 내 문장 추가(사전 조회·TTS 표시), PhonemeDetail + 교정법
3. **P1 (4주 차 초):** 게임 듣기 모드 → 말하기 모드, 실제 서버 연동
4. **P2:** 억양 그래프, 학습 기록/홈 추천
- 원 기획의 축소 순서와 동일하게 시간이 부족하면 **억양 그래프 → 학습 기록** 순으로 제외 (홈은 빠른 시작 버튼만 남김)

## 8. 아직 정해지지 않아 화면에 영향 주는 항목
- ~~서비스 이름~~ → **addictionary로 확정**. 로고는 미정
- 억양 점수 합산 여부 → Result 레이아웃 (현재안: 항상 별도 표시)
- 교정법 표 20~30개 → TipCard 콘텐츠 (이미지 포함 여부)
- TTS 모델 → 예시 음성 지연 시간에 따라 로딩 표시 필요 여부

---

## ▶ 이번 구현 범위: 1장(네비게이션 뼈대) + 2.1 홈까지
위치: `C:\Users\wlqrk\Desktop\Addictionary` (현재 빈 폴더, git 아님)

1. `npx create-expo-app@latest . --template blank-typescript` 로 Expo + TS 프로젝트 생성
2. 의존성: `@react-navigation/native`, `@react-navigation/native-stack`, `@react-navigation/bottom-tabs`, `react-native-screens`, `react-native-safe-area-context`, `react-native-svg` (`npx expo install`로 SDK 호환 버전)
3. `src/navigation/`: RootStack(온보딩은 이번엔 생략) → MainTabs 4개(홈/내 문장/게임/기록). 홈 외 탭과 Practice 화면은 "준비 중" 플레이스홀더
4. `src/screens/HomeScreen.tsx`:
   - 상단 인사 + 앱 이름 addictionary
   - 오늘의 추천 문장 카드 (문장, 이유 "TH 소리 연습", 연습 시작 버튼 → Practice 플레이스홀더로 이동)
   - 취약 소리 Top 3 칩 (탭 → 게임 탭으로 이동, 소리 쌍 파라미터 전달)
   - 최근 점수 미니 그래프 (`src/components/ScoreSparkline.tsx`, react-native-svg 꺾은선 + 점)
   - 빠른 시작 버튼 2개 ("문장 연습", "게임 하기")
   - 로딩/에러/빈 상태 (기록 없을 때 "첫 문장을 연습해보세요")
5. `src/api/home.ts`: `getHomeSummary()` — 지금은 mock JSON을 지연 후 반환 (나중에 `GET /recommend`, `/history`로 교체). 타입은 `src/types/api.ts`
6. `src/constants/theme.ts`: 색(점수 3단계 포함), 간격, 폰트 크기

검증: `npx tsc --noEmit` 통과, `npx expo start --web`(react-native-web 설치)으로 브라우저 패널에서 홈 화면 렌더·탭 이동·버튼 이동 확인. 실제 기기는 사용자가 Expo Go로 확인.

## 검증 방법
- Expo Go(Android)에서 mock 데이터로 전 화면 흐름 클릭 테스트: 홈 → 연습 → 결과 → 음소 상세 → 게임 → 기록
- 녹음 권한 거부, 15초 초과, 서버 `retry` 응답, `isReference: true`, 네트워크 끊김 각각 화면 확인
- 서버 연동 후 실제 녹음 1건으로 단어 하이라이트·구간 재생 시간 일치 확인

---

## 추가: 발음 표시 개선 (2026-11-23)
- **1단계 (완료)**: CMU 발음 사전 기반 발음기호 + 목표 소리 강조·태그, 기기 TTS 듣기/느리게 — `PhonemeText`, `ListenControls`
- **2단계 (나중)**: 강세 음절 표시, 문장 단어별 발음기호, 원어민 음성 느리게 재생
- 한글 발음 표기("띵크")는 한국어식 발음 습관을 굳히므로 넣지 않음
