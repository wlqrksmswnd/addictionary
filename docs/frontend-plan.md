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

### 2.5 학습 (카테고리 + 내 문장) — 2026-11-26 혼합안으로 변경
- **학습 탭**: 미리 만든 카테고리를 기본 학습 경로로, 직접 추가(내 문장)는 그대로 유지
  - 맨 위 "내 문장" 카드(개수) + 추가 버튼
  - **소리별 6개**(TH, R/L, F/P, V/B, 장단모음, 끝 자음 — 단어 4 + 문장 6), 약한 소리 카테고리를 앞으로 + "약한 소리" 표시
  - **상황별 5개**(자기소개, 카페·식당, 공항·여행, 면접·회사, 일상 대화 — 문장 8)
  - 카드마다 진행률(연습한 항목 수 / 전체)
- **카테고리 상세**: 진행률, "이어서 연습"(안 한 다음 항목), 소리별이면 "게임으로 연습" + 교정법 한 줄, 항목 목록(완료 체크, 듣기, 상황별 문장은 많이 나오는 소리 2개 태그)
- 결과 화면: 카테고리에서 연습했으면 "다음 문장" 버튼
- 카테고리 데이터는 지금 앱 안 임시 파일(`src/data/categories.ts`), **나중에 백엔드가 관리**(`GET /categories`) — 6-1 참고
- **내 문장(MyList / AddItem)** — 학습 탭에서 들어가는 화면
  - 목록: 단어·문장 탭 구분, 최근 점수 배지, 삭제
  - 추가 화면: 입력창 + 글자/단어 수 카운터 (20단어 초과 시 비활성), 단어 입력 시 Free Dictionary 조회 결과 미리보기 (발음기호, 음성 재생), 저장 → 바로 연습 버튼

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

> **2026-11-28 결정: 앱이 백엔드 실제 API에 맞춘다.** 아래 6·6-1·6-2는 초안 기록으로 남겨 두고, 실제 형식은 [backend/docs/api_schema.md](../backend/docs/api_schema.md), 앱 쪽 연결은 PROGRESS.md "백엔드 연결"을 따른다. "참고 결과"(`isReference`)는 쓰지 않는다.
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

## 6-1. 백엔드 전환 계획 — 지금은 프론트가 외부 API를 직접 호출 (2026-11-25 기록)
백엔드가 없어서 **TTS·단어 정보 등을 앱에서 외부 서비스로 직접 요청**하고 있다. 백엔드가 완성되면 **모두 우리 서버로 요청**하도록 바꾼다.

**원칙**
- 화면 코드는 `src/api/*` 함수만 호출한다 (지금도 그렇게 되어 있음). 전환할 때는 **`src/api` 파일 안쪽만** 서버 호출로 바꾸고, 함수 이름·반환 타입은 그대로 둔다 → 화면 수정 없음.
- 서버 주소는 `EXPO_PUBLIC_API_BASE_URL`(`.env.local`)로 받고, 공통 요청 함수 `src/api/client.ts`(타임아웃, 오류 메시지, 사용자 ID 헤더)를 새로 만든다.
- 외부 서비스 키(Google TTS)는 서버로 옮기고 앱에서는 삭제한다.

