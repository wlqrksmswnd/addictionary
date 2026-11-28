# 설계 메모 (구현 세부와 결정 기록)

README 에서 옮긴 단계별 구현 메모다. 처리 흐름 요약은 [`pipeline.md`](pipeline.md), API 형식은 [`api_schema.md`](api_schema.md),
결정이 필요한 값은 [`todo_user.md`](todo_user.md) 를 본다.

## 음성 전처리

`app/services/audio.py`의 `preprocess_audio(파일, 작업폴더)`:

1. `ffprobe`로 형식 확인 → 허용(`ALLOWED_AUDIO_FORMATS`: wav, m4a, webm, mp3)이 아니거나 읽을 수 없으면 `unsupported_format`
2. `ffmpeg`로 16kHz 모노 16-bit WAV 변환 (최대 길이 + 0.5초까지만 디코딩)
3. 길이 검증: `AUDIO_MAX_SEC`(30초) 초과 → `too_long`, `AUDIO_MIN_SEC`(0.3초) 미만 → `too_short`
4. VAD로 앞뒤 무음 제거: 발화가 없으면 `no_speech`, 발화 길이가 최소 미만이면 `too_short`
5. 결과: float32 파형, 원본 기준 자른 구간(`trim_start_sec` — 음소 시각을 녹음 기준으로 되돌릴 때 더함)

### VAD 구현 선택 (기록)

| 후보 | 결과 |
|---|---|
| `webrtcvad` (원본) | Windows에서 C 컴파일러(MSVC) 없이 **빌드 실패** |
| `py-webrtcvad-wheels` | PyPI에 해당 이름의 배포판 없음 |
| **`webrtcvad-wheels`** | **사용 중.** Windows/Linux 미리 빌드된 휠 제공, import 이름은 동일하게 `webrtcvad` |
| 에너지 기반 VAD | 대체용으로 구현. `VAD_BACKEND=auto`(기본)는 `webrtcvad` import 실패 시 자동으로 이쪽을 쓴다. `VAD_BACKEND=energy`로 강제 가능 |

webrtcvad 동작 메모:
- 시작 직후 약 3프레임(90ms)은 잡음만 있어도 음성으로 판정한다(내부 잡음 추정 초기화 전). 앞쪽 10프레임으로 먼저 상태를 초기화(prime)한 뒤 처음부터 다시 판정해서 해결했다.
- 발화가 끝난 뒤 약 3프레임의 hangover가 있어 발화 길이가 0.1초 정도 길게 잡힌다.
- 연속 `VAD_MIN_SPEECH_FRAMES`(3) 프레임 이상만 발화로 인정해서 짧은 잡음 튐을 무시한다.

## 로그 멜 / G2P

- `features.log_mel(파형)` → `[T, 80]` float32. 윈도우 400 / 홉 160 / 80 bins(고정 규약) + 발화 단위 평균·분산 정규화.
  n_fft, center 등 규약에 없는 값은 `MEL_*` 설정(현재 torchaudio 기본값) — **학습 팀과 맞춰야 함**.
- `g2p.sentence_to_phonemes(문장)` → 단어별 음소(`word`, `normalized`, `phonemes`, `oov`), 전체 음소열, 음소→단어 인덱스.
  조회 순서: 동형이의어(품사) → CMUdict → g2p_en 신경망 예측(`oov=True`). 강세 숫자 제거, 숫자는 영어로 풀어 읽음("3" → TH R IY).
  - 알려진 한계: g2p_en의 동형이의어 데이터가 부정확하다(예: "I live here" → L AY V, "I will read" → R EH D). g2p_en 자체 출력과 동일.
- `grouping.group_by_word(단어들, 음소별 결과, 단어 인덱스)` → 단어 단위로 묶기(정렬·GOP 결과에 재사용).

## 강제 정렬 / GOP / 재녹음 판정

`scoring.evaluate_phonemes(log_probs[T', 40], g2p결과, speech_sec, time_offset_sec)` 하나로 실행된다.

1. **길이 비율** (`validity.check_duration`): 발화 초 / 정답 음소 수가 `MIN_SEC_PER_PHONEME` 미만 → `too_short`, `MAX_SEC_PER_PHONEME` 초과 → `too_slow`
2. **강제 정렬** (`alignment.forced_align`): CTC Viterbi. `ALIGN_BACKEND=viterbi`(직접 구현, 기본) 또는 `torchaudio`(`torchaudio.functional.forced_align`, 같은 인터페이스)
3. **정렬 신뢰도** (`validity.check_alignment`): 정렬 경로 전체 평균 로그확률이 `MIN_ALIGN_CONFIDENCE` 미만 → `text_mismatch`
4. **GOP** (`gop.compute_gops`): 구간 평균(정답 음소 로그확률) − 구간 평균(프레임별 최대 음소 로그확률, blank 제외). 0~100은 `GOP_SCORE_FLOOR`(0점)~`GOP_SCORE_CEIL`(100점) 선형 환산
5. **조립** (`scoring.build_words`): 응답 `words[]`/`phonemes[]`. 단어 점수는 `WORD_SCORE_AGG`(mean|min). `error_type`/`tip`은 아직 null

