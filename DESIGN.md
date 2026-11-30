---
name: addictionary
description: 한국인 성인 학습자를 위한 다정한 영어 발음 코치 앱
colors:
  primary: "#8B5CF6"
  primary-dark: "#6D3FD9"
  primary-soft: "#F3EEFF"
  primary-text: "#6D3FD9"
  primary-edge-on-white: "#DCD0FA"
  lilac: "#C9B2FC"
  violet: "#A682F9"
  deep-violet: "#7038F0"
  accent-deep: "#5A24D6"
  accent-soft: "#F4EFFF"
  reward-yellow: "#FFC233"
  reward-yellow-dark: "#E0A200"
  reward-yellow-soft: "#FFF6DC"
  background: "#FFFFFF"
  background-tint: "#F8F5FF"
  surface-alt: "#F5F6FA"
  text: "#26293B"
  text-sub: "#666A80"
  border: "#E7E1F6"
  border-dark: "#D3CBEA"
  track: "#ECE5FD"
  disabled: "#E5E5E5"
  disabled-dark: "#C8C8C8"
  disabled-text: "#A5A5A5"
  good: "#3CC36B"
  good-dark: "#2EA057"
  good-soft: "#E6F8EC"
  good-text: "#1E8A47"
  fair: "#FF9F1C"
  fair-dark: "#DB8000"
  fair-soft: "#FFF2DE"
  fair-text: "#B36200"
  poor: "#FF5A5F"
  poor-dark: "#DB3D42"
  poor-soft: "#FFE9EA"
  poor-text: "#D03238"
typography:
  display-number:
    fontFamily: "Nunito_900Black"
    fontSize: "40px"
  headline:
    fontFamily: "system-ui"
    fontSize: "22px"
    fontWeight: 800
  english-prompt:
    fontFamily: "Nunito_900Black"
    fontSize: "28px"
  title:
    fontFamily: "system-ui"
    fontSize: "18px"
    fontWeight: 800
  body:
    fontFamily: "system-ui"
    fontSize: "15px"
    fontWeight: 700
    lineHeight: 1.47
  label:
    fontFamily: "system-ui"
    fontSize: "12px"
    fontWeight: 800
  tab-label:
    fontFamily: "system-ui"
    fontSize: "11px"
    fontWeight: 800
rounded:
  chip: "12px"
  card: "16px"
  button: "16px"
  hero: "20px"
  sheet: "24px"
  pill: "999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
  xxl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.background}"
    rounded: "{rounded.button}"
    padding: "14px 16px"
  button-accent:
    backgroundColor: "{colors.deep-violet}"
    textColor: "{colors.background}"
    rounded: "{rounded.button}"
    padding: "14px 16px"
  button-secondary:
    backgroundColor: "{colors.background}"
    textColor: "{colors.primary-text}"
    rounded: "{rounded.button}"
    padding: "14px 16px"
  button-white:
    backgroundColor: "{colors.background}"
    textColor: "{colors.primary-text}"
    rounded: "{rounded.button}"
    padding: "14px 16px"
  button-disabled:
    backgroundColor: "{colors.disabled}"
    textColor: "{colors.disabled-text}"
    rounded: "{rounded.button}"
    padding: "14px 16px"
  card:
    backgroundColor: "{colors.background}"
    rounded: "{rounded.card}"
    padding: "{spacing.lg}"
  card-tint:
    backgroundColor: "{colors.accent-soft}"
    rounded: "{rounded.card}"
    padding: "{spacing.lg}"
  choice-idle:
    backgroundColor: "{colors.background}"
    textColor: "{colors.text}"
    typography: "{typography.english-prompt}"
    rounded: "{rounded.card}"
    height: "120px"
  choice-selected:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.deep-violet}"
    rounded: "{rounded.card}"
  choice-correct:
    backgroundColor: "{colors.good-soft}"
    textColor: "{colors.good-text}"
    rounded: "{rounded.card}"
  choice-wrong:
    backgroundColor: "{colors.poor-soft}"
    textColor: "{colors.poor-text}"
    rounded: "{rounded.card}"
  input-text:
    backgroundColor: "{colors.surface-alt}"
    textColor: "{colors.text}"
    typography: "{typography.headline}"
    rounded: "{rounded.card}"
    padding: "{spacing.lg}"
  progress-bar:
    backgroundColor: "{colors.track}"
    rounded: "{rounded.pill}"
    height: "12px"
  feedback-sheet-correct:
    backgroundColor: "{colors.good-soft}"
    textColor: "{colors.good-text}"
    rounded: "{rounded.sheet}"
  feedback-sheet-wrong:
    backgroundColor: "{colors.poor-soft}"
    textColor: "{colors.poor-text}"
    rounded: "{rounded.sheet}"
  tab-bar:
    backgroundColor: "{colors.background}"
    textColor: "{colors.text-sub}"
    typography: "{typography.tab-label}"
    height: "66px"
