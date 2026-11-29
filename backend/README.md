# 발음 교정 서비스 백엔드

사용자 녹음을 받아 **음소 단위로 평가**하고 점수·오류 유형·한국어 교정 팁·억양 비교 결과를 JSON 으로 돌려주는 FastAPI 서버.

- 처리 흐름(발표용): [`docs/pipeline.md`](docs/pipeline.md) · API 형식(앱 팀용): [`docs/api_schema.md`](docs/api_schema.md)
- 모델 담당자용 규약: [`docs/model_contract.md`](docs/model_contract.md) · 결정이 필요한 값: [`docs/todo_user.md`](docs/todo_user.md)
- 구현 세부와 결정 기록: [`docs/design_notes.md`](docs/design_notes.md) · 작업 규칙: [`CLAUDE.md`](CLAUDE.md)

> 상태: 평가 파이프라인 전체 동작. 음소 모델은 기본이 **mock**(가짜 모델)이며, 학습 팀 체크포인트(`custom`)는 받으면 설정만으로 교체한다.

---

## 1. 빠른 시작 (Docker, 한 줄)

> 앱과 함께 띄우려면 저장소 최상위에서 `npm run dev` (최상위 `.env` 하나로 백엔드·앱 설정, [docs/run-and-build.md](../docs/run-and-build.md)). 아래는 백엔드만 따로 띄울 때.

필요한 것: [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Compose 포함). `backend/` 폴더에서:

```bash
cp .env.example .env && docker compose up --build -d          # Git Bash / macOS / Linux
```
```powershell
copy .env.example .env; docker compose up --build -d          # Windows PowerShell
```

- API 서버(8000)와 MySQL(3307)이 뜨고, 시작할 때 DB 마이그레이션이 자동으로 적용된다.
- 처음 빌드는 PyTorch·FFmpeg 등을 받느라 **수 분** 걸린다.
- 확인: `curl localhost:8000/health` → `{"status":"ok","version":"0.13.0","model_backend":"mock",...}` · 브라우저 `http://localhost:8000/docs`

**시연 스크립트** (정상 발음 / TH→S 오류 / 다른 문장, 3가지를 호출해 요약):

```bash
docker compose exec api python -m scripts.demo
```

끝에 `[OK ]` 세 줄이 나오면 정상이다. 서버는 시작할 때 발음 사전(G2P)·억양(pitch) 첫 로딩을 백그라운드로 미리 한다
(약 15초, `/health` 의 `warmup_status` 가 `loading` → `ready`). public·custom 모델은 시작할 때 로드하고 짧은 무음으로
한 번 추론해 둔다. 모두 끝나면 `/health` 의 **`ready` 가 `true`**. 그 전에 온 요청도 처리되지만 느릴 수 있다.

- `.env` 의 비밀번호(`MYSQL_PASSWORD` 등)는 시연용 기본값이다. 운영에서는 바꾼다.
- 코드를 바꾼 뒤에는 **반드시 `--build`** 를 붙여 다시 띄운다. 빼면 예전 이미지(예전 코드)로 뜬다.
- 종료: `docker compose down` (DB 데이터는 볼륨에 남는다. 지우려면 `docker compose down -v`)

## 2. 로컬 설치 (개발용)

필요한 것: Python 3.10 이상, **FFmpeg**(`ffmpeg`, `ffprobe` 가 PATH 에 있어야 함).

```bash
# FFmpeg — Windows: winget install Gyan.FFmpeg / macOS: brew install ffmpeg / Ubuntu: sudo apt install ffmpeg
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install torch==2.11.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cpu
pip install -e ".[dev]"
cp .env.example .env               # 기본: SQLite(dev.db), mock 모델
alembic upgrade head               # DB 테이블 생성 (코드 업데이트 후에도 실행)
uvicorn app.main:app --reload      # http://localhost:8000/docs
python -m scripts.demo             # 다른 터미널에서 시연
```

- torch 는 **2.11.0 고정** (torchaudio 2.11 이 마지막 릴리스라 같은 버전끼리만 동작).
- Docker 가 8000 번을 쓰고 있으면 로컬 서버가 뜨지 않는다 → `docker compose stop api` 하거나
  `uvicorn app.main:app --port 8001` + `python -m scripts.demo --base-url http://localhost:8001`.
- 공개 음소 모델(`MODEL_BACKEND=public`)까지 쓰려면 `pip install -e ".[public]"`.

## 3. 환경 변수 (`.env`)

