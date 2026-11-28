# addictionary — 영어 발음 교정 앱 (프론트엔드)

@AGENTS.md

## 작업 규칙
- 사용자에게 하는 말(진행 안내·요약·질문)은 **항상 한국어**.
- 패키지 추가는 `npx expo install <pkg>` (SDK 호환 버전). 작업 끝나면 `npx tsc --noEmit` 통과 확인.
- 내비게이션은 **React Navigation** 사용 (AGENTS.md는 Expo Router를 권하지만, 팀 기획서 기술 스택에 맞춰 의도적으로 선택함). 바꾸지 말 것.
- **작업 전 [progress.md](progress.md)를 읽고, 작업 후 체크리스트·다음 할 일·작업 로그를 갱신할 것.** 진행 상황은 이 파일이 아니라 progress.md에만 기록.
- 외부 API(Free Dictionary, Wikimedia, Google TTS) 직접 호출과 앱 내 CMU 사전은 **백엔드 완성 전 임시 구조**. 새 외부 호출도 `src/api/`에만 두고, 서버 전환 계획은 [docs/frontend-plan.md](docs/frontend-plan.md) 6-1을 따를 것.
- API 키는 `.env.local`에만 (git 제외, 형식은 `.env.example`). 키 값을 코드·문서·커밋에 쓰지 말 것.
- 탭 화면으로 이동할 때는 `navigation.popTo('MainTabs', { screen, params })` 사용 (`navigate`는 탭 화면을 한 벌 더 쌓음).
- 디자인: 새 화면은 `src/components/ui` 공통 컴포넌트와 `theme` 토큰을 사용 ([docs/design-plan.md](docs/design-plan.md)). 듀오링고·클래스카드는 UI 패턴만 참고하고 브랜드 요소(캐릭터·로고·고유색·전용 폰트)는 복제하지 말 것.

## 프로젝트 개요
- 한국인 성인 학습자용 영어 발음 교정 앱. AI가 음소 단위로 채점하고, 화면에는 **단어 단위**로 묶어 보여줌.
- 우선 대상 오류: R/L, F/P, V/B, TH, 장단모음, 어말 자음 탈락. 미국식 발음, 문장 20단어 이내.
- 팀: 김우찬(프론트엔드 + 모델 학습), 유성우(백엔드 FastAPI + 평가 처리). 시연 전용(Android Expo Go/APK).
- 일정: 앱 화면 구현 11월 3~4주, **최종 제출 2026-11-30** (11-27에서 연장).
- 전체 서비스 기획: `C:\Users\wlqrk\Downloads\pronunciation_app_plan.md` (프로젝트 밖 파일)
- **프론트 화면 기획: [docs/frontend-plan.md](docs/frontend-plan.md)** — 화면별 요소, 공통 컴포넌트, API 응답 형태, 우선순위. 새 화면 작업 전 반드시 해당 절을 읽을 것.

## 기술 스택 (실제 설치 버전)
Expo SDK 58, React Native 0.88, React 19.3, TypeScript 6, React Navigation 7 (native-stack, bottom-tabs), react-native-svg, expo-haptics, expo-audio(재생), expo-speech(기기 TTS), expo-web-browser·expo-linking·expo-secure-store(로그인), expo-font + @expo-google-fonts/nunito(영어 글꼴), @react-native-async-storage/async-storage, react-native-web(웹 미리보기용).
아직 미설치: TanStack Query (서버 연동 때 검토).

