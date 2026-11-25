# addictionary 진행 상황

> 최종 갱신: 2026-11-25 · 제출 마감: **2026-11-30** (11-27에서 연장, 남은 기간 5일)
> 작업을 시작하기 전에 이 파일을 읽고, 작업이 끝나면 체크리스트·다음 할 일·로그를 갱신할 것.

## 문서 지도
| 문서 | 내용 |
|---|---|
| [CLAUDE.md](CLAUDE.md) | 작업 규칙, 기술 스택, 폴더 구조 |
| [docs/frontend-plan.md](docs/frontend-plan.md) | 화면별 기능 요소, 공통 컴포넌트, API 응답 초안, 구현 우선순위 |
| [docs/design-plan.md](docs/design-plan.md) | 클래스카드·듀오링고 참고 디자인 개선 계획 (토큰, 공통 UI 컴포넌트, 화면별 적용) |
| `C:\Users\wlqrk\Downloads\pronunciation_app_plan.md` | 전체 서비스 기획 (AI 구조, 데이터셋, 역할 분담) — 프로젝트 밖 파일 |

## 전체 계획 요약
**화면 구성** (frontend-plan.md 2장)
- 하단 탭 4개: 홈 / 내 문장 / 게임 / 기록, 그리고 탭 위에 뜨는 발음 검사(Practice) → 결과(Result) → 음소 상세
- 우선순위 (11-22 조정): 발음 AI 모델이 아직 없어서 **2.5 내 문장 → 2.6 게임(듣기 모드)** 을 먼저 하고, 모델이 나오면 2.2 발음 검사 → 2.3 결과 → 2.4 음소 상세. 2.7 기록·억양 그래프는 시간 부족 시 제외

**디자인 개선** (design-plan.md)
- 듀오링고에서: 입체 버튼, 상단 연속 학습 표시, 문제 화면 레이아웃(위 진행 바 + 아래 확인 버튼), 정답/오답 피드백 바, 완료 축하 화면
- 클래스카드에서: 세트 카드 목록 + 진행률 막대, 뒤집는 플래시카드, 학습 모드 타일
- 패턴만 참고하고 브랜드 요소(캐릭터·로고·고유색·전용 폰트)는 쓰지 않음
- 방식: 토큰·공통 컴포넌트를 먼저 바꾸고(반나절) 홈을 개편한 뒤, 남은 화면은 처음부터 새 스타일로 구현

## 체크리스트
### 기획
- [x] 프론트 화면 기획 (docs/frontend-plan.md)
- [x] 디자인 개선 계획 (docs/design-plan.md)

### 구현
- [x] Expo + TypeScript 프로젝트 생성, 의존성 설치
- [x] 내비게이션 뼈대 (하단 탭 4개 + Practice 스택)
- [x] 2.1 홈 — 1차 디자인 (추천 문장, 약한 소리 Top 3, 최근 점수 그래프, 빠른 시작, 로딩/오류/빈 상태)
- [x] **디자인 1단계**: theme 토큰 개편 + `src/components/ui`(`Button3D`·`Card`·`ProgressBar`·`StatPill`·`Icon`) + 홈 개편 + 탭 바
  - 홈: 상단 상태줄(연속 학습·오늘 목표), 브랜드색 추천 히어로 카드, 약한 소리 세트 카드(진행률 막대), 입체 빠른 시작 버튼
  - 데이터: `HomeSummary.dailyGoal` 추가(mock). 그래프 y축을 최저점 기준으로 조정
  - 버튼 누를 때 진동: `expo-haptics` 설치(웹에서는 꺼짐)
- [x] **2.5 내 문장** (2026-11-22) — 발음 AI 모델이 아직 없어서 2.2보다 먼저 진행
  - 목록(`MyListScreen`): 전체/단어/문장 필터, 카드에 점수 또는 "아직 연습 전", 단어는 발음기호 + 음성 버튼, 삭제(확인 후), 플로팅 + 버튼, 빈 상태, 출처 표시
  - 추가(`AddItemScreen`, 모달): 단어/문장 자동 구분, 20단어·150자 제한, 영어만 허용, 중복 방지, 단어는 입력 0.5초 후 발음기호·음성 미리보기, 사전에 없는 단어도 저장 가능, "저장" / "저장하고 연습"
  - 저장: 기기 안(AsyncStorage, 키 `addictionary.items.v2`), 처음 실행 시 예시 3개. 서버 연동 시 `src/api/items.ts` 함수만 교체
  - **뜻은 제공하지 않음** (결정 사항 참고)