전체 목록과 설명은 [`.env.example`](.env.example) · [`app/core/config.py`](app/core/config.py). 비밀값(API 키, JWT 시크릿, 클라이언트 ID)은 **`.env` 에만** 넣고 커밋하지 않는다(`.gitignore`).

| 변수 | 기본값 | 설명 |
|---|---|---|
| `MODEL_BACKEND` | `mock` | 음소 모델: `mock` / `public` / `custom` (4절) |
| `DATABASE_URL` | `sqlite:///./dev.db` | 로컬 DB. Docker 는 compose 가 MySQL 주소로 덮어쓴다 |
| `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD` | `change-me…` | Docker MySQL 비밀번호 (필수) |
| `MYSQL_PORT`, `API_PORT` | `3307`, `8000` | Docker 가 호스트에 여는 포트 |
| `GOOGLE_TTS_API_KEY` | (빈 값) | Google Cloud TTS 키. 없으면 TTS 기준 억양·`/tts`·사전 음성 대체가 꺼진다 (평가 자체는 동작) |
| `TTS_VOICE_MALE`, `TTS_VOICE_FEMALE` | (빈 값) | TTS 목소리 이름. `python -m scripts.list_voices` 로 확인. 비우면 성별만 지정 |
| `GOOGLE_CLIENT_IDS` | `[]` | 구글 로그인 클라이언트 ID 목록(JSON). 없으면 로그인 503 |
| `JWT_SECRET` | (빈 값) | 자체 토큰 서명 키 32자 이상: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `MODEL_CHECKPOINT_PATH`, `CUSTOM_MODEL_CLASS` | (빈 값) | `custom` 모델 체크포인트 (4절) |
| `CUSTOM_MODEL_INPUT` | `auto` | `custom` 모델 입력: `auto`(체크포인트 옆 `export_info.json` 으로 판별) / `mel` / `waveform` (4절) |
| `WARMUP_ON_STARTUP` | `true` | 서버 시작 시 G2P·pitch 첫 로딩을 백그라운드로 미리 (`/health` 의 `warmup_status`) |
| `CORS_ORIGINS` | `["*"]` | 허용 origin. 운영에서는 좁힌다 |
| 판정 기준값 (`GOP_SCORE_*`, `MIN_ALIGN_CONFIDENCE` 등) | 임시값 | 근거가 아직 없는 값 → [`docs/todo_user.md`](docs/todo_user.md) |

## 4. 모델 교체 (`MODEL_BACKEND`)

서비스 코드는 `app.models.factory.get_phoneme_model()` 로만 모델을 얻는다. `.env` 를 바꾸고 서버를 다시 띄우면 된다
(Docker: `docker compose up -d --force-recreate api`). 확인: `/health` 의 `model_backend`, `model_status`, `warmup_status`, `ready`.

| 값 | 설명 | 설정 |
|---|---|---|
| `mock` (기본) | 정답 음소열을 그대로 '들은 것'으로 내는 가짜 모델. 시연·개발용 (8절 개발용 입력으로 오류를 흉내) | — |
| `custom` | 학습 팀 체크포인트 ([규약](docs/model_contract.md)). TorchScript(권장) 또는 state_dict + 클래스. 입력은 멜 또는 **원본 파형**(학습 팀 wav2vec2 내보내기) | `MODEL_CHECKPOINT_PATH`, (`CUSTOM_MODEL_CLASS`, `CUSTOM_MODEL_KWARGS`, `CUSTOM_MODEL_INPUT`), `MODEL_DEVICE=auto` |
| `public` | Hugging Face 공개 wav2vec2 음소 모델(약 1.3GB). **파이프라인 동작 확인용, 최종 제출용 아님** | `pip install -e ".[public]"`, `PUBLIC_MODEL_NAME` |

- public·custom 은 서버 시작 시 한 번 로드해 재사용한다. 로드에 실패해도 서버는 뜨고 `/health` 의 `model_status` 가 `"error"`,
  `/evaluate` 는 503 이며 원인(예: `체크포인트 파일이 없습니다: …`)은 서버 로그에 남는다.
- 학습 팀 내보내기(`phoneme_model.pt` + `export_info.json` + `vocab.json`)는 **폴더째** 두고 `MODEL_CHECKPOINT_PATH` 로
  `phoneme_model.pt` 를 가리킨다. `export_info.json` 의 입력 종류(waveform)·음소 순서·`mel_center` 를 읽어 검사한다.

**학습 모델 파일 두는 곳** — 모델 파일은 **`backend/checkpoints/` 에 두고 git 에는 올리지 않는다** (`.gitignore`·`.dockerignore`
에서 제외, 파일은 팀 공유 드라이브 등으로 전달).