---

# Design System: addictionary

> 출처: `src/constants/theme.ts`(토큰), `src/components/ui/`(공통 컴포넌트), `src/navigation/RootNavigator.tsx`(헤더·탭 바). 토큰 값은 위 frontmatter가 기준이고, 코드와 다르면 코드가 맞습니다. 이 파일을 고쳐 주세요.

## Overview

**Creative North Star: "다정한 발음 코치 (The Gentle Coach)"**

addictionary는 틀린 소리를 지적하는 시험관이 아니라 옆에서 같이 연습해 주는 코치입니다. 화면은 차분하고 친근합니다. 아주 옅은 보라 바탕 위에 흰 카드가 떠 있고, 여백이 넓습니다. 강조는 화면 맨 위 보라 그라데이션 한 곳에 모읍니다. 버튼과 카드는 아래쪽 진한 테두리로 두께를 가지고, 누르면 그만큼 내려앉습니다. 손끝에 확실한 반응이 오는 것이 이 앱의 촉감입니다.

피드백은 코치의 말투를 따릅니다. 정답·오답은 초록·빨강 시트로 분명하게 보여주되, 문구는 "아쉬워요"처럼 다정하게 씁니다. 오답 시트에는 바로 다음에 할 일(두 단어 발음기호 비교, 교정법 한 줄)이 함께 나옵니다. 점수 3색(초록·주황·빨강)은 평가에만 쓰고, 브랜드 보라와 섞지 않습니다.

듀오링고(입체 버튼, 문제 화면 레이아웃, 피드백 바, 완료 화면)와 클래스카드(세트 카드 + 진행률, 플래시카드, 모드 타일)의 **UI 패턴만** 빌려 왔습니다. 두 서비스의 캐릭터·로고·고유색·전용 폰트는 쓰지 않습니다.

**Key Characteristics:**
- 그림자 없이 아래 테두리(4px)로 만드는 입체감. 누르면 내려앉음
- 연보라 브랜드 + 보라 3단계 서브 컬러로 앱 전체를 보라 톤으로 통일
- 탭 화면은 옅은 보라 바탕 + 흰 카드, 문제 화면·시트는 흰 바탕
- 한글은 시스템 글꼴 굵게(800), 영어 학습 내용·숫자·로고는 Nunito
- 점수·정답 색(초록·주황·빨강)과 보상색(노랑)은 의미가 정해져 있음
- 격려하는 해요체 문구, 짧은 진동 피드백

## Colors

연보라 하나를 주인공으로 두고, 같은 계열 보라 3단계가 받쳐주는 단일 색조 팔레트입니다. 노랑은 보상에, 점수 3색은 평가에만 씁니다.