- [x] **발음 표시 개선 1단계** (2026-11-23)
  - 발음기호를 CMU 발음 사전(`src/data/cmudict.json`, 12.5만 단어)으로 직접 생성 → 미국식·장단모음 항상 구분(`sheep /ʃiːp/`, `ship /ʃɪp/`), 채점 모델과 같은 음소 기준
  - 목표 소리(TH, R/L, F/P, V/B, 강세 장단모음, 끝 자음) 브랜드색 굵게+밑줄, 추가 화면에서는 태그로 표시하고 누르면 게임으로
  - CMU 사전에 없는 단어는 Free Dictionary 표기를 "사전 표기"로 대신 표시
- [x] **TTS 듣기** (2026-11-23)
  - 듣기: 단어는 원어민 음성(없으면 TTS), 문장은 TTS / 느리게: 항상 TTS 0.7배
  - **TTS 엔진: Google Cloud TTS(`en-US-Neural2-F`)** — 기기 TTS가 한국어 음성으로 읽어 콩글리시로 들리는 문제(실기기 피드백) 때문에 교체. 키가 없거나 호출 실패 시 기기 TTS로 대신 읽고, 이때는 미국 영어 음성을 직접 골라 씀
  - 같은 문장·속도는 메모리에 캐시해서 다시 요청하지 않음. iOS는 data: 주소 재생이 안 돼서 기기 TTS 사용(시연은 Android)
  - 적용: 추가 화면(단어·문장 미리듣기, 사전에 없는 단어도), 목록 카드(단어·문장 모두), 홈 추천 문장
- [x] **디자인 2단계** (2026-11-25) — 다듬기 + 공통 컴포넌트
  - 브랜드색 **연보라 `#8B5CF6`** 확정(결정 사항 참고). 흰 배경 위 작은 브랜드색 글자는 `primaryText #6D3FD9`
  - 탭·스택 헤더 통일(굵은 제목, 진한 뒤로가기, 아래 2px 선), 하드코딩 색 → 토큰(Google 로고 4색 제외)
  - 영어 글꼴 **Nunito**(expo-font + @expo-google-fonts/nunito): 영어 문장·단어·점수·로고에만 `enFont`. 한글은 시스템 글꼴
  - 홈 톱니바퀴 아이콘이 그려지지 않던 버그 수정, 아이콘 7개 추가(close·check·heart·trophy·chart·clock·bolt)
  - 게임·기록·발음 검사 "준비 중" 화면을 `EmptyState`로 개편(발음 검사는 받은 문장 듣기 가능, 게임은 선택한 소리 표시). 홈·내 문장 빈/오류 상태도 `EmptyState`
  - 홈 카드 순차 등장(`FadeIn`)
  - 새 공통 컴포넌트: `LessonLayout`, `ChoiceButton`, `FeedbackSheet`, `FlipCard`, `ScoreGauge`(+`useCountUp`), `ModeTile`, `CelebrationView`, `RecordButton`(모양만), `LoadingSteps`, `EmptyState`. 진동은 `utils/haptics.ts`
  - 개발용 미리보기: 설정 맨 아래 "컴포넌트 미리보기 (개발용)" → 컴포넌트 목록 + 게임 흐름 데모(문제 3개 → 피드백 → 완료 화면)
- [ ] 2.2 발음 검사 (expo-audio, `LessonLayout`, `FlipCard`, `RecordButton`·`LoadingSteps`에 실제 녹음 연결) — 발음 AI 모델 완성 대기
- [ ] 2.3 결과 (점수 카운트업, 단어 색상, `FeedbackSheet`, retry/참고 결과 분기) — 모델 대기
- [ ] 2.4 음소 상세 — 모델 대기
- [ ] 2.6 게임 (모드 타일, 듣기 → 말하기, 완료 화면)
- [ ] 2.7 기록, 억양 그래프 (P2)
- [ ] 실제 서버 연동 (현재 전부 mock)

