import math

import pytest
import torch

from app.core.config import get_settings
from app.core.constants import BLANK_INDEX, NUM_PHONEMES, PHONEME_TO_INDEX
from app.models.mock import MockPhonemeModel
from app.services.alignment import PhonemeSegment, forced_align
from app.services.gop import aggregate_word_score, compute_gops, gop_to_score, phoneme_gop


def seg(phoneme, start, end):
    return PhonemeSegment(index=0, phoneme_id=PHONEME_TO_INDEX[phoneme], start_frame=start, end_frame=end,
                          mean_log_prob=0.0, span_start=start, span_end=end)


@pytest.mark.parametrize(
    "gop, expected",
    [(0.0, 100.0), (-5.0, 0.0), (-2.5, 50.0), (-10.0, 0.0), (-1.0, 80.0)],
)
def test_gop_to_score_linear(gop, expected):
    assert gop_to_score(gop, floor=-5.0, ceil=0.0) == pytest.approx(expected)


def test_gop_to_score_rejects_bad_range():
    with pytest.raises(ValueError):
        gop_to_score(-1.0, floor=0.0, ceil=-5.0)


def test_gop_is_target_minus_best():
    probs = torch.full((2, NUM_PHONEMES), 0.01)
    s, z = PHONEME_TO_INDEX["S"], PHONEME_TO_INDEX["Z"]
    probs[0, s], probs[0, z] = 0.2, 0.5  # 다른 음소가 우세
    probs[1, s] = 0.6  # 정답이 최대
    lp = probs.log()
    gop, target_mean, best_mean = phoneme_gop(lp, seg("S", 0, 2))
    assert target_mean == pytest.approx((math.log(0.2) + math.log(0.6)) / 2)
    assert best_mean == pytest.approx((math.log(0.5) + math.log(0.6)) / 2)
    # 첫 프레임 차이 log(0.2/0.5), 두 번째 프레임 차이 0 의 평균
    assert gop == pytest.approx(math.log(0.2 / 0.5) / 2)
    assert gop == pytest.approx(target_mean - best_mean)


def test_blank_excluded_from_best_by_default():
    probs = torch.full((1, NUM_PHONEMES), 0.005)
    probs[0, BLANK_INDEX] = 0.7
    probs[0, PHONEME_TO_INDEX["S"]] = 0.2
    lp = probs.log()
    assert phoneme_gop(lp, seg("S", 0, 1))[0] == 0.0  # 음소 중에서는 S 가 최대
    assert phoneme_gop(lp, seg("S", 0, 1), exclude_blank=False)[0] == pytest.approx(math.log(0.2 / 0.7))


def test_compute_gops_on_mock(monkeypatch):
    phonemes = ["TH", "IH", "NG", "K"]
    lp = MockPhonemeModel(phonemes, substitutions={0: "S"}).predict(torch.zeros(80, 80))
    gops = compute_gops(lp, forced_align(lp, [PHONEME_TO_INDEX[p] for p in phonemes]))
    assert gops[0].gop == pytest.approx(math.log((0.1 / 39) / 0.9))  # 약 -5.86
    s = get_settings()
    assert gops[0].score == pytest.approx(gop_to_score(gops[0].gop, s.GOP_SCORE_FLOOR, s.GOP_SCORE_CEIL))
    assert gops[0].score < s.LOW_SCORE_TIP_THRESHOLD  # 기본 FLOOR -10 에서 약 41점
    assert [g.gop for g in gops[1:]] == [0.0, 0.0, 0.0]
    assert [g.score for g in gops[1:]] == [100.0, 100.0, 100.0]


def test_score_range_from_settings(monkeypatch):
    monkeypatch.setenv("GOP_SCORE_FLOOR", "-10")
    get_settings.cache_clear()
    lp = MockPhonemeModel(["S"], substitutions={0: "Z"}).predict(torch.zeros(20, 80))
    gop = compute_gops(lp, forced_align(lp, [PHONEME_TO_INDEX["S"]]))[0]
    assert gop.score == pytest.approx((gop.gop + 10) / 10 * 100)


def test_aggregate_word_score():
    assert aggregate_word_score([100, 50, 90], "mean") == pytest.approx(80)
    assert aggregate_word_score([100, 50, 90], "min") == 50
    with pytest.raises(ValueError):
        aggregate_word_score([], "mean")
    with pytest.raises(ValueError):
        aggregate_word_score([1], "max")
