import pytest
import torch

from app.core.config import get_settings
from app.core.constants import PHONEME_TO_INDEX
from app.models.mock import MockPhonemeModel
from app.services.alignment import forced_align
from app.services.validity import ValidityResult, check_alignment, check_duration


@pytest.mark.parametrize(
    "speech_sec, n, reason",
    [
        (1.0, 10, None),  # 0.1 초/음소: 보통 속도
        (0.2, 10, "too_short"),  # 0.02: 문장을 다 읽지 않음
        (6.0, 10, "too_slow"),  # 0.6
    ],
)
def test_check_duration(speech_sec, n, reason):
    got, ratio = check_duration(speech_sec, n)
    assert got == reason
    assert ratio == pytest.approx(speech_sec / n)


def test_check_duration_thresholds_from_settings(monkeypatch):
    monkeypatch.setenv("MAX_SEC_PER_PHONEME", "0.05")
    get_settings.cache_clear()
    assert check_duration(1.0, 10)[0] == "too_slow"


def test_check_duration_rejects_zero_phonemes():
    with pytest.raises(ValueError):
        check_duration(1.0, 0)


def _align(model_phonemes, target_phonemes):
    lp = MockPhonemeModel(model_phonemes).predict(torch.zeros(80, 80))
    return forced_align(lp, [PHONEME_TO_INDEX[p] for p in target_phonemes])


def test_check_alignment_ok_for_matching_input():
    reason, conf = check_alignment(_align(["TH", "IH", "NG", "K"], ["TH", "IH", "NG", "K"]))
    assert reason is None and conf > -0.2


def test_check_alignment_mismatch():
    reason, conf = check_alignment(_align(["B", "L", "UW"], ["TH", "IH", "NG", "K"]))
    assert reason == "text_mismatch" and conf < -3


def test_validity_status():
    assert ValidityResult(None).status == "ok"
    assert ValidityResult("too_slow").status == "retry"