```
backend/checkpoints/
├─ phoneme_model.pt      모델 본체 (TorchScript)
├─ vocab.json            음소 순서 (규약과 다르면 로드 실패)
├─ export_info.json      입력 종류(waveform)·mel_center 등
└─ verify_report.json    학습 쪽 규약 검사 결과
```

`.env`:
```
MODEL_BACKEND=custom
MODEL_CHECKPOINT_PATH=checkpoints/phoneme_model.pt
```
- 로컬(uvicorn): 위 설정만으로 `backend/checkpoints/` 를 읽는다.
- Docker: `docker-compose.yml` 이 `./checkpoints` 를 컨테이너의 `/app/checkpoints` 에 읽기 전용으로 연결한다 (이미지에는 넣지
  않음). 설정을 바꾼 뒤 `docker compose up -d --force-recreate api`, `/health` 의 `model_status` 가 `"ready"` 면 성공.
- 모델 점검 리포트: `python -m scripts.check_model --backend public` → `configs/thresholds_report.md`.
- 상세: [`docs/design_notes.md`](docs/design_notes.md) '모델 어댑터 상세'.

## 5. 주요 API 사용 예시 (curl)

Git Bash·macOS·Linux 기준. **Windows PowerShell 에서는 `curl` 대신 `curl.exe`** 를 쓴다. JSON 본문(`-d '{...}'`)은
PowerShell·cmd 에서 따옴표가 깨지므로 `Invoke-RestMethod` 등을 쓴다
([터미널별 예시](docs/design_notes.md#명령어-예시-터미널별-json-따옴표-주의)). `-F`(폼) 요청은 `curl.exe` 에서도 그대로 된다.

```bash
# 상태 확인
curl localhost:8000/health

# 발음 평가 — 녹음(wav/m4a/webm/mp3) + 목표 문장
curl -F "audio=@data/samples/demo_voiced.wav" -F "text=I think so." localhost:8000/evaluate

# 원어민 기준 음성으로 억양까지 비교 (없으면 같은 문장의 TTS 음성과 비교 — TTS 키 필요)
curl -F "audio=@my.wav" -F "text=I think so." -F "reference_audio=@native.wav" localhost:8000/evaluate

# 단어 뜻·발음기호·예시 음성 (사전에 음성이 없으면 TTS 로 대체)
curl localhost:8000/words/hello

# 문장 → 음성 파일 URL (GOOGLE_TTS_API_KEY 필요)
curl -X POST localhost:8000/tts -H "Content-Type: application/json" -d '{"text": "How are you?", "voice": "female"}'

# 구글 로그인 → 자체 토큰 (GOOGLE_CLIENT_IDS, JWT_SECRET 필요)
curl -X POST localhost:8000/auth/login -H "Content-Type: application/json" \
     -d '{"provider": "google", "id_token": "<구글 ID 토큰>"}'

# 로그인 후 (TOKEN = 위 응답의 access_token)
curl -H "Authorization: Bearer $TOKEN" -F "audio=@my.wav" -F "text=I think so." localhost:8000/evaluate  # 기록 저장
curl -H "Authorization: Bearer $TOKEN" "localhost:8000/me/history?limit=5"
curl -H "Authorization: Bearer $TOKEN" localhost:8000/me/weak-phonemes
curl -H "Authorization: Bearer $TOKEN" -X POST localhost:8000/me/sentences \
     -H "Content-Type: application/json" -d '{"text": "Thank you very much."}'
curl -H "Authorization: Bearer $TOKEN" localhost:8000/me/sentences
curl -H "Authorization: Bearer $TOKEN" -X DELETE localhost:8000/me   # 회원 탈퇴 (문장·기록 모두 삭제, 되돌릴 수 없음)
```

응답 형식과 에러 코드는 [`docs/api_schema.md`](docs/api_schema.md). 브라우저에서 바로 호출해 보려면 `http://localhost:8000/docs`.

## 6. 테스트와 린트

```bash
pytest            # 외부 API·큰 모델은 모킹 → 네트워크 없이 동작 (FFmpeg 는 필요)
ruff check .      # 규칙은 pyproject.toml [tool.ruff]
```

- `tests/test_api_doc_sync.py` 가 `docs/api_schema.md` 의 필드 표·에러 코드를 실제 스키마·응답과 대조한다. 스키마를 바꾸면 문서도 고쳐야 통과한다.
- `tests/test_todo_user_sync.py` 가 코드의 `TODO(USER)` 설정값이 `docs/todo_user.md` 에 빠짐없이 있는지 확인한다.
- 테스트는 개발자 `.env` 를 읽지 않는다 (`tests/conftest.py`).

## 7. DB 마이그레이션

```bash
alembic current                               # 지금 버전
alembic upgrade head                          # 최신으로 (Docker 는 시작 시 자동)
alembic revision --autogenerate -m "설명"      # app/db/models.py 수정 후. 생성된 파일을 반드시 검토
```
`DATABASE_URL` 만 바꾸면 SQLite ↔ MySQL 전환된다. `tests/test_db.py` 가 모델과 마이그레이션의 불일치를 잡는다.

## 8. 개발: mock 모델 전용 입력 (앱 팀 문서에는 없음)

mock 모델은 소리를 알아듣지 못하고, 생성할 때 받은 음소열을 '들은 것'으로 내놓는다. 기본은 **목표 문장을 정확히 읽은 것**으로 가정하므로, 다른 상황(오류·다른 문장)을 만들려면 아래 입력을 쓴다. `scripts/demo.py` 도 이 입력으로 시연한다.

| 입력 | 전달 방식 | 값 | 효과 |
|---|---|---|---|
| `mock_transcript` | `/evaluate` 요청의 **multipart 폼 필드** (설정 파일 아님) | 문장 | mock 이 들었다고 가정할 문장. 목표 문장과 다르면 `retry`(`text_mismatch`) |
| `mock_substitutions` | 〃 | `정답:들린` 쉼표 구분, 예 `TH:S,R:L` | 발음 오류 흉내 (문장에 없는 음소는 무시). 형식이 틀리면 400 `invalid_request` |

```bash
curl -F "audio=@rec.wav" -F "text=I think so." -F "mock_substitutions=TH:S" localhost:8000/evaluate        # TH→S 치환
curl -F "audio=@rec.wav" -F "text=Walk down the street." -F "mock_transcript=Blue whales eat krill daily." localhost:8000/evaluate  # retry
curl -F "audio=@rec.wav" -F "text=Sit down." -F "mock_transcript=Sit uh down uh" localhost:8000/evaluate  # 단어마다 모음 삽입
```

- **`MODEL_BACKEND=mock`일 때만** 쓰인다. 그 밖의 백엔드(public/custom)에서는 **무시**한다 — 형식 검사도 하지 않고 평가를 정상 진행하며, 서버 로그에 경고(`개발용 입력 … 무시`)만 남긴다. 실수로 보내도 실제 평가가 막히지 않게 하려는 선택이다.
- 앱 팀용 문서(`docs/api_schema.md`, Swagger `/docs`)에는 노출하지 않는다. FastAPI는 multipart 폼 필드의 `include_in_schema=False`를 반영하지 않으므로, 엔드포인트 인자로 선언하지 않고 이미 파싱된 요청 폼에서 직접 읽는다(`app/api/evaluate.py` `_dev_inputs`). 그래서 Swagger 화면에서는 입력할 수 없고 curl 등으로 보낸다.
- 테스트: `tests/test_pipeline.py`의 `test_dev_inputs_*`.

## 9. 구조

```
app/
  api/        라우터: /health /evaluate /words /tts /audio/tts /auth /me · deps.py(인증) · errors.py({code, message})
  core/       constants.py(고정 규약) config.py(설정) errors.py timing.py(단계별 시간) logging.py
  models/     base.py(인터페이스) mock.py custom.py public.py validation.py(모델 규약 검사)
              calibrator_formula.py(점수 보정) factory.py
  schemas/    응답 pydantic 모델 (evaluate, words, account, error)
  services/   audio.py(FFmpeg·VAD) features.py(로그 멜) g2p.py alignment.py(CTC 정렬) gop.py validity.py(재녹음)
              errors.py(오류 유형·교정 문구) scoring.py pitch.py intonation.py pipeline.py(/evaluate 전체)
              dictionary.py tts.py reference_audio.py auth.py account.py storage.py http.py grouping.py
  db/         SQLAlchemy 모델(users, sentences, evaluations, word_entries, tts_usage), 세션
migrations/   Alembic
configs/      thresholds.yaml(미정 기준값), thresholds_report.md(모델 점검 리포트)
data/         confusions.json(혼동 후보) corrections.json(교정 문구) phoneme_map_public.json samples/
docs/         api_schema.md pipeline.md model_contract.md design_notes.md todo_user.md examples/
scripts/      demo.py check_model.py make_samples_sapi.py list_voices.py demo_alignment.py bench_dtw.py
tests/
```