- [x] **로그인/회원가입 화면** (2026-11-25) — Google OAuth 한 버튼(처음이면 자동 가입), "로그인 없이 둘러보기"(게스트). 서버 전에는 데모 계정. 로그인 상태는 기기에 저장(앱: SecureStore, 웹: localStorage)되어 다시 켜도 유지
- [x] **설정 화면** (2026-11-25) — 홈 상단 톱니바퀴. 계정(게스트는 Google 로그인 버튼), 오늘 목표 문장 수(1~10, 홈 목표에 반영), 느리게 듣기 속도(0.5/0.7/0.85배), 버튼 진동, 내 단어·문장 모두 지우기, 설정 초기화, 버전·서버 연결·데이터 출처, 로그아웃(게스트는 둘러보기 끝내기), 회원 탈퇴

### 확인·관리
- [x] 2.1 홈: `tsc` 통과, 웹 미리보기(375px)에서 렌더·화면 이동 확인
- [x] 디자인 1단계: `tsc` 통과, 웹 미리보기(375px)에서 normal/empty/error 화면, 약한 소리 → 게임(pair 전달), 연습 시작 → Practice 이동, 탭 라벨 표시 확인, 콘솔 오류 없음
- [ ] 디자인 1단계 실기기 확인: 입체 버튼 눌림, 진동, 탭 바 높이(하단 안전 영역)
- [x] 2.5: `tsc` 통과, 웹 미리보기(375px)에서 목록·필터·추가(right, sheep, lights)·사전에 없는 단어·한글 입력·중복·문장·저장하고 연습·삭제 확인, Commons mp3 실제 재생 확인
- [ ] 2.5 실기기 확인: Android 음성 재생, 키보드 가림, 모달 표시
- [x] 발음 1단계·TTS: `tsc` 통과, 변환 확인(sheep·ship·think·light·right·thirsty·very·berry·cafe, 사전에 없는 단어 → null), 웹 미리보기에서 강조·태그 → 게임(pair 전달), 문장·단어 TTS 호출(en-US, 1.0/0.6배)과 재생 후 버튼 복귀 확인
- [ ] **Google TTS 키 발급·등록 (사용자)**: Google Cloud에서 결제 등록 → Text-to-Speech API 사용 설정 → API 키 발급(이 API 전용으로 제한) → `.env.example`을 `.env.local`로 복사해 키 입력 → 개발 서버 재시작
- [ ] Google TTS 실기기 확인: 키 등록 후 Android에서 소리·속도, 첫 재생 지연(네트워크). 웹 미리보기에서는 잘못된 키로 호출해 엔드포인트 연결과 요청 형식만 확인함(400 "API key not valid")
- [x] 로그인·설정: `tsc` 통과, 웹 미리보기에서 데모 로그인 → 홈 → 설정, 목표·느리게 속도 변경이 홈에 반영, 새로고침 후 로그인·설정 유지, 로그아웃 → 로그인 화면, 둘러보기 → 게스트 설정(탈퇴 없음) → Google로 전환, 설정 초기화, 단어 모두 지우기, 회원 탈퇴 → 로그인 화면 확인. 콘솔 오류 없음
- [ ] 로그인 실기기 확인: Expo Go에서 SecureStore 저장, 진동 끄기 적용, 실제 OAuth 리다이렉트(서버 필요)
- [x] 키 없을 때 기기 TTS 예비 경로: 웹 미리보기에서 en-US·0.7배로 1회 호출 확인
- [x] 디자인 2단계: `tsc` 통과, 웹 미리보기(375px)에서 홈(연보라·Nunito·톱니바퀴), 설정 헤더, 게임 준비 중(약한 소리 → 선택한 소리 칩), 미리보기(ScoreGauge 3단계·참고 결과, ModeTile, FlipCard 뒤집기 + 뒷면 듣기 버튼 동작·버튼 중첩 없음, RecordButton 녹음→분석→완료), 게임 흐름 데모(선택 → 확인 → 정답/오답 시트 → 완료 화면 통계) 확인. `expo lint`는 ESLint 설정이 없어 미실행
- [ ] 디자인 2단계 실기기 확인: Nunito 표시, FlipCard 3D 회전, FeedbackSheet 진동, RecordButton 파동 애니메이션 끊김, LessonLayout 하단 안전 영역
- [ ] CMU 사전 첫 조회 지연(3.8MB) 실기기 체감 확인
- [ ] 실제 Android 기기(Expo Go)에서 확인
- [x] git 커밋·push — `frontend` 브랜치(`origin/frontend`)에 올림. 앞으로 `frontend`에서 작업

