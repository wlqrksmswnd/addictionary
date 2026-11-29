# 실행과 APK 빌드

앱(Expo)과 백엔드(FastAPI, `backend/`)를 **저장소 최상위 `.env` 하나**로 함께 띄운다.

## 0. 처음 한 번
1. **Docker Desktop** 설치 → 켜기 (https://www.docker.com/products/docker-desktop/, WSL2 필요)
2. `.env.example`을 복사해 저장소 최상위에 `.env`로 저장하고 값을 채운다 (`.env`는 git에 올라가지 않음)
   - 백엔드: `GOOGLE_TTS_API_KEY`, `GOOGLE_CLIENT_IDS`, `JWT_SECRET`, `MYSQL_*`
   - 앱: `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID` (Google 로그인, APK에서만)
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

## 2. 시연 — APK
```bash
npm run server         # 백엔드만 띄우고 서버 주소 출력 (예: http://192.168.0.10:8000)
```
앱 **설정 → 서버 주소**에 출력된 주소를 넣고 "연결 확인". (APK에는 빌드할 때 주소가 들어가지만, 시연장에서 IP가 바뀌면 여기서 바꾼다.)

### APK 빌드 (EAS, 처음 한 번)
1. Expo 계정 로그인: `npx eas-cli login`
2. 빌드: `npx eas-cli build -p android --profile preview` → 끝나면 APK 다운로드 링크
   - `.env`의 `EXPO_PUBLIC_*` 값이 빌드에 들어간다. EAS 클라우드 빌드는 로컬 `.env`를 읽지 않으므로
     `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID`(필요하면 `EXPO_PUBLIC_API_BASE_URL`)를 EAS 환경 변수로도 등록한다:
     `npx eas-cli env:create --name EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID --value <웹 클라이언트 ID> --environment preview`
3. **Google 로그인 등록** (Google Cloud 콘솔 → API 및 서비스 → 사용자 인증 정보)
   - `npx eas-cli credentials` → Android → 키스토어의 **SHA-1** 확인
   - "Android" OAuth 클라이언트 만들기: 패키지 `com.addictionary.app` + 위 SHA-1
   - "웹 애플리케이션" OAuth 클라이언트 ID를 앱 `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID`와 서버 `GOOGLE_CLIENT_IDS`에 **둘 다** 넣는다
     (앱이 받는 ID 토큰의 대상이 웹 클라이언트 ID라서 서버가 이 값으로 검증)
- 릴리스 APK는 기본으로 http 접속을 막아서 `app.json`의 `expo-build-properties`로 `usesCleartextTraffic`을 켜 두었다(LAN 서버 접속용).
- `app.json`의 google-signin `iosUrlScheme`은 iOS용 자리표시 값이다(시연은 Android). iOS를 빌드하려면 iOS 클라이언트 ID로 바꾼다.

## 3. 확인
- 서버: `http://localhost:8000/health` → `model_backend: "custom"`, `model_status: "ready"`, `ready: true`
- 앱: 설정 → 서버 주소 → "연결 확인"이 "연결됨 · 우리 AI 모델"
- 결과 화면에 "예시 결과" 표시가 없으면 실제 모델 점수