### Primary
- **라벤더 바이올렛** (`primary`): 주 버튼, 진행 막대, 로고 글자, 그라데이션 시작색. 흰 글자 대비가 4.2:1이라 이 면 위의 흰 글자는 크고 굵게만 씁니다.
- **딥 라벤더** (`primary-dark`): 주 버튼의 아래 테두리(두께).
- **라벤더 텍스트** (`primary-text`): 흰 배경 위의 작은 브랜드색 글자(6.2:1). 탭 바 선택 색, 보조 버튼 글자.
- **라벤더 미스트** (`primary-soft`): 정보성 시트·문장 태그의 옅은 바탕.

### Secondary
보라 3단계(2026-11-26)는 듣기·게임·강조에 씁니다. 처음에 쓰던 하늘색을 대체했습니다.
- **라일락** (`lilac`): 연한 테두리, 그라데이션 장식 원. **글자 금지**(1.9:1).
- **미디엄 바이올렛** (`violet`, 코드의 `accent`): 아이콘, 선택 테두리, 막대. **글자 금지**(2.9:1).
- **딥 바이올렛** (`deep-violet`, 코드의 `accentDark`): 흰 배경 위 보라 글자, 보조 버튼(`accent`) 면. 흰 글자 6.0:1.
- **인디고 바이올렛** (`accent-deep`): 진보라 버튼과 hero 그라데이션의 아래 테두리.
- **바이올렛 미스트** (`accent-soft`): 강조 카드(`tint`)·선택된 보기의 옅은 바탕.

### Tertiary
- **보상 노랑** (`reward-yellow`, dark, soft): 연속 학습 불꽃, 오늘 목표, 축하처럼 보상에만 씁니다.

### Neutral
- **잉크 네이비** (`text`): 본문·제목 글자.
- **슬레이트** (`text-sub`): 보조 글자. 흰 바탕 5.3:1, tint 바탕 5.0:1.
- **흰색** (`background`): 카드, 문제 화면, 시트, 헤더, 탭 바.
- **라벤더 안개** (`background-tint`): 탭 화면 바탕. 흰 카드가 떠 보이게 합니다.
- **쿨 그레이** (`surface-alt`): 입력창 바탕, 눌린 카드.
- **보라 기운 회색** (`border`, `border-dark`): 카드·헤더·탭 바 테두리. 순수 회색이 아니라 보라 쪽으로 기울어 있습니다.
- **트랙** (`track`): 진행 막대 빈 부분, 선택된 탭 아이콘 배경.

### Score
- **good / fair / poor** (각각 face·dark·soft·text): 80점 이상 / 50~79 / 50 미만. 점수 게이지, 단어 칩, 정답·오답 시트와 보기에만 씁니다. `scoreColors(score)`로 가져옵니다.

### Gradients
- **hero** (`primary` → `deep-violet`): 화면 맨 위 강조 영역. 흰 글자 4.2:1 이상. 위에 라일락·바이올렛 장식 원 3개가 얹힙니다.
- **soft** (`#FBF8FF` → `#F1E9FF` → `#E6DAFE`): 아주 옅은 보라. 진한 글자를 씁니다(게임 홈 소개, 결과 점수, 로그인 상단).

### Named Rules
**The Text-Safe Violet Rule.** 라일락·미디엄 바이올렛은 글자에 쓰지 않습니다. 흰 배경 위 보라 글자는 `primary-text`나 `deep-violet`만 씁니다.

**The Meaning-Locked Color Rule.** 초록·주황·빨강은 점수와 정답·오답, 노랑은 보상에만 씁니다. 장식이나 브랜드 강조에 쓰지 않습니다.

**The One Hero Rule.** hero 그라데이션은 한 화면에 한 번, 맨 위 강조 영역에만 씁니다.

## Typography

**Body Font:** 시스템 글꼴(Android Roboto / Noto Sans KR). 한글 UI 전체에 씁니다.
**Display Font:** Nunito (`Nunito_700Bold`, `Nunito_800ExtraBold`, `Nunito_900Black`). 영어 문장·단어·숫자·로고에만 씁니다.

