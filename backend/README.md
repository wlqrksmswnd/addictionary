# 발음 교정 서비스 백엔드

사용자 녹음을 받아 음소 단위로 평가하고, 점수·오류·교정 팁·억양 비교 결과를 JSON으로 돌려주는 FastAPI 서버.
작업 규칙과 고정 규약은 [`CLAUDE.md`](CLAUDE.md), 응답 형식은 [`docs/api_schema.md`](docs/api_schema.md) 참고.

> 상태: 단계 2. 음성 전처리·로그 멜·G2P 구현 완료(아직 `/evaluate`에 연결 전). `POST /evaluate`는 **고정 가짜 응답**(`meta.model_backend = "fake"`)을 반환한다.

## 구조

```
app/
  api/        라우터 (/health, /evaluate), errors.py(에러 → {code, message})
  core/       constants.py(고정 규약), config.py(환경 설정), errors.py(ApiError)
  models/     base.py(PhonemeModel, ScoreCalibrator 인터페이스), mock.py, factory.py
  schemas/    evaluate.py(/evaluate 응답 pydantic 모델)
  services/   audio.py(FFmpeg 변환·VAD·길이 검증), features.py(로그 멜), g2p.py, grouping.py,
              storage.py(업로드 비동기 저장·요청별 임시 디렉터리), fake_evaluator.py
  db/         SQLAlchemy 모델(users, sentences, evaluations), 세션
migrations/   Alembic 마이그레이션
configs/      thresholds.yaml (판정 기준값, 미정 값은 null)
data/         corrections.json(교정 팁 초안), samples/(샘플 음성)
docs/         api_schema.md, examples/(응답 예시 JSON)
tests/
```

## 설치

Python 3.10 이상, **FFmpeg**(`ffmpeg`, `ffprobe`가 PATH에 있어야 함).

```bash
# FFmpeg — Windows: winget install Gyan.FFmpeg / macOS: brew install ffmpeg / Ubuntu: apt install ffmpeg
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install torch==2.11.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cpu   # CPU 전용
pip install -e ".[dev]"
cp .env.example .env
```

- **torch 2.11.0 고정**: torchaudio는 2.11이 마지막 릴리스이고 torch와 같은 버전끼리만 동작한다. 학습 팀(Colab)의 torch 버전과 다르면 체크포인트 호환을 확인할 것.
- NLTK 데이터(cmudict, 품사 태거)는 G2P를 처음 쓸 때 자동 다운로드된다. 네트워크가 막힌 환경이면 미리 받아 둔다:
  `python -m nltk.downloader cmudict averaged_perceptron_tagger averaged_perceptron_tagger_eng`
  (Docker 이미지는 빌드 시 포함)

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

## 실행 (로컬, SQLite)

```bash
alembic upgrade head              # DATABASE_URL 기본값 sqlite:///./dev.db
uvicorn app.main:app --reload
# Swagger: http://127.0.0.1:8000/docs
curl -F "audio=@data/samples/tone_440hz_1s.wav" -F "text=I really like it." http://127.0.0.1:8000/evaluate
```

## 실행 (Docker: api + MySQL)

```bash
cp .env.example .env              # MYSQL_PASSWORD, MYSQL_ROOT_PASSWORD 변경
docker compose up --build         # 시작 시 alembic upgrade head 자동 실행
# http://127.0.0.1:8000/docs
```

## DB 마이그레이션

```bash
# app/db/models.py 수정 후
alembic revision --autogenerate -m "설명"   # 생성된 파일을 반드시 검토
alembic upgrade head
```
`DATABASE_URL`만 바꾸면 SQLite ↔ MySQL 전환된다. `tests/test_db.py`가 모델과 마이그레이션의 불일치를 잡는다.

## 테스트

```bash
pytest
```

## 모델 교체

`.env`의 `MODEL_BACKEND`로 선택한다. 서비스 코드는 `app.models.factory.get_phoneme_model()`로만 모델을 얻는다.

| 값 | 설명 |
|---|---|
| `mock` | 정답 음소열을 균등 구간으로 깔아 주는 가짜 모델. 오류 주입 가능 |
| `public` | 공개 사전학습 모델 어댑터 (미구현) |
| `custom` | 팀 학습 모델 어댑터 (미구현) |

```python
from app.models.factory import get_phoneme_model

# "really" 의 R 을 L 로 발음한 상황
model = get_phoneme_model("mock", phonemes=["R", "IY", "L", "IY"], substitutions={0: "L"})
log_probs = model.predict(mel)   # mel: [T, 80] → [T // 2, 40]
```