정렬 동작 메모:
- 음소 구간은 두 가지다. GOP는 음소로 정렬된 프레임만 쓰고, 응답 `start_sec`/`end_sec`는 음소 사이 blank를 양쪽에 반씩 붙인 표시용 구간(빈틈 없음)이다.
- **정확한 동점은 blank로 정렬한다.** 잘못 발음한 구간은 그 음소와 이웃 음소 모두 확률이 낮아 동점이 생기는데, 이웃이 그 프레임을 가져가면 멀쩡한 이웃 점수까지 깎인다(Mock 테스트로 발견). blank 쪽에 아주 작은 보너스(1e-6)를 줘서 정확한 동점만 blank가 이기게 했다. torchaudio 백엔드에는 이 규칙이 없어 동점 입력에서 결과가 다를 수 있다.
- 한계: 잘못 발음한 음소는 표시용 구간이 실제 구간의 일부만 덮는다(나머지는 다음 음소 표시 구간에 붙음). 점수에는 영향 없음.

Mock으로 결과 보기: `python -m scripts.demo_alignment` (정상 / TH→S / R→L / V→B·F→P / 탈락+삽입 / 다른 문장)

## 오류 유형 판별 / 교정 문구

`errors.detect_errors(log_probs, 정렬, g2p)` — `evaluate_phonemes`가 자동으로 호출해 `error_type`, `heard`, `tip`을 채운다.

| 유형 | 판정 | 설정(모두 임시값) |
|---|---|---|
| 치환 | 음소 구간에서 **혼동 후보**(`data/confusions.json`) 평균 확률 − 정답 평균 확률 ≥ 기준 → `heard`=후보. 후보 목록 밖 음소는 판정하지 않음. blank는 빼고 음소끼리 정규화해서 비교(`GOP_EXCLUDE_BLANK`) | `SUBSTITUTION_MIN_PROB_DIFF` |
| 탈락 | 구간이 짧고 정답 확률이 낮으며, 그 자리가 blank나 이웃 음소로 설명될 때 | `DELETION_MAX_SEC`, `DELETION_MAX_PROB`, `DELETION_SCOPE` |
| 삽입 | 정렬상 blank인 구간에서 한 모음이 높은 확률로 이어질 때. 이웃 음소의 연장인 모음은 제외 | `INSERTION_MIN_PROB`, `INSERTION_MIN_SEC` |

- **교정 문구는 `data/corrections.json`만 고치면 바뀐다.** 파일 수정 시각이 바뀌면 다음 요청에서 다시 읽으므로 서버 재시작도 필요 없다. 음소 오타·구조 오류는 어디가 틀렸는지 알려주는 에러로 막는다.
- 문구 형식: `substitution.{정답}.{들린}`, `deletion.word_final.{음소}` / `deletion.other.{음소}`, `insertion.{모음}`. 조합이 없으면 `tip`은 null.
- 혼동 후보에 없는 조합의 문구는 쓰이지 않는다(테스트가 짝을 확인).
- 판단 보류 규칙: TH→Z처럼 후보 밖 음소로 들리면 점수는 낮아도 `error_type`은 null. 탈락으로도 오판하지 않는다.
- 낮은 점수 안내: `error_type`이 null인데 음소 점수가 `LOW_SCORE_TIP_THRESHOLD` 미만이면 `corrections.json`의 `low_score`(`by_phoneme` → `general`) 문구를 `tip`에 넣는다.
- 삽입 감점: 단어 점수 = 정답 음소 점수 집계 − `INSERTION_PENALTY` × 삽입 수(최소 1점이라 삽입이 있으면 100점 불가).
- 삽입 위치: 단어 안 자음 사이(street의 S_T) → 그 자리 / 단어 끝 자음 뒤·문장 끝 → 앞 단어 끝 / 문장 맨 앞 → 첫 단어 맨 앞.
- **모든 판정 규칙과 기준값은 Mock 확률로만 검증했다.** 실제 모델 출력(8단계)으로 다시 확인해야 한다(`docs/todo_user.md` 맨 앞).

## 억양 평가 (pitch + DTW)

음소 모델과 독립. `intonation.evaluate_intonation(사용자 파형, 기준 파형, "native"|"tts")`.