**Character:** 둥근 Nunito가 학습할 영어를 또렷하고 다정하게 보여주고, 굵은 시스템 한글이 안내를 맡습니다. 두 글꼴이 섞이지 않게 역할로 나눕니다.

### Hierarchy
- **Display Number** (Nunito Black, 40): 홈·결과의 큰 점수.
- **English Prompt** (Nunito Black, 28): 2지선다 보기 단어, 추가 화면의 단어 미리보기.
- **Headline** (800, 22): 화면 안 큰 제목, 문제 문구, 배너 제목. 영어 단어면 Nunito ExtraBold 22.
- **Title** (800, 18): 헤더 제목, 큰 버튼, 카드 제목.
- **Body** (700, 15–16, 줄 높이 22): 본문·설명. 버튼 기본 글자는 16/800.
- **Label** (700–800, 11–13): 칩, 카운터, 캡션, 탭 라벨(11/800).

### Named Rules
**The Nunito-Is-English Rule.** Nunito에는 한글이 없습니다. 한글에 쓰면 굵기가 깨지므로 한글에는 절대 쓰지 않습니다. 굵기마다 family가 따로라 `fontWeight` 대신 `enFont.bold/heavy/black`을 `fontFamily`로 지정합니다.

**The Heavy-Not-Thin Rule.** 한글은 700 이상으로 씁니다. 제목·버튼은 800입니다. 400은 아주 긴 보조 문장에만 씁니다.

## Layout

- **기기:** 세로 고정 모바일(Android 기준, 375px 폭에서 확인).
- **콘텐츠:** 한 열이고, 화면 좌우 여백은 16(`lg`)입니다. 카드 사이 간격은 12~16, 섹션 사이는 24(`xl`)입니다.
- **간격 단위:** 4·8·12·16·24·32입니다. 이 외의 값은 `spacing.md + 2`처럼 단위에서 조금 더하는 정도로만 씁니다.
- **탭 화면:** `background-tint` 바탕, 맨 위 그라데이션 영역, 그 아래 카드 목록 순서입니다. 홈은 헤더 없이 로고 + 상태 알약(연속 일수·오늘 목표)으로 시작합니다.
- **문제 화면(`LessonLayout`):** 흰 바탕에 위에서 아래로 X 닫기 + 진행 막대, 본문, 하단 고정 버튼 영역입니다. 피드백 시트가 하단 버튼 영역을 덮습니다.
- **목록:** 세트 카드(제목 + 예시 + 진행률 막대 + 화살표)를 세로로 쌓습니다. 내 문장 목록은 오른쪽 아래 플로팅 + 버튼을 씁니다.
- **안전 영역:** 탭 바 높이는 66 + 하단 inset이고, 피드백 시트 아래 여백은 하단 inset + 16입니다.

## Elevation & Depth

그림자를 쓰지 않습니다. 깊이는 **아래 테두리 두께**와 **바탕 톤 차이**로 만듭니다. Android·iOS·웹에서 똑같이 보이게 하려는 선택입니다.

- **입체 버튼:** 아래 테두리 4px(`DEPTH`)가 진한 색입니다. 누르면 테두리를 없애고 위 여백 4px을 줘서 전체 높이는 그대로 둔 채 내려앉습니다.
- **입체 카드:** 테두리 2px + 아래 4px(`cardBorder`)입니다. 누르면 아래를 2px로 줄이고 `surface-alt`로 바뀝니다.
- **바탕 톤:** `background-tint` 바탕 위의 흰 카드가 한 단계 떠 보입니다.
- **시트:** 시트 뒤는 `scrim`(rgba(38,41,59,0.35))으로 어둡게 합니다.
- **진행 막대:** 채운 부분 윗쪽에 반투명 흰 줄(`shine`)을 넣어 살짝 볼록하게 보입니다.

