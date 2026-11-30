# 실행과 APK 빌드

앱(Expo)과 백엔드(FastAPI, `backend/`)를 **저장소 최상위 `.env` 하나**로 함께 띄운다.

## 0. 처음 한 번
1. **Docker Desktop** 설치 → 켜기 (https://www.docker.com/products/docker-desktop/, WSL2 필요)
2. `.env.example`을 복사해 저장소 최상위에 `.env`로 저장하고 값을 채운다 (`.env`는 git에 올라가지 않음)
   - 백엔드: `GOOGLE_TTS_API_KEY`, `GOOGLE_CLIENT_IDS`, `JWT_SECRET`, `MYSQL_*`
   - 앱: `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID` (Google 로그인, APK에서만)
   - 공개 주소(APK용): `NGROK_AUTHTOKEN`, `NGROK_DOMAIN` (2-1)
3. 학습 팀이 내보낸 모델 파일을 `backend/checkpoints/`에 넣는다 (`backend/checkpoints/README.md`)
4. `npm install`

## 1. 개발 — 명령 하나
```bash
npm run dev            # 백엔드(Docker, custom 모델) + Expo 개발 서버
npm run dev -- --mock  # 모델 파일 없이 mock 모델로 (점수는 실제 채점이 아님 → 앱에 "예시 결과" 표시)
npm run dev:stop       # 백엔드 끄기
```
`npm run dev`가 하는 일 (`scripts/dev.mjs`):
- `.env`·Docker·모델 파일 확인 → 빠진 게 있으면 무엇을 하라고 알려 주고 멈춤
- `docker compose up --build -d` (최상위 `.env`를 컨테이너로 전달) → `/health`가 `ready`가 될 때까지 대기 (첫 빌드는 몇 분)
- 이 PC의 Wi-Fi 주소로 `EXPO_PUBLIC_API_BASE_URL`을 채워 `npx expo start`

폰과 PC는 **같은 Wi-Fi**여야 하고, 연결이 안 되면 Windows 방화벽에서 8000번 포트(TCP 인바운드)를 허용한다.
Expo Go에서는 Google 로그인이 안 돼서 데모 계정으로 로그인된다(채점·사전·TTS는 서버로 정상 동작).

## 2. 시연 — APK (실제 서비스처럼: 주소 입력 없이 접속 + Google 로그인)
APK에는 **바뀌지 않는 공개 주소** `https://<NGROK_DOMAIN>` 이 빌드할 때 들어간다.
서버는 이 PC의 Docker에서 돌고, ngrok이 그 주소를 이 PC로 연결한다 → 폰은 어느 네트워크(LTE 포함)에서든 접속.
**시연하는 동안 이 PC가 켜져 있고 `npm run server`가 떠 있어야 한다.**

### 2-1. 공개 주소 (처음 한 번)
1. https://dashboard.ngrok.com 가입 (무료)
2. **Your Authtoken** 복사 → `.env`의 `NGROK_AUTHTOKEN`
3. **Domains** → 무료 고정 도메인 1개 받기(예: `xxxx.ngrok-free.app`) → `.env`의 `NGROK_DOMAIN`
4. `npm run server` → 마지막에 `공개 주소 준비 완료 → https://xxxx.ngrok-free.app` 이 나오면 성공
   - 브라우저로 `https://xxxx.ngrok-free.app/health` 를 열어도 확인 가능 (ngrok 안내 페이지가 먼저 나오면 Visit Site)

### 2-2. EAS 환경 변수 (처음 한 번)
EAS 클라우드 빌드는 로컬 `.env`를 읽지 않는다(gitignore라 업로드도 안 됨). 앱에 들어갈 `EXPO_PUBLIC_*` 두 개를 EAS에 등록한다.
`eas.json`의 preview 프로필이 `environment: "preview"` 값을 쓴다.
```bash
npx eas-cli login
npx eas-cli env:create --environment preview --visibility plaintext --name EXPO_PUBLIC_API_BASE_URL --value https://xxxx.ngrok-free.app
npx eas-cli env:create --environment preview --visibility plaintext --name EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID --value <.env의 웹 클라이언트 ID>
npx eas-cli env:list --environment preview   # 두 값 확인
```
`EXPO_PUBLIC_SHOW_DEV_TOOLS`는 넣지 않는다 → APK에는 서버 주소 입력 줄·컴포넌트 미리보기가 없다.

### 2-3. 빌드
```bash
npx eas-cli build -p android --profile preview
```
끝나면 APK 다운로드 링크가 나온다. 첫 빌드 때 EAS가 키스토어를 만든다(묻으면 Yes).

### 2-4. Google 로그인 등록 (첫 빌드 후 한 번)
APK의 Google 로그인은 **Android OAuth 클라이언트**(패키지 + 서명 SHA-1)가 등록돼 있어야 한다. 없으면 로그인 화면에 `(DEVELOPER_ERROR)` 또는 `(10)` 이 뜬다.
1. `npx eas-cli credentials` → Android → preview 빌드의 키스토어 → **SHA1 Fingerprint** 복사
2. Google Cloud 콘솔(웹 클라이언트 ID를 만든 **같은 프로젝트**) → API 및 서비스 → 사용자 인증 정보 → 사용자 인증 정보 만들기 → OAuth 클라이언트 ID → 유형 **Android**
   - 패키지 이름 `com.addictionary.app`, SHA-1 인증서 지문은 1의 값
3. OAuth 동의 화면이 "테스트" 상태면 **테스트 사용자**에 로그인할 Google 계정을 추가한다 (또는 "프로덕션으로 게시")
4. 서버 `.env`의 `GOOGLE_CLIENT_IDS`에는 **웹 클라이언트 ID**가 있어야 한다 (앱이 받는 ID 토큰의 대상이 웹 클라이언트 ID). Android 클라이언트 ID는 넣지 않아도 된다
- 등록은 몇 분 뒤 반영된다. APK를 다시 빌드할 필요는 없다 (같은 키스토어로 서명되므로)

### 참고
- 릴리스 APK(= preview 빌드)에서는 **데모 로그인으로 넘어가지 않는다**. Google 로그인이 안 되면 오류를 보여 준다. 데모 계정은 Expo Go·웹(개발 모드)에서만
- 서버 주소 직접 입력은 `EXPO_PUBLIC_SHOW_DEV_TOOLS=1`인 개발용 실행에서만 보인다 (설정 → 정보)
- `app.json`의 `usesCleartextTraffic`은 개발 중 LAN(http) 접속용으로 남겨 둠. 공개 주소는 https
- `app.json`의 google-signin `iosUrlScheme`은 iOS용 자리표시 값이다(시연은 Android)
- 백엔드는 `--proxy-headers`로 떠서, ngrok 뒤에서도 음성 주소가 `https://<NGROK_DOMAIN>/...` 로 만들어진다

## 3. 확인
- 서버: `https://<NGROK_DOMAIN>/health` → `model_backend: "custom"`, `model_status: "ready"`, `ready: true`
- APK: 처음 화면에 "데모 계정으로 로그인돼요" 안내가 **없어야** 한다 → Google로 계속하기 → 계정 선택 → 홈
- 발음 검사 한 번 → 결과 화면에 "예시 결과" 표시가 없으면 실제 모델 점수. 단어·AI 음성 재생 확인