1. **pitch** (`pitch.py`): `librosa.pyin`으로 F0 추출(10ms 간격) → 반음 변환 → 유성음 평균을 빼서 목소리 높이 차이 제거 → 무성음은 `PITCH_UNVOICED`(interpolate: 유성음 사이 선형 보간, 앞뒤는 잘라냄 / drop: 제외). 유성음이 `PITCH_MIN_VOICED_SEC` 미만이면 `too_short`, 전혀 없으면 `no_voiced` 사유 코드(예외 아님) → 응답 `intonation`=null
2. **DTW** (`intonation.py`): 기본 FastDTW(`INTONATION_FASTDTW_RADIUS`=10). `INTONATION_DTW_METHOD=band`로 Sakoe-Chiba band DTW(`INTONATION_DTW_BAND`=30)도 쓸 수 있다
3. **점수**: 거리 ÷ 정렬 경로 길이(스텝당 평균 반음 차이) → `INTONATION_DIST_BEST`(100점)~`INTONATION_DIST_WORST`(0점) 선형 환산 (임시값)
4. **응답 곡선**: DTW 경로를 따라 대응점을 짝지어 `user_curve`/`ref_curve` 길이를 맞추고 최대 100점으로 줄임
5. `reference`가 `native`면 `counts_toward_total=true`, `tts`면 `false`

### FastDTW는 근사값이다

- **FastDTW는 정확한 DTW가 아니다.** 곡선을 거칠게 줄여 경로를 찾고 반경(radius) 안에서만 다듬는 근사 알고리즘이라, 거리가 정확한 DTW보다 **같거나 크다**(최적 경로를 놓칠 수 있음). 반경이 클수록 정확해지지만 느려진다.
- band DTW는 band 안에서 **정확한** DTW다. band가 최적 경로를 포함하면 정확한 DTW와 거리가 같다.
- FastDTW의 radius는 근사 정확도를 위한 값이라 **시간 늘이기 폭을 제한하지 않는다.** 그래서 서로 다른 억양도 한쪽 곡선의 한 점에 오래 머무는 방식으로 꽤 가깝게 맞춰질 수 있다(합성 음성에서 '계속 내림' vs '올라갔다 내려옴': FastDTW 0.55 → band 0.77 반음/스텝). band는 이를 막고, 말 속도 차이는 대각선을 길이 비율로 기울여 그대로 허용한다.

### 속도 비교 (`python -m scripts.bench_dtw`)

이 환경(Windows, Python 3.12)의 결과 — **fastdtw 0.3.4가 C 확장 없이 순수 Python으로 설치됨**:

| 곡선 길이 | FastDTW (r=10) | band DTW (±30) | 정확한 DTW | 빠른 쪽 | 근사 오차 |
|---|---|---|---|---|---|
| 1초 (100×125) | 25.4ms | 1.3ms | 3ms | band ×19 | 0% |
| 3초 (300×375) | 67.2ms | 5.1ms | 22ms | band ×13 | 0% |
| 10초 (1000×1250) | 304.9ms | 19.6ms | 238ms | band ×16 | 0% |
| 30초 (3000×3750) | 1043.9ms | 74.9ms | 생략 | band ×14 | - |

- 이 입력과 설치 상태에서는 **band DTW가 모든 길이에서 더 빨랐다.** FastDTW가 항상 빠르지는 않다. C 확장이 있는 환경이나 band를 넓게 잡으면 결과가 달라질 수 있으므로 배포 환경에서 다시 돌려 볼 것.
- pyin 첫 호출은 numba 컴파일로 약 7초가 걸린다(이후 약 0.1초/2초 음성). 서버 시작 시 미리 한 번 호출해 두는 것을 고려.

## 평가 파이프라인 (`POST /evaluate`)

`app/services/pipeline.py`의 `run_evaluation`:

| 단계 (로그 이름) | 하는 일 | 실패하면 |
|---|---|---|
| `upload` | 녹음(·기준 음성) 비동기 저장, 요청별 임시 폴더 | 400 / 413 |
| `preprocess` | FFmpeg 16kHz 모노 변환, VAD 무음 제거, 길이 검증 | `retry` (형식·무음·길이), ffmpeg 없음 → 503 |
| `g2p` | 문장 → 단어별 음소 | 단어 없음 → 400, 발음 사전 없음 → 503 |
| `features` / `model` | 로그 멜 `[T,80]` → 음소 로그확률 `[T/2,40]` (`MODEL_BACKEND`) | 모델 미구현 → 503 |
| `alignment` / `gop` / `errors` / `assemble` | 강제 정렬, GOP, 치환·탈락·삽입 판별, `words[]` 조립 | `retry` (`too_short`/`too_slow`/`text_mismatch`) |
| `intonation` | 기준 음성: `reference_audio`가 있으면 native, 없으면 TTS | **실패해도 발음 결과는 반환, `intonation`=null** |
| `calibrate` | 점수 보정기(`CALIBRATOR_BACKEND`)로 문장 점수 | 보정 모델 미구현 → 503 |
| `save` | `evaluations` 테이블에 저장 (`user_id`=null, retry 포함) | **저장 실패해도 응답은 반환** (로그) |

