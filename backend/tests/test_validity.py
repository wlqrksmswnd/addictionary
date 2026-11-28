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


# ---------------------------------------------------------------------------
# 정렬 신뢰도 기준: 실제 모델은 MIN_ALIGN_CONFIDENCE, mock 은 MOCK_MIN_ALIGN_CONFIDENCE
# ---------------------------------------------------------------------------
class _Aligned:
    def __init__(self, confidence: float) -> None:
        self.confidence = confidence


@pytest.mark.parametrize("backend, expected", [("mock", -3.0), ("custom", -0.85), ("public", -0.85)])
def test_min_align_confidence_per_backend(monkeypatch, backend, expected):
    from app.services.validity import min_align_confidence

    monkeypatch.setenv("MODEL_BACKEND", backend)
    get_settings.cache_clear()
    assert min_align_confidence() == expected


@pytest.mark.parametrize("backend, conf, reason", [
    ("custom", -0.22, None),             # 사용자 녹음: 맞게 읽음
    ("custom", -0.41, None),             # TH→S 오류 (재녹음이 아니라 오류 판정으로 가야 함)
    ("custom", -1.03, "text_mismatch"),  # 다른 문장
    ("mock", -0.94, None),               # mock 오류 흉내(TH:S) — mock 기준(-3.0)에선 통과
    ("mock", -5.0, "text_mismatch"),
])
def test_check_alignment_uses_backend_threshold(monkeypatch, backend, conf, reason):
    monkeypatch.setenv("MODEL_BACKEND", backend)
    get_settings.cache_clear()
    assert check_alignment(_Aligned(conf)) == (reason, conf)