### Named Rules
**The Bottom-Edge Rule.** 누를 수 있는 것은 아래 테두리로 두께를 갖고, 누르면 그 두께만큼 내려앉습니다. 누를 수 없는 것에는 두께를 주지 않습니다(정보 카드는 예외적으로 `cardBorder`만). 예외: 동그란 버튼(내 문장 + 버튼, 듣기·느리게 버튼)은 아래 테두리가 초승달 얼룩처럼 보여서 평평한 원으로 두고, 누르면 면 색만 진해집니다.

**The No-Shadow Rule.** `elevation`·`shadow*`를 쓰지 않습니다.

## Shapes

- 둥근 모서리로 통일합니다. 칩 12, 카드·버튼 16, 그라데이션 영역 20, 피드백 시트 위 모서리 24, 알약·진행 막대는 완전한 원(999)입니다.
- 테두리는 2px 실선만 쓰고, 색은 보라 기운 회색입니다. 선택·상태가 바뀌면 테두리 색이 의미 색으로 바뀝니다.
- 원형 요소: 피드백 아이콘 원(36), 정답·오답 배지(26), 녹음 버튼, 점수 게이지.
- 그라데이션 영역에는 모서리에 걸친 반투명 원 3개(180·56·120)가 장식으로 들어갑니다.

## Components

### Buttons (`Button3D`)
손끝에 확실히 눌리는 두툼한 버튼입니다.
- **Shape:** 모서리 16, 위아래 여백 14(`lg` 크기는 18), 글자 16/800(`lg`는 18).
- **primary:** 라벤더 면 + 흰 글자, 아래 테두리는 딥 라벤더. 화면의 주된 행동 하나에 씁니다.
- **accent:** 딥 바이올렛 면 + 흰 글자. 두 번째 주요 행동에 씁니다(예: 홈 "게임 하기").
- **secondary:** 흰 면 + 2px 테두리 + 라벤더 글자.
- **white:** 그라데이션 위 흰 버튼. 아래 테두리는 `primary-edge-on-white`.
- **good / poor:** 정답·오답 시트의 "계속" 버튼.
- **Pressed:** 4px 내려앉음 + 짧은 진동(`tapHaptic`, 설정에서 끌 수 있음).
- **Disabled:** 회색 면, 회색 글자.

### Cards (`Card`)
- **기본:** 흰 면, 모서리 16, 여백 16, 테두리 2px + 아래 4px(`border`).
- **tint:** 바이올렛 미스트 면 + 라일락 테두리. 강조할 때 씁니다.
- **누를 수 있는 카드:** 버튼처럼 내려앉고 바탕이 `surface-alt`로 바뀝니다.

### Choice Buttons (`ChoiceButton`)
최소대립쌍 2지선다용 큰 카드 버튼입니다. 높이 120 이상, 단어는 Nunito Black 28, 아래에 발음기호를 둡니다.
- **States:** idle(흰색) → selected(바이올렛 미스트 + 바이올렛 테두리) → correct / wrong(초록·빨강 옅은 면 + 오른쪽 위 체크·X 배지) / dimmed(회색 글자).
- 아래 테두리는 6px(`DEPTH + 2`)로, 일반 버튼보다 두껍습니다.

### Feedback Sheet (`FeedbackSheet`)
화면 아래에서 200ms(ease-out cubic)로 올라오는 정답·오답 바입니다.
- **Kinds:** 정답(초록), 오답(빨강), 안내(라벤더).
- **구성:** 아이콘 원 + 22/800 제목 + 본문 + 큰 "계속" 버튼.
- **동작:** 나타날 때 진동이 울립니다. 내려가는 동안은 마지막 내용을 유지하고 터치를 통과시킵니다. 출렁이는 spring은 쓰지 않습니다(버튼이 움직이면 터치가 취소됨).

### Progress Bar (`ProgressBar`)
- 높이 12, 완전히 둥근 모서리, 트랙 색 바탕.
- 채우기는 600ms 애니메이션이고, 채운 부분 위에 `shine` 하이라이트가 들어갑니다.
- 기본 색은 primary. 점수와 관련된 막대는 점수 색을 씁니다.