- **점수 보정** (`app/models/calibrator_formula.py`, `score_source="formula"`): 문장 점수는 **음소 점수**에서 집계한다(단어 점수에서가 아님). 발음 = 0.9×평균 + 0.1×최솟값(음소 점수, 삽입 제외; 가중치는 설정값, 2026-11-28 조합 B) − `INSERTION_PENALTY`×삽입 수÷단어 수(단어별 삽입 감점의 평균 → 모든 음소가 100점이면 단어 점수 평균과 같다). 삽입이 하나라도 있으면 100이 되지 않는다(최대 99.9). native 억양이면 0.8×발음 + 0.2×억양. 가중치는 `SENTENCE_SCORE_W_MEAN`/`W_MIN`/`INTONATION_WEIGHT`(임시값). 학습된 보정 모델을 같은 `ScoreCalibrator` 인터페이스로 만들어 `predict()`가 `score_source="calibration_model"`을 내면 응답에 그대로 나간다.
- **단계별 시간**은 로그 한 줄, 전체는 `meta.latency_ms`:
  ```
  INFO app.services.pipeline: evaluate ok | total=231ms upload=2ms preprocess=95ms g2p=3ms features=6ms model=1ms alignment=4ms gop=1ms errors=3ms assemble=1ms intonation=103ms calibrate=0ms save=9ms
  ```
- **예외**: 서버 준비 문제는 503 `service_unavailable`, 그 밖의 예외는 500 `internal_error` — 둘 다 원인(트레이스백)은 서버 로그에만 남기고 응답에는 넣지 않는다.

평가 호출 예 (`-F`는 JSON이 아니라 폼이라 cmd·PowerShell(`curl.exe`)에서도 따옴표 문제 없이 동작한다):
```bash
curl -F "audio=@rec.wav" -F "text=I think so." localhost:8000/evaluate
curl -F "audio=@rec.wav" -F "text=I think so." -F "reference_audio=@native.wav" localhost:8000/evaluate
```

## 로그인 / 사용자별 기록

| API | 설명 |
|---|---|
| `POST /auth/login` | 구글 토큰(`id_token` 권장, 또는 `access_token`) → 서버 검증 → 사용자 생성/조회 → 자체 JWT |
| `GET/POST /me/sentences`, `DELETE /me/sentences/{id}` | 내가 추가한 문장 |
| `GET /me/history?limit=N` | 내 평가 기록 (최신순) |
| `GET /me/weak-phonemes?limit=N` | 자주 틀리는 소리 (오류 횟수 → 평균 GOP 순) |

- **설정** (`.env`에만, 저장소에 넣지 않음): `GOOGLE_CLIENT_IDS`(플랫폼별 클라이언트 ID JSON 배열), `JWT_SECRET`(32자 이상, `python -c "import secrets; print(secrets.token_urlsafe(48))"`). 없으면 로그인·`/me`는 503 `auth_not_configured`.
- **구글 토큰 검증** (`app/services/auth.py` `GoogleVerifier`):
  - `id_token`: 구글 공개키(JWKS)로 **서명을 서버에서 직접 검증**하고 `iss`(구글), `aud`(우리 클라이언트 ID), `exp`를 확인. 공개키는 캐시하고, 모르는 `kid`면 다시 받되 최소 60초 간격(엉터리 토큰으로 구글을 반복 호출하지 않게).
  - `access_token`: 구글 tokeninfo 로 조회하고 `aud`/`azp`가 우리 클라이언트 ID 인지 확인 — **다른 앱용으로 발급된 토큰으로 로그인하는 것을 막는다.**
  - 사용자 식별은 `(provider, 구글 sub)`. 이메일은 바뀔 수 있어 식별에 쓰지 않고, 구글이 확인한(`email_verified`) 경우에만 저장.
- **자체 JWT**: HS256, `sub`=사용자 ID, `iss`/`aud` 고정, 유효 `JWT_EXPIRE_MINUTES`(7일, 임시). 갱신 토큰 없음(만료되면 다시 로그인).
- **인증 의존성** (`app/api/deps.py`): `CurrentUser`(필수 → 없거나 잘못되면 401 + `WWW-Authenticate: Bearer`), `OptionalUser`(`/evaluate` — 헤더가 없으면 비로그인, **헤더가 있는데 잘못되면 401**).
- **`/evaluate` 기록**: 로그인한 경우에만 `evaluations`에 저장(`user_id`, `retry_reason` 포함). 비로그인은 평가만 하고 저장하지 않는다.
- **테스트**: 제공자 검증기를 `ProviderVerifier` 인터페이스로 감싸 가짜 검증기(`tests/conftest.py` `FakeVerifier`, `login` 픽스처)로 바꿔 끼운다. 실제 `GoogleVerifier`도 테스트용 RSA 키로 서명한 구글 형식 토큰과 모킹한 JWKS·tokeninfo 로 검증한다(`tests/test_auth.py`).

