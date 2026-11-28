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


def test_game_speak_example_validates():
    from app.schemas.game import GameSpeakResponse

    GameSpeakResponse.model_validate_json((EXAMPLES / "game_speak_ok.json").read_text(encoding="utf-8"))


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


def test_fake_example_follows_scoring_and_tip_rules():
    """가짜 응답 예시가 현재 점수 규칙(삽입 감점)과 교정 문구 표를 따르는지 (규칙이 바뀌면 예시도 갱신)."""
    from app.core.config import get_settings
    from app.services.errors import load_corrections

    s, c = get_settings(), load_corrections()
    data = json.loads((EXAMPLES / "evaluate_ok.json").read_text(encoding="utf-8"))
    for w in data["words"]:
        scored = [p["score"] for p in w["phonemes"] if p["error_type"] != "insertion"]
        n_ins = len(w["phonemes"]) - len(scored)
        expected = max(0.0, sum(scored) / len(scored) - s.INSERTION_PENALTY * n_ins)
        assert w["score"] == pytest.approx(expected, abs=0.05), w["word"]
        assert w["error_prob"] == pytest.approx(1 - expected / 100, abs=0.001), w["word"]
        if n_ins:
            assert w["score"] < 100 and w["error_prob"] > 0
        for p in w["phonemes"]:
            if p["error_type"] is None and p["score"] >= s.LOW_SCORE_TIP_THRESHOLD:
                assert p["tip"] is None
            elif p["error_type"] is None:
                assert p["tip"] == c.low_score_tip(p["expected"])
            elif p["tip"] is not None:
                assert p["tip"] in {
                    c.tip(p["error_type"], p["expected"], p["heard"], word_final=True),
                    c.tip(p["error_type"], p["expected"], p["heard"], word_final=False),
                }


def test_words_and_tts_examples_validate():
    from app.schemas.words import TtsResponse, WordResponse

    WordResponse.model_validate_json((EXAMPLES / "word_hello.json").read_text(encoding="utf-8"))
    TtsResponse.model_validate_json((EXAMPLES / "tts_response.json").read_text(encoding="utf-8"))


def test_auth_and_me_examples_validate():
    from app.schemas.account import LoginResponse, WeakPhonemesOut

    LoginResponse.model_validate_json((EXAMPLES / "login_response.json").read_text(encoding="utf-8"))
    WeakPhonemesOut.model_validate_json((EXAMPLES / "weak_phonemes.json").read_text(encoding="utf-8"))