### Gradient Surface (`GradientSurface`)
화면 맨 위 강조 영역입니다.
- **hero:** 진한 보라, 흰 글자, 아래 테두리는 인디고 바이올렛.
- **soft:** 옅은 보라, 진한 글자, 라일락 테두리.
- 모서리 20, 여백 24.
- 장식 원 위에 놓일 수 있는 작은 흰 글자는 `onColorDim` 칸(4.6:1 이상) 안에 넣습니다.

### Inputs (AddItem)
- 바탕은 `surface-alt`, 카드와 같은 테두리(2px + 아래 4px), 모서리 16, 최소 높이 120.
- 글자는 22/700, 줄 높이 30.
- **오류:** 테두리가 `poor`로 바뀌고, 아래에 `poor-text` 13/700 안내를 띄웁니다. 단어 수 카운터는 한도를 넘으면 빨강이 됩니다.

### Chips
- **단어 칩(결과):** 2px 테두리, 모서리 12. 점수 색 옅은 면 + 점수 색 테두리, 단어는 Nunito ExtraBold 18.
- **음소 칩:** 발음기호 20/800 + 점수 12(Nunito Bold).
- **종류 태그:** 알약 모양, 12/800. 단어는 바이올렛 미스트, 문장은 라벤더 미스트.
- **카테고리 배지(학습 탭, 52×52, 모서리 12):** 소리별은 바이올렛 미스트 면에 발음기호(`SOUND_IPA`: θ ð, r l, f p, v b, iː ɪ, t d — 18/800, 딥 바이올렛, 시스템 글꼴. Nunito에는 IPA 글자가 없음), 상황별은 흰 면 + 라일락 테두리 + 딥 바이올렛 아이콘. 배지에 제목 글자를 되풀이하지 않습니다.

### Navigation
- **탭 상단 바(`AppTopBar`, 네 탭 공통):** 흰 바탕, 아래 2px `border` 선. 왼쪽은 제목 22/800(탭 이름과 같게: 학습·게임·기록), 홈만 제목 대신 로고 아이콘(36). 오른쪽은 연속 일수 알약("4일", 누르면 기록 탭), 오늘 목표 알약("1/3회", 다 채우면 초록, 누르면 설정), 톱니바퀴. 탭을 바꿔도 높이·위치가 같습니다.
- **하위 화면 헤더(설정·카테고리 등):** 흰 바탕, 그림자 없음, 아래 2px `border` 선. 제목은 18/800 잉크 네이비. 뒤로가기는 아이콘만 진하게. 모달(단어·문장 추가)은 오른쪽에 "닫기" 글자 버튼.
- **탭 바:** 흰 바탕, 위 2px 테두리, 탭 4개(홈·학습·게임·기록). 아이콘 26.
  - 선택: `primary-text` + 아이콘 뒤 트랙색 둥근 칸(48×30, 모서리 12)
  - 선택 안 됨: `text-sub`
  - 라벨: 11/800

### Signature: 피드백 흐름
문제(`LessonLayout`) → 보기 선택(`ChoiceButton`) → 확인 → 피드백 시트(`FeedbackSheet`) → 완료 화면(`CelebrationView`: 정답률·최고 콤보 카운트업) 순서입니다. 이 앱의 핵심 경험이라, 새 연습 모드도 같은 흐름을 따릅니다.