## 단어 사전 / TTS

| API | 설명 |
|---|---|
| `GET /words/{word}` | 뜻·발음기호·예시 음성 URL. 사전에 음성이 없으면 TTS 음성으로 대체 |
| `POST /tts` | `{text, voice}` → WAV 음성 파일 URL (최대 20단어) |
| `GET /audio/tts/{file}` | 생성된 WAV 파일 |

- **사전**(`dictionary.py`): [Free Dictionary API](https://dictionaryapi.dev/)(키 불필요). 결과를 DB(`word_entries`)에 캐시하고 캐시가 있으면 외부 호출을 하지 않는다. 사전에 없는 단어(404)도 `DICTIONARY_NOT_FOUND_TTL_HOURS` 동안 캐시. 타임아웃·429(Retry-After 존중)·5xx는 지수 백오프로 재시도. 음성 URL이 비어 있으면 `needs_tts`로 표시해 TTS로 대체.
- **TTS**(`tts.py`): Google Cloud Text-to-Speech REST(`text:synthesize`), LINEAR16 / 16kHz 요청 → base64 `audioContent`(WAV 헤더 포함)를 디코딩해 저장. `TtsEngine` 인터페이스로 감싸 다른 엔진으로 바꿀 수 있다(지금은 Google만).
  - **캐시**: (텍스트, 언어, 목소리, 인코딩, 샘플레이트) 해시로 `TTS_CACHE_DIR`에 저장. 같은 요청은 Google을 다시 부르지 않는다. Docker에서는 `tts-cache` 볼륨에 보관.
  - **과금 방지**: 입력 최대 `MAX_SENTENCE_WORDS`(20)단어, 하루 호출 상한 `TTS_DAILY_LIMIT`(DB `tts_usage`에 기록 → 재시작해도 유지, 캐시 적중은 세지 않음).
  - 사용자가 추가한 문장의 억양 비교 기준은 TTS 음성(`reference_audio.py`, `reference='tts'` → 총점 미반영).

### API 키 다루기

- `GOOGLE_TTS_API_KEY`는 **`.env`에만** 넣는다(`.gitignore`에 포함, `.env.example`에는 빈 값). 설정에서는 `SecretStr`이라 출력해도 `**********`로 보인다.
- 키는 요청의 `key` 쿼리 파라미터로 보낸다. httpx는 INFO 로그에 요청 URL 전체를 남기고 예외 메시지에도 URL이 들어가므로, **httpx/httpcore/app 로거에 `key=…`를 `***`로 가리는 필터**를 달고, 예외 문자열은 메시지·로그에 쓰지 않는다. 테스트(`test_key_never_appears_in_logs_or_errors`)가 성공·4xx(키가 든 에러 본문)·연결 오류 모두에서 키가 로그와 응답에 없는지 확인한다.
- 테스트는 개발자 `.env`를 읽지 않고(conftest), 모킹되지 않은 외부 호출은 실패시킨다. **실제 Google 호출은 키를 넣고 직접 확인**: `python -m scripts.list_voices` → `curl -X POST localhost:8000/tts -H "Content-Type: application/json" -d '{"text":"Hello"}'`

### 명령어 예시 (터미널별 JSON 따옴표 주의)

Windows **cmd**와 **PowerShell**은 `-d '{"text":"Hello"}'` 안의 큰따옴표를 지우고 넘긴다. 서버에는 `{text:Hello}`가 도착해 400 `invalid_request`("요청 본문이 올바른 JSON 형식이 아닙니다")가 난다.

| 터미널 | 명령 |
|---|---|
| Git Bash / macOS / Linux | `curl -X POST localhost:8000/tts -H "Content-Type: application/json" -d '{"text":"Hello"}'` |
| cmd | `curl -X POST localhost:8000/tts -H "Content-Type: application/json" -d "{\"text\":\"Hello\"}"` |
| PowerShell (권장) | `Invoke-RestMethod -Method Post -Uri http://localhost:8000/tts -ContentType "application/json" -Body '{"text":"Hello world"}'` |
| PowerShell + curl.exe | `curl.exe -X POST localhost:8000/tts -H "Content-Type: application/json" -d '{\"text\":\"Hello\"}'` — **문장에 공백이 있으면 깨진다**(Windows PowerShell 5.1 동작). 공백 있는 문장은 위 `Invoke-RestMethod` 사용 |
| 어느 터미널이든 | JSON을 파일(`body.json`)에 저장하고 `curl -X POST localhost:8000/tts -H "Content-Type: application/json" --data @body.json` |
| 브라우저 | `http://localhost:8000/docs` → `POST /tts` → Try it out |

PowerShell의 `curl`은 진짜 curl이 아니라 `Invoke-WebRequest`의 별칭이라 `-X`/`-H`/`-d`가 동작하지 않는다(`curl.exe`로 써야 진짜 curl). 응답은 `charset=utf-8`을 명시하므로 PowerShell에서도 한국어 메시지가 깨지지 않는다.

### TTS 목소리 선택 (TODO(USER): 확정 필요)

목소리 이름은 추측하지 않는다. `TTS_VOICE_MALE`/`TTS_VOICE_FEMALE`이 비어 있으면 이름 없이 `ssmlGender`만 보내 Google이 고른 기본 목소리를 쓴다(어떤 종류가 골라지는지는 실제 호출로 확인 필요). 실제 이름은 `python -m scripts.list_voices --gender FEMALE`로 확인한다.

목소리 종류마다 무료 한도와 단가가 다르다. 2026-11-26 기준 [공식 가격표](https://cloud.google.com/text-to-speech/pricing)에 나온 값(월, 문자 수 기준 — 공백 포함):

| 종류 (이름 예) | 월 무료 | 초과 단가 (100만 자당) |
|---|---|---|
| Standard (`en-US-Standard-*`) | 400만 자 | $4 |
| WaveNet (`en-US-Wavenet-*`) | 400만 자 | $4 |
| Neural2 (`en-US-Neural2-*`) | 100만 자 | $16 |
| Chirp 3: HD (`en-US-Chirp3-HD-*`) | 100만 자 | $30 |
| Studio (`en-US-Studio-*`) | 100만 자 | $160 |

- 주의: 오래된 TTS 소개 페이지는 WaveNet 무료 한도를 100만 자로 적고 있어 가격표와 다르다. **확정 전에 가격표와 결제 콘솔에서 다시 확인할 것.** 무료 한도를 넘으면 결제가 자동으로 청구된다.
- 선택 기준 제안: 발음 교정용 기준 음성은 자연스러움이 중요하지만, 같은 문장은 캐시되므로 실제 호출 수는 (서로 다른 문장 × 목소리 2개)에 가깝다. 무료 한도가 큰 **WaveNet 또는 Standard로 시작**하고, 억양이 부자연스러우면 Neural2를 검토하는 순서를 권장한다. 하루 상한(`TTS_DAILY_LIMIT`)은 고른 종류의 월 무료 한도 ÷ 30 ÷ 평균 문장 길이를 넘지 않게 잡는다(예: 400만 자 ÷ 30 ÷ 약 60자 ≈ 2,200회/일).

## 모델 어댑터 상세

### custom — 학습 팀 체크포인트 (`app/models/custom.py`)

```
MODEL_BACKEND=custom
MODEL_CHECKPOINT_PATH=checkpoints/phoneme_model.pt     # TorchScript 면 이것만
CUSTOM_MODEL_CLASS=models.phoneme_net:PhonemeNet       # state_dict 면 모델 클래스와
CUSTOM_MODEL_KWARGS={"hidden": 256}                    # 생성자 인자
MODEL_DEVICE=auto                                      # auto | cpu | cuda
```
- 로드 직후 더미 입력으로 출력 규약(`[T//2, 40]`, 클래스 40개, `log_softmax`)을 검사해, 어긋나면 무엇이 틀렸고 어떻게 고치는지 알려준다.
- 체크포인트가 없으면: `MODEL_CHECKPOINT_PATH 가 비어 있습니다 … 아직 없으면 MODEL_BACKEND=mock 으로 두세요` / `체크포인트 파일이 없습니다: <경로>`.

### public — 공개 모델 (`app/models/public.py`, 임시 검증용)

> **최종 제출용이 아니다.** 실제 음성에서 파이프라인(정렬·GOP·오류 판별·점수)이 끝까지 도는지, 임계값이 어떤 분포를 보이는지 확인하는 용도다.

- 설치: `pip install -e ".[public]"` (transformers). 첫 실행 때 모델(기본 `facebook/wav2vec2-lv-60-espeak-cv-ft`, 약 1.3GB, apache-2.0)을 내려받는다. 모델 이름은 `PUBLIC_MODEL_NAME`(TODO(USER): 확정).
- 이 모델은 멜이 아니라 **원본 파형**을 입력으로 받는다. 고정 인터페이스 `predict(mel)`은 그대로 두고, public 만 `requires_waveform = True` + `predict_waveform(파형, num_frames)`로 파이프라인이 파형을 넘긴다 (custom·mock 은 멜 규약).
- 출력 간격은 20ms(합성곱 stride 320)로 같지만 프레임 수가 멜 기준 `T//2`와 1개쯤 다를 수 있어, 확률을 시간축으로 선형 보간해 `T//2`에 맞춘다 (간격이 다른 모델도 같은 방식).
- **음소 매핑** (`data/phoneme_map_public.json`, espeak IPA 392개 토큰 → ARPAbet 39 + blank):
  - **merge**: 가장 가까운 ARPAbet 하나에 합친다 (예: `ɐ`·`ə` → AH, `ɫ` → L, `tʰ` → T, `ʔ` → T, `ʁ` → R).
  - **split**: 토큰 하나가 ARPAbet 여러 개면 확률을 똑같이 나눈다 (예: `ɑːɹ` → AA+R, `əl` → AH+L, flap `ɾ` → T+D). GOP 는 정답 확률 − 최대 확률이라 똑같이 나뉜 두 음소는 손해를 보지 않는다.
  - **blank**: `<pad>`(CTC blank)와 특수 토큰.
  - **제외 → blank**: 표에 없는 토큰(다른 언어 음소, 성조 숫자 등). 영어 음소가 아닌 소리이므로 정답 음소 점수가 낮아지는 게 맞다고 봤다.
  - 실제 vocab 적용 결과: 392개 중 merge 92 · split 14 · blank 4 · 제외 282. 39개 음소가 모두 최소 한 토큰에서 오는지 로드할 때 검사한다.
- 알려진 차이: 이 모델은 "walk"의 모음을 AA(ɑ)로 듣는다(미국 영어 cot-caught 합류). CMUdict 는 AO 라 **AO 음소가 실제보다 낮게 평가될 수 있다** (점검 리포트 4절).

### 모델 점검 리포트 (`scripts/check_model.py`)

```bash
python -m scripts.make_samples_sapi                 # (Windows) 내장 영어 음성으로 샘플 6개 + samples.json 생성 (커밋 안 함)
python -m scripts.check_model --backend public      # → configs/thresholds_report.md
```
출력 shape, 정렬 신뢰도(맞는 문장 vs 다른 문장), GOP 분포, 음소별 평균 확률, 초/음소를 정리한다. 임계값을 정할 때 참고한다.
실제 녹음이 생기면 `data/samples/<폴더>/samples.json`(`[{"file": "...", "text": "..."}]`)을 만들고 `--samples <폴더>`로 다시 돌린다.

### 실제 모델 확인 결과 (2026-11-28, 학습 모델 + 사용자 녹음)

학습 모델(`checkpoints/phoneme_model.pt`, wav2vec2-base + CTC, AI Hub test PER 16.8%)로 사용자 녹음 3개와 SAPI 합성 음성을
돌린 결과. 목표 문장은 모두 "Think about the weather." (녹음은 커밋하지 않음: `samples_local/`).

| 녹음 | 판정 (변경 후) | 총점 | 정렬 신뢰도 | 초/음소 | 모델이 들은 음소열 (greedy) |
|---|---|---|---|---|---|
| 맞게 읽음 (`_ok`) | ok | 58.9 | -0.218 | 0.212 | `TH IH NG K IH NG AO L B AW T AH L EH T ER` |
| TH→S (`_wrong_th`) | ok, **TH 치환→S** (GOP -8.4) | 54.4 | -0.405 | 0.139 | `S IH NG K T AA B AW T DH AH L EH T ER` |
| 다른 문장 (`_other`, "I like pizza") | **retry (text_mismatch)** | — | -1.027 | 0.152 | `AY L AY K P IY S ER` |

- 목표 음소열: `TH IH NG K AH B AW T DH AH W EH DH ER`. 두 녹음 모두 weather 를 `L EH T ER` 로 들어 W·DH 가 0점
  (실제 발음 확인 필요).
- mock 은 녹음을 듣지 않는다: 세 녹음 모두 ok · 100점 · 신뢰도 -0.105.
- 합성 음성(SAPI 32개): 영어 목소리 맞는 문장 -0.161 ~ -0.001, 다른 문장 -3.28 ~ -1.59 / 한국어 목소리(Heami)가 읽은 영어는
  맞는 문장 -0.753 ~ -0.273, 다른 문장 -2.31 ~ -0.72 → **일부 겹침**. 이를 근거로 `MIN_ALIGN_CONFIDENCE` 를 -3.0 → **-0.85**
  (임시값). mock 은 blank 가 없어 분포가 달라 `MOCK_MIN_ALIGN_CONFIDENCE`(-3.0) 를 따로 쓴다.

**임계값별 값** (사용자 녹음 기준)

| 임계값 | 현재 | 맞게 읽음 / TH→S / 다른 문장 | 메모 |
|---|---|---|---|
| `MIN_ALIGN_CONFIDENCE` | -0.85 (이전 -3.0) | -0.218 / -0.405 / -1.027 | 이전 값으로는 다른 문장도 통과 |
| `MIN_SEC_PER_PHONEME` / `MAX_SEC_PER_PHONEME` | 0.03 / 0.5 | 0.212 / 0.139 / 0.152 | 모두 정상 범위 |
| `GOP_SCORE_FLOOR` / `CEIL` | -5 / 0 (측정 당시, 이후 -10 / 0 으로 변경) | 틀린 음소 GOP -6 ~ -14, 맞는 음소 대부분 0 | 구분됨 |
| `SUBSTITUTION_MIN_PROB_DIFF` | 0.2 (측정 당시, 이후 0.4) | TH: 정답 0.00 vs S 0.99 | 치환 잡힘 |
| `DELETION_MAX_SEC` | 0.04초 | 정렬 구간이 모든 음소 0.02~0.04초 | 길이 조건은 사실상 항상 통과 |
| `DELETION_MAX_PROB` | 0.3 | the 의 DH: 원래 0.16 / blank 제외 0.96 | blank 제외 확률로 바꿔 오판 해소 |
| `INSERTION_MIN_PROB` / `INSERTION_MIN_SEC` | 0.5 / 0.06초 | 소리마다 1프레임(0.02초) | **삽입은 사실상 잡히지 않음** (todo_user 4절) |

**탈락 판정 변경 전후** (사용자 녹음, 음소별)

| 녹음 | 음소 | 원래 확률 / blank 제외 | 변경 전 | 변경 후 |
|---|---|---|---|---|
| 맞게 읽음 | the 의 DH | 0.16 / 0.96 | deletion (오판) | 정상 |
| 다른 문장* | about 의 T | 0.14 / 0.94 | deletion | 정상 (모델이 들은 소리) |
| 다른 문장* | B, DH, DH | 0.00 / 0.00~0.01 | deletion | deletion (그대로) |

\* 다른 문장은 이제 재녹음으로 끝나므로, 비교를 위해 정렬 신뢰도 기준만 -3.0 으로 낮춰 돌린 값. 총점은 바뀌지 않음
(점수는 GOP 로 계산하고 탈락은 유형 표시).

**warm-up 전후** (custom, CPU, 새 프로세스에서 측정)

| | 서버 시작 → 준비 완료 | 첫 요청 | 두 번째 | 세 번째 |
|---|---|---|---|---|
| warm-up 끔 (모델 미리 로드도 끔) | — | **6,476ms** | 237ms | 240ms |
| warm-up 켬 (`/health` 의 `ready: true` 후) | 3.7초 → 9.1초 | **309ms** | 246ms | 240ms |

모델 로드 0.33초 + 자체 시험 0.50초 + 무음 추론 0.05초, G2P·pitch warm-up 약 5.8초. 첫 요청 지연의 대부분은 G2P 로딩이었다.

**점수 설정 조합 B 반영 (2026-11-28)** — `GOP_SCORE_FLOOR` -5 → -10, `SENTENCE_SCORE_W_MEAN`/`W_MIN` 0.7/0.3 → 0.9/0.1,
`SUBSTITUTION_MIN_PROB_DIFF` 0.2 → 0.4 (`CEIL` 0, `INSERTION_PENALTY` 10 그대로). 같은 녹음으로 다시 계산한 문장 점수:

| | 이전 | 조합 B |
|---|---|---|
| 원어민 10개 | 68.7 ~ 100 (85 이상 6/10) | 89.0 ~ 100 (10/10) |
| 사용자 녹음 10개 (제대로 읽음) | 43.8 ~ 62.0 | 65.0 ~ 85.6 (65~85 안 9/10) |
| Think 녹음 → Sink(TH→S) | 58.9 → 54.4 | 83.5 → 72.5 (Think 단어 100 → 79, TH→S 치환 지적) |
| 다른 문장 | retry | retry |
| 맞게 읽었는데 오류 표시된 음소 (사용자 녹음) | 15 | 13 (치환 9, 탈락 4) |

녹음이 적어(원어민 1명, 오류 사례 1개) 과하게 맞춘 값일 수 있다 → 화자·문장 종류별로 더 모아 다시 정할 것.

`MockPhonemeModel` 사용 예:
```python
from app.models.factory import get_phoneme_model

# "really" 의 R 을 L 로 발음한 상황
model = get_phoneme_model("mock", phonemes=["R", "IY", "L", "IY"], substitutions={0: "L"})
log_probs = model.predict(mel)   # mel: [T, 80] → [T // 2, 40]
```