| 기능 | 지금 (프론트 직접 호출) | 파일 · 함수 | 백엔드 완성 후 | 바뀌는 점 |
|---|---|---|---|---|
| 단어 발음 정보 | Free Dictionary API(발음기호) + Wikimedia Commons API(원어민 mp3 주소) | `src/api/dictionary.ts` · `lookupWord()` | `GET /dictionary/{word}` | 서버가 조회·캐시(MySQL). Wikimedia 사용자 에이전트 정책도 서버에서 처리 |
| 음소·발음기호 | 앱에 넣은 CMU 사전 `src/data/cmudict.json`(3.8MB) | `src/api/pronunciation.ts` · `pronounce()` | `/dictionary` 응답의 `arpabet`(서버 `g2p_en`) | 사전에 없는 단어도 처리. **cmudict.json·`cmu-pronouncing-dictionary`·`build:cmudict` 삭제 → 앱 용량 감소.** 음소→발음기호 변환(`tokensFromArpabet`)은 프론트에 유지 |
| TTS (문장·단어 읽기) | Google Cloud TTS를 **앱에 넣은 API 키**로 직접 호출, 실패 시 기기 TTS | `src/api/tts.ts` · `synthesizeGoogle()` | `POST /tts` → mp3 주소 | 키가 앱에서 빠짐(`EXPO_PUBLIC_GOOGLE_TTS_API_KEY` 삭제). 서버에서 음성 파일 캐시. 원래 기획대로 오픈소스 TTS(Piper/Kokoro)로 바꿔도 앱은 그대로. URL 재생이라 iOS도 동작 |
| 내 단어·문장 | 기기 저장(AsyncStorage) | `src/api/items.ts` · `listItems/addItem/deleteItem` | `GET/POST/DELETE /items` | 사용자 구분은 기기 UUID. 예시 데이터(SEED)는 서버 쪽으로 |
| 학습 카테고리 | 앱 안 임시 데이터 `src/data/categories.ts` (소리별 6 + 상황별 5, 100항목) | `src/api/categories.ts` · `listCategories()`, `getCategory()` | `GET /categories`, `GET /categories/{id}` | **카테고리·문장 추가/수정을 백엔드(DB)에서 관리**, 앱 업데이트 없이 반영. 항목 id는 임시 데이터 id를 서버 시드에 그대로 사용(기기 기록과 연결). 오프라인 대비 마지막 목록 캐시 추가 |
| 홈 요약·학습 기록 | 기기 저장 기록으로 계산 (`src/api/history.ts`), 추천 문장은 앱 데이터 | `src/api/home.ts` · `getHomeSummary()`, `history.ts` | `GET /recommend` + `POST/GET /history` | 기기 기록을 서버로 옮길지 결정 필요 |
| 발음 검사 채점 | **예시 결과(mock)** — 녹음은 실제, 점수는 가짜 | `src/api/assess.ts` · `assessPronunciation()` | `POST /assess` (audio + text) | 결과·시트의 "예시 결과" 표시 제거, 점수를 기록에 반영 |

**서버 응답 초안 (유성우 님과 합의 필요)**
```ts
// GET /dictionary/{word}
type DictionaryResponse = {
  word: string;
  arpabet: string | null;   // 'TH IH1 NG K' (g2p_en). 프론트가 발음기호로 변환
  ipa?: string;             // 사전 표기 (예비용)
  audioUrl?: string;        // 원어민 음성 mp3 (없으면 null → 앱은 TTS)
};

// POST /tts  { text: string; rate: number }
type TtsResponse = { audioUrl: string };  // 같은 text+rate는 서버 캐시 재사용

// GET /categories  → Category[]   (GET /categories/{id} → Category)
type Category = {
  id: string;                         // 'th', 'cafe' …
  kind: 'sound' | 'situation';
  title: string;
  description: string;
  sound?: 'R_L' | 'F_P' | 'V_B' | 'TH' | 'LONG_SHORT' | 'FINAL_CONSONANT'; // 소리별만
  icon?: 'user' | 'cup' | 'plane' | 'briefcase' | 'chat';                // 상황별만
  items: { id: string; type: 'word' | 'sentence'; text: string }[];      // id 고정 (기록과 연결)
};
```

## 6-2. 로그인/회원가입 — Google OAuth (백엔드가 처리, 2026-11-25)
- 로그인과 회원가입은 **한 화면, 한 버튼("Google로 계속하기")**. 처음 로그인하면 서버가 계정을 만든다.
- 앱 쪽 구현: `src/api/auth.ts`, `src/auth/AuthProvider.tsx`, `src/screens/LoginScreen.tsx`
- 서버 주소(`EXPO_PUBLIC_API_BASE_URL`)가 없으면 **데모 계정**으로 로그인(시연용). "로그인 없이 둘러보기"(게스트)도 있음 — 기록은 기기에만.

**백엔드와 맞출 흐름**
1. 앱이 브라우저로 `GET {API}/auth/google/login?redirect_uri={앱 주소}` 를 연다
   - 앱 주소: `Linking.createURL('auth/callback')` → 빌드 앱은 `addictionary://auth/callback`, Expo Go는 `exp://…/--/auth/callback`
   - 서버는 `redirect_uri`를 허용 목록으로 검사할 것
2. 서버가 Google 로그인 처리 → 사용자 조회/생성 → `{redirect_uri}?token={JWT}&is_new=1|0` 으로 리다이렉트
3. 앱이 토큰을 기기 보안 저장소(SecureStore)에 저장, 이후 모든 요청에 `Authorization: Bearer {token}`
4. `GET /auth/me` → `{ id, name, email?, avatarUrl? }`
5. 로그아웃 `POST /auth/logout`, 회원 탈퇴 `DELETE /users/me`
- 게스트가 나중에 Google로 로그인하면 기기 데이터를 서버로 옮길지는 미정 (지금은 옮기지 않음)

**전환 순서**: 서버 준비되는 대로 ① `/items`·`/dictionary` → ② `/tts` → ③ `/recommend`·`/history` → ④ `/assess`(발음 검사). 각 단계 후 CMU 사전·API 키 등 프론트 임시 코드를 지운다.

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
