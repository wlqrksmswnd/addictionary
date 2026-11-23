# 발음 교정 서비스 백엔드

사용자 녹음을 받아 음소 단위로 평가하고, 점수·오류·교정 팁·억양 비교 결과를 JSON으로 돌려주는 FastAPI 서버.
작업 규칙과 고정 규약은 [`CLAUDE.md`](CLAUDE.md), 응답 형식은 [`docs/api_schema.md`](docs/api_schema.md) 참고.

> 상태: 단계 0 (프로젝트 골격). 음소 인식 모델은 `mock`만 동작하고 `/evaluate`는 아직 없다.

## 구조

```
app/
  api/        라우터 (/health)
  core/       constants.py(고정 규약: 음소 집합, 오디오·멜 상수), config.py(환경 설정)
  models/     base.py(PhonemeModel, ScoreCalibrator 인터페이스), mock.py, factory.py
  schemas/    evaluate.py(/evaluate 응답 pydantic 모델)
  services/   처리 파이프라인 (예정)
  db/         SQLAlchemy (예정)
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

## 실행

```bash
uvicorn app.main:app --reload
# http://127.0.0.1:8000/health , http://127.0.0.1:8000/docs
```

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
