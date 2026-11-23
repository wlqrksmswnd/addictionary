"""docs/examples/ 의 예시 JSON 이 서버 스키마와 일치하는지 확인한다."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.constants import ARPABET_PHONEMES
from app.schemas.evaluate import EvaluateResponse

EXAMPLES = Path(__file__).resolve().parents[1] / "docs" / "examples"


@pytest.mark.parametrize("name", ["evaluate_ok.json", "evaluate_retry.json"])
def test_examples_validate(name):
    EvaluateResponse.model_validate_json((EXAMPLES / name).read_text(encoding="utf-8"))


def test_example_phonemes_are_valid():
    data = json.loads((EXAMPLES / "evaluate_ok.json").read_text(encoding="utf-8"))
    for w in data["words"]:
        for p in w["phonemes"]:
            for key in ("expected", "heard"):
                assert p[key] is None or p[key] in ARPABET_PHONEMES


def test_retry_must_not_have_results():
    data = json.loads((EXAMPLES / "evaluate_ok.json").read_text(encoding="utf-8"))
    data["status"] = "retry"
    data["retry_reason"] = "too_short"
    with pytest.raises(ValidationError):
        EvaluateResponse.model_validate(data)


def test_inconsistent_error_type_rejected():
    data = json.loads((EXAMPLES / "evaluate_ok.json").read_text(encoding="utf-8"))
    data["words"][1]["phonemes"][0]["error_type"] = None  # R→L 인데 정상 처리
    with pytest.raises(ValidationError):
        EvaluateResponse.model_validate(data)


def test_error_example_validates():
    from app.schemas.error import ErrorResponse

    ErrorResponse.model_validate_json((EXAMPLES / "error_missing_audio.json").read_text(encoding="utf-8"))