### Logo (`LogoMark`)
**말하는 사전**입니다. 라벤더 바이올렛 둥근 타일(모서리 26/100) 위에 펼친 사전이 있고, 흰 왼쪽 면은 꼬리가 달린 말풍선이 되어 보라 소리 막대 3개가 올라옵니다. 오른쪽 면은 라벤더 미스트에 라일락 글줄 3개입니다. 이름(add + dictionary)과 "발음을 듣고 말하는 사전"을 함께 보여줍니다.
- **모양:** 면과 둥근 막대로만 그려서 Android·웹·PNG에서 같게 보입니다. 원본은 `assets/logo/logo-mark.svg`(1024px PNG는 `logo-mark-1024.png`), 좌표는 `LOGO_SHAPES`에 있습니다.
- **이력:** 2026-11-28에 "소리 내는 대문자 A"를 잠깐 썼다가, 글자 모양이 물결과 어울리지 않아 이 모양으로 바꿨습니다.
- **크기:** 홈 상단 36, 로그인 96(`raised`: 아래 4px 진한 테두리). 로그인에서만 서비스 이름 글자를 함께 둡니다.
- **앱 아이콘:** `icon.png`(꽉 찬 보라 정사각형), Android 적응형(보라 배경 + 사전 전경, 모노크롬은 흰 사전에서 막대·글줄을 뚫은 모양), `favicon.png`(둥근 타일).
- 로고의 라일락 글줄은 장식이라 글자 금지 규칙과 충돌하지 않습니다. 모양·비율을 바꾸지 말고 색도 이 조합만 씁니다.

### 기타 공통 컴포넌트
- `ScoreGauge`: 원형 점수 + 카운트업
- `ModeTile`: 모드 타일, 잠금 상태 있음
- `FlipCard`: 3D 회전, 뒷면에 발음기호
- `RecordButton`: 원형 마이크, 녹음 중 파동
- `EmptyState`: 빈 상태·준비 중·오류
- `LoadingSteps`, `StatPill`, `ListenControls`, `PhonemeText`, `TipCard`, `FadeIn`

모든 애니메이션은 RN 내장 `Animated`만 씁니다.

## Do's and Don'ts

### Do:
- **Do** 새 화면은 `src/components/ui` 공통 컴포넌트와 `theme` 토큰으로 만드세요. 하드코딩 색은 쓰지 마세요(Google 로고 4색만 예외).
- **Do** 누를 수 있는 요소에는 `Button3D` / 누를 수 있는 `Card`의 아래 테두리 4px 입체감과 눌림 효과를 주세요.
- **Do** 탭 화면 바탕은 `background-tint`, 문제 화면·시트는 흰색으로 하세요.
- **Do** 흰 배경 위 작은 보라 글자는 `primary-text` 또는 `deep-violet`만 쓰세요.
- **Do** 영어 학습 내용·숫자·로고는 `enFont`(Nunito), 한글은 시스템 글꼴 700~800으로 쓰세요.
- **Do** 정답·오답·점수는 good / fair / poor 색과 `scoreColors()`로 표시하고, 오답에는 고칠 방법을 함께 보여주세요.
- **Do** 예시·준비 중인 결과에는 "예시 결과" 같은 표시를 화면에 남기세요.
- **Do** 애니메이션은 짧게 멈추는 timing(약 200ms)으로 하고, 버튼이 움직이는 중에도 눌리게 하세요.

### Don't:
- **Don't** 그림자(`elevation`, `shadow*`)로 깊이를 만들지 마세요.
- **Don't** 라일락·미디엄 바이올렛(`lilac`, `violet`/`accent`)을 글자색으로 쓰지 마세요.
- **Don't** 한글에 Nunito를 쓰거나, Nunito에 `fontWeight`를 함께 주지 마세요.
- **Don't** 점수 색이나 보상 노랑을 장식·브랜드 강조에 쓰지 마세요.
- **Don't** 한 화면에 hero 그라데이션을 두 번 이상 쓰지 마세요.
- **Don't** 듀오링고·클래스카드의 캐릭터, 로고, 고유색(듀오링고 초록 #58CC02 계열), 전용 폰트를 가져오지 마세요.
- **Don't** 출렁이는 spring 애니메이션을 누를 수 있는 요소에 쓰지 마세요.
- **Don't** 오답 문구를 탓하는 말투로 쓰지 마세요. 해요체로 격려하세요.