### 백엔드 전환 (서버 완성 후) — 상세: frontend-plan.md 6-1
지금은 앱이 외부 API를 직접 호출하는 임시 구조. 서버가 나오면 `src/api` 파일 안쪽만 서버 호출로 교체(화면 수정 없음)
- [ ] `src/api/client.ts` 공통 요청 함수 + `EXPO_PUBLIC_API_BASE_URL`
- [ ] 내 단어·문장: AsyncStorage → `GET/POST/DELETE /items` (`items.ts`)
- [ ] 단어 발음 정보: Free Dictionary + Commons 직접 호출 → `GET /dictionary/{word}` (`dictionary.ts`)
- [ ] 음소: 앱 내 CMU 사전 → `/dictionary`의 `arpabet`(서버 g2p_en) (`pronunciation.ts`), 이후 `cmudict.json`·관련 패키지·스크립트 삭제
- [ ] TTS: Google TTS 직접 호출(앱에 키) → `POST /tts` (`tts.ts`), 이후 `EXPO_PUBLIC_GOOGLE_TTS_API_KEY` 삭제
- [ ] 홈 요약: mock → `GET /recommend` + `GET /history` (`home.ts`)
- [ ] 로그인: 데모 계정 → 실제 Google OAuth (`auth.ts`는 서버 주소만 넣으면 동작하도록 구현됨, 흐름은 frontend-plan.md 6-2). 백엔드에 `redirect_uri` 허용 목록 필요

## 다음 할 일
1. 2.6 게임 — 듣기 모드부터 (모델 없이 가능). 최소대립쌍 단어 목록 필요. 화면은 `DesignPreviewScreen.tsx`의 `LessonDemoScreen` 흐름을 실제 데이터로 옮기면 됨(게임 홈은 `ModeTile` 2개 + 소리 쌍 세트 카드)
2. 발음 모델이 나오면 2.2 발음 검사 → 2.3 결과
3. 서버가 나오면 백엔드 전환 (체크리스트 "백엔드 전환", frontend-plan.md 6-1 순서대로)

