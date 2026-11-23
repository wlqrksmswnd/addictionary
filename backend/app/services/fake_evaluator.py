"""고정 가짜 /evaluate 응답.

docs/examples/evaluate_ok.json 을 그대로 돌려준다(문서 예시 = 가짜 응답, 단일 출처).
입력 음성·문장과 무관하게 항상 같은 결과이며 meta.model_backend = "fake" 로 구분한다.
"""

from __future__ import annotations

import copy
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.schemas.evaluate import EvaluateResponse

FAKE_RESPONSE_PATH = Path(__file__).resolve().parents[2] / "docs" / "examples" / "evaluate_ok.json"


@lru_cache
def _load() -> dict[str, Any]:
    data = json.loads(FAKE_RESPONSE_PATH.read_text(encoding="utf-8"))
    EvaluateResponse.model_validate(data)  # 문서 예시가 스키마에서 벗어나면 즉시 실패
    return data


def fake_evaluate(latency_ms: float) -> EvaluateResponse:
    data = copy.deepcopy(_load())
    data["meta"] = {"model_backend": "fake", "latency_ms": round(latency_ms, 1)}
    return EvaluateResponse.model_validate(data)
