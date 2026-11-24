# 발음 교정 서비스 백엔드

사용자 녹음을 받아 음소 단위로 평가하고, 점수·오류·교정 팁·억양 비교 결과를 JSON으로 돌려주는 FastAPI 서버.
작업 규칙과 고정 규약은 [`CLAUDE.md`](CLAUDE.md), 응답 형식은 [`docs/api_schema.md`](docs/api_schema.md) 참고.
결정이 필요한 값·임시값 목록은 [`docs/todo_user.md`](docs/todo_user.md).

> 상태: 단계 4. 음성 전처리·로그 멜·G2P·강제 정렬·GOP·재녹음 판정·오류 유형 판별 구현 완료(아직 `/evaluate`에 연결 전). `POST /evaluate`는 **고정 가짜 응답**(`meta.model_backend = "fake"`)을 반환한다.

## 구조

```
app/
  api/        라우터 (/health, /evaluate), errors.py(에러 → {code, message})
  core/       constants.py(고정 규약), config.py(환경 설정), errors.py(ApiError)
  models/     base.py(PhonemeModel, ScoreCalibrator 인터페이스), mock.py, factory.py
  schemas/    evaluate.py(/evaluate 응답 pydantic 모델)
  services/   audio.py(FFmpeg 변환·VAD·길이 검증), features.py(로그 멜), g2p.py, grouping.py,
              alignment.py(CTC 강제 정렬), gop.py, validity.py(재녹음 판정), errors.py(오류 유형·교정 문구),
              scoring.py(words[] 조립),
              storage.py(업로드 비동기 저장·요청별 임시 디렉터리), fake_evaluator.py
  db/         SQLAlchemy 모델(users, sentences, evaluations), 세션
migrations/   Alembic 마이그레이션
configs/      thresholds.yaml (판정 기준값, 미정 값은 null)
data/         confusions.json(혼동 후보), corrections.json(교정 문구 초안), samples/(샘플 음성)
docs/         api_schema.md, examples/(응답 예시 JSON)
scripts/      demo_alignment.py(Mock 정렬·GOP 출력)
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