## 결정 사항
- **2026-11-25 브랜드색은 연보라 `#8B5CF6`** (Dark `#6D3FD9`, Soft `#F3EEFF`). 후보였던 `#54D300`은 듀오링고 고유색(#58CC02)과 거의 같고 흰 글자 대비 약 2:1이라 제외. 연보라도 흰 글자 대비 4.2:1이라 **색 면 위 흰 글자는 크고 굵게만**, 흰 배경 위 작은 브랜드색 글자는 `primaryText`(6.2:1)
- **2026-11-25 영어 글꼴 Nunito, 한글은 시스템 글꼴.** Nunito에는 한글이 없어 한글에 쓰면 굵기가 깨질 수 있음. 굵기마다 family가 달라 `fontWeight` 대신 `enFont.bold/heavy/black`
- **2026-11-25 마감 11-30으로 연장** (사용자)
- **2026-11-23 발음기호는 CMU 발음 사전으로 직접 생성.** Free Dictionary 표기는 영·미식 혼재, 정밀 표기, 장단모음 누락 문제가 있음. 강세 없는 iː·uː는 i·u로, 장단모음 태그는 강세 있는 모음만. 강세 기호는 아직 없음(2단계)
- **TTS는 Google Cloud TTS (2026-11-23 변경).** 기기 TTS는 콩글리시 문제로 예비용으로만. 키(`EXPO_PUBLIC_GOOGLE_TTS_API_KEY`)는 앱 안에 그대로 들어가므로 시연용, 서버 TTS가 생기면 `src/api/tts.ts`의 Google 호출을 서버 호출로 바꾸고 키도 서버로 옮김. 요금: Neural2 월 100만 자 무료, 이후 100만 자당 $16 (2026-11 검색 기준, 공식 페이지 재확인 필요)
- **탭 화면 이동은 `popTo('MainTabs', …)`.** React Navigation 7의 `navigate`는 모달에서 탭으로 갈 때 탭 화면을 한 벌 더 쌓음(웹 미리보기에서 확인)
- **2026-11-22 단어 뜻은 제공하지 않음.** 영어→한국어 무료 사전 API가 없고, 번역 API는 다의어를 제대로 처리하지 못함. 발음기호·음성만 Free Dictionary API로 제공. (나중 후보: 핵심 단어 약 300개는 직접 사전 데이터 작성, 그 외는 사용자가 뜻 입력)
- **음성 주소는 Wikimedia Commons에서 받음.** Free Dictionary가 주는 음성 주소(`api.dictionaryapi.dev/media/...`)가 404/403으로 막혀 있어서, 응답의 `sourceUrl`(curid)로 Commons API를 불러 mp3 변환본 주소를 씀 (`src/api/dictionary.ts`). iOS는 ogg 원본을 못 틀어서 mp3 우선
- 발음기호는 `/…/` 일반 표기 우선 (`[…]` 정밀 표기는 뒤로). 미국식 표기라 sheep이 `/ʃip/`처럼 장음 기호 없이 나올 수 있음

## 나중 (발음 표시 2단계)
- 강세 음절 표시(예: **THIR**·sty), 문장 단어별 발음기호, 원어민 음성 느리게 재생

## 미정 사항
- 로고
- 억양 점수 합산 여부 (현재안: 별도 표시)
- 교정법 표 내용 (20~30개), TTS 모델 (예시 음성 로딩 시간)
- 백엔드 API 응답 형태 — 유성우 님과 합의 필요 (frontend-plan.md 6장·6-1·6-2 초안: `/assess`, `/dictionary`, `/tts`, `/auth/*` 등)
- 게스트로 쌓은 기록을 Google 로그인 시 서버로 옮길지

## 작업 로그
- **2026-11-16**: 프론트 기획서 작성, 서비스 이름 addictionary 확정, Expo 프로젝트 생성, 내비게이션 뼈대와 2.1 홈 구현(mock 데이터), CLAUDE.md 작성
- **2026-11-22**: 클래스카드·듀오링고 참고 디자인 개선 계획 작성(docs/design-plan.md), progress.md 작성, CLAUDE.md의 진행 상황을 이 파일로 이동
- **2026-11-22**: 디자인 1단계 완료 — 토큰 개편, 공통 UI 컴포넌트 5개, 홈·탭 바 개편, expo-haptics 설치
- **2026-11-22**: 2.5 내 문장 구현 (목록·추가 화면, Free Dictionary + Commons 음성, AsyncStorage 저장). 뜻 미제공 결정. expo-audio·AsyncStorage 설치
- **2026-11-23**: 발음 표시 1단계(CMU 사전 발음기호 + 목표 소리 강조·태그), TTS 듣기(expo-speech), 모달→탭 이동 버그 수정(popTo). AudioPlayButton을 ListenControls로 대체
- **2026-11-23**: TTS를 Google Cloud TTS(Neural2)로 교체, 기기 TTS는 예비(미국 영어 음성 직접 지정). `.env.example` 추가
- **2026-11-25**: `init` 커밋을 `frontend` 브랜치로 옮겨 push. 백엔드 전환 계획(외부 API 직접 호출 → 서버) 기록
- **2026-11-25**: 로그인/회원가입(Google OAuth 자리 + 데모·게스트), 설정 화면 구현. expo-web-browser·expo-linking·expo-secure-store 설치, 딥링크 scheme `addictionary`
- **2026-11-25**: 디자인 2단계 — 브랜드색 연보라 확정, 헤더 통일, Nunito 글꼴(expo-font 설치), 준비 중 화면 개편, 공통 컴포넌트 10개 + 개발용 미리보기·게임 흐름 데모. 마감 11-30으로 연장
