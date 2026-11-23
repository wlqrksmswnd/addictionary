# 발음 교정 서비스 백엔드

사용자 녹음을 받아 음소 단위로 평가하고, 점수·오류·교정 팁·억양 비교 결과를 JSON으로 돌려주는 FastAPI 서버.
작업 규칙과 고정 규약은 [`CLAUDE.md`](CLAUDE.md), 응답 형식은 [`docs/api_schema.md`](docs/api_schema.md) 참고.

> 상태: 단계 1. `POST /evaluate`는 **고정 가짜 응답**(`meta.model_backend = "fake"`)을 반환한다. DB 스키마·마이그레이션 준비 완료.

## 구조

```
app/
  api/        라우터 (/health, /evaluate), errors.py(에러 → {code, message})
  core/       constants.py(고정 규약), config.py(환경 설정), errors.py(ApiError)
  models/     base.py(PhonemeModel, ScoreCalibrator 인터페이스), mock.py, factory.py
  schemas/    evaluate.py(/evaluate 응답 pydantic 모델)
  services/   storage.py(업로드 비동기 저장·요청별 임시 디렉터리), fake_evaluator.py
  db/         SQLAlchemy 모델(users, sentences, evaluations), 세션
migrations/   Alembic 마이그레이션
configs/      thresholds.yaml (판정 기준값, 미정 값은 null)
data/         corrections.json(교정 팁 초안), samples/(샘플 음성)
docs/         api_schema.md, examples/(응답 예시 JSON)
tests/
```

## 설치

Python 3.10 이상.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu   # CPU 전용 torch (용량 절약)
pip install -e ".[dev]"
cp .env.example .env
```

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