## 폴더 구조
```
App.tsx                      SafeAreaProvider + RootNavigator
src/
  navigation/types.ts        RootStackParamList(MainTabs, Practice, AddItem, Settings, Login, DesignPreview·LessonDemo(개발용)), MainTabParamList(Home, Library, Game{pair?}, History)
  navigation/RootNavigator.tsx  루트 스택 + 하단 탭 4개, 탭·스택 공통 헤더(HEADER_OPTIONS)
  screens/DesignPreviewScreen.tsx  개발용 공통 컴포넌트 미리보기 + 게임 흐름 데모(LessonDemo). 설정 맨 아래(__DEV__)
  screens/HomeScreen.tsx     2.1 홈
  screens/LibraryScreen.tsx  2.5 학습 탭 (Library 탭: 내 문장 카드 + 소리별·상황별 카테고리) / CategoryScreen.tsx 카테고리 상세
  screens/MyListScreen.tsx   2.5 내 문장 목록 (학습 탭 → MyList 스택 화면)
  screens/AddItemScreen.tsx  2.5 단어·문장 추가 (모달)
  screens/LoginScreen.tsx    로그인/회원가입 (Google OAuth 한 버튼 + 둘러보기)
  screens/SettingsScreen.tsx 설정 (홈 상단 톱니바퀴)
  screens/GameHomeScreen.tsx 2.6 게임 홈 (Game 탭) / GameListenScreen.tsx 듣고 고르기
  screens/HistoryScreen.tsx  2.7 학습 기록 (History 탭)
  screens/PracticeScreen.tsx 2.2 발음 검사 (녹음 실제, 채점 예시) / ResultScreen.tsx 2.3 결과 + 2.4 음소 상세 시트
  hooks/useRecorder.ts       녹음 (expo-audio, 최대 15초)
  auth/AuthProvider.tsx      로그인 상태(useAuth). RootNavigator가 로그인 여부로 화면 묶음을 바꿈
  utils/confirm.ts           확인 창 (웹 confirm / 앱 Alert)
  utils/haptics.ts           tapHaptic()/feedbackHaptic() — 설정의 진동 여부를 따름
  screens/PlaceholderScreen.tsx  "준비 중" 공통 화면
  components/ui/              공통 UI: Button3D(입체 버튼), Card(입체 카드, tone="tint"), GradientSurface(보라 그라데이션 면 + 장식 원 — 화면 상단 강조), ProgressBar, StatPill, Icon(svg 아이콘), ListenControls(듣기/느리게: 원어민 음성 또는 TTS), PhonemeText(CMU 발음기호 + 목표 소리 강조),
                             EmptyState(빈·준비 중·오류), FadeIn, LessonLayout(X + 진행 바 + 하단 버튼), ChoiceButton(2지선다), FeedbackSheet(정답/오답 바),
                             FlipCard, ScoreGauge(원형 점수 카운트업), ModeTile(모드 타일), CelebrationView(완료 화면), RecordButton(녹음 버튼 모양만), LoadingSteps, useCountUp
  components/ScoreSparkline.tsx  최근 점수 꺾은선 (svg, y축은 최저점 기준)
  components/TabIcon.tsx     탭 아이콘 (svg, 아이콘 라이브러리 없음)
  api/home.ts                getHomeSummary() — 학습 기록으로 홈 요약 계산 (추천 문장·약한 소리·목표)
  api/items.ts               내 단어·문장 저장소 (AsyncStorage). 서버 연동 시 이 파일만 교체
  api/dictionary.ts          lookupWord(): Free Dictionary + Wikimedia Commons(원어민 mp3). 뜻은 쓰지 않음
  api/pronunciation.ts       pronounce(): CMU 사전 음소 → 학습자용 발음기호 + 목표 소리 표시 (사전은 처음 조회 때 로드)
  api/client.ts              우리 서버 공통 요청(apiFetch, 토큰 헤더). EXPO_PUBLIC_API_BASE_URL 없으면 hasBackend=false
  api/auth.ts                Google OAuth(서버 처리) / 데모 계정 / 게스트, 세션은 SecureStore(웹 localStorage)
  api/history.ts             학습 기록(기기 저장) + 연속 일수·오늘 횟수·소리별 정답률·카테고리 진행률 계산
  api/categories.ts          학습 카테고리 조회 — 지금은 data/categories.ts, 백엔드 완성 후 GET /categories로 교체 (화면은 이 파일만 사용)
  api/assess.ts              발음 채점 — 지금은 예시 결과(mock). POST /assess로 교체 예정
  api/settings.ts            기기 설정(오늘 목표, 느리게 속도, 진동). useSettings()/getSettings()
  api/tts.ts                 speak()/stopSpeaking() — Google Cloud TTS(키는 .env.local의 EXPO_PUBLIC_GOOGLE_TTS_API_KEY), 실패 시 기기 TTS. 서버 TTS 생기면 이 파일만 교체
  data/cmudict.json          CMU 발음 사전 (npm run build:cmudict 로 생성, 직접 수정 금지)
  constants/sounds.ts        목표 소리 6가지 표시 이름
  data/minimalPairs.ts       게임 최소대립쌍 (소리별 10쌍) / data/tips.ts 교정법 / data/recommendations.ts 추천 문장(소리별 카테고리 문장 사용)
  data/categories.ts         학습 카테고리 임시 데이터 (id 고정 — 기록과 연결). 수정 후 node scripts/check-categories.mjs
  types/api.ts               SoundPairId, HomeSummary 등 API 타입
  constants/theme.ts         colors(각 색 face/Dark/Soft, 브랜드 연보라 #8B5CF6 — 흰 배경 위 작은 글자는 primaryText; 서브 컬러 보라 3단계 accent*/lilac/violet/deepViolet — lilac·violet(accent)은 글자 금지, 탭 화면 바탕 backgroundTint), gradients, spacing, radius, font, weight,
                             enFont(Nunito: 영어 문장·단어·숫자·로고에만, 한글엔 쓰지 말 것), cardBorder, DEPTH,
                             scoreColors() → {fg, dark, bg, text} (80↑ good / 50~79 fair / 50↓ poor)
docs/frontend-plan.md        프론트 기획서
```

## 실행
```bash
npx expo start          # Expo Go로 QR 스캔
npx expo start --web    # 브라우저 미리보기 (localhost:8081)
npx tsc --noEmit        # 타입 검사
```
