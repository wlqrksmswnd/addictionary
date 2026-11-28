import itertools
import math

import pytest
import torch

import app.services.alignment as alignment_mod
from app.core.config import get_settings
from app.core.constants import BLANK_INDEX, NUM_PHONEMES, PHONEME_TO_INDEX
from app.models.mock import MockPhonemeModel
from app.services.alignment import AlignmentError, forced_align, frames_to_sec, min_frames_required

BACKENDS = ["viterbi", "torchaudio"]


def ids(*phonemes):
    return [PHONEME_TO_INDEX[p] for p in phonemes]


def peaky(n_frames, spikes, p=0.9):
    """실제 CTC 모델처럼 대부분 blank, spikes={frame: phoneme} 에서만 음소가 우세한 로그확률."""
    probs = torch.full((n_frames, NUM_PHONEMES), (1 - p) / (NUM_PHONEMES - 1))
    probs[:, BLANK_INDEX] = p
    for t, ph in spikes.items():
        probs[t, BLANK_INDEX] = (1 - p) / (NUM_PHONEMES - 1)
        probs[t, PHONEME_TO_INDEX[ph]] = p
    return probs.log()


def assert_ordered(segments, n_frames):
    for a in segments:
        assert 0 <= a.start_frame < a.end_frame <= n_frames
        assert a.span_start <= a.start_frame and a.end_frame <= a.span_end
    for a, b in itertools.pairwise(segments):
        assert a.end_frame <= b.start_frame  # 겹치지 않고 순서대로
        assert a.span_end == b.span_start  # 표시용 구간은 빈틈없이 이어진다


def test_frames_to_sec():
    assert frames_to_sec(0) == 0.0
    assert frames_to_sec(1) == 0.02
    assert frames_to_sec(50) == 1.0
    assert frames_to_sec(3) == 0.06  # 부동소수 잡음 없음


def test_min_frames_required():
    assert min_frames_required(ids("S", "T")) == 2
    assert min_frames_required(ids("S", "S", "T")) == 4  # 연속 중복 사이 blank 필요


@pytest.mark.parametrize("backend", BACKENDS)
def test_mock_equal_segments(backend):
    phonemes = ["HH", "AH", "L", "OW"]
    lp = MockPhonemeModel(phonemes).predict(torch.zeros(80, 80))  # T' = 40
    res = forced_align(lp, ids(*phonemes), backend=backend)

    assert res.backend == backend
    assert [(s.start_frame, s.end_frame) for s in res.segments] == [(0, 10), (10, 20), (20, 30), (30, 40)]
    assert [s.phoneme for s in res.segments] == phonemes
    assert all(s.mean_log_prob == pytest.approx(math.log(0.9)) for s in res.segments)
    assert res.confidence == pytest.approx(math.log(0.9))
    assert_ordered(res.segments, 40)


@pytest.mark.parametrize("backend", BACKENDS)
def test_peaky_ctc_with_repeated_phoneme(backend):
    # "bus stop" 의 S S 처럼 같은 음소 연속: 사이에 blank 가 있어야 두 음소로 정렬된다
    spikes = {3: "B", 8: "AH", 14: "S", 18: "S", 24: "T", 30: "AA", 35: "P"}
    targets = ids("B", "AH", "S", "S", "T", "AA", "P")
    res = forced_align(peaky(40, spikes), targets, backend=backend)

    assert [(s.start_frame, s.end_frame) for s in res.segments] == [(t, t + 1) for t in spikes]
    assert res.segments[0].span_start == 3 and res.segments[-1].span_end == 36  # 앞뒤 무음 제외
    assert res.segments[2].span_end == (15 + 18) // 2  # 사이 blank 를 반씩
    assert_ordered(res.segments, 40)
    assert res.frame_labels[0] == BLANK_INDEX


def test_backends_reach_same_optimum_on_random_input():
    torch.manual_seed(0)
    for _ in range(5):
        lp = torch.randn(60, NUM_PHONEMES).log_softmax(-1)
        targets = torch.randint(1, NUM_PHONEMES, (12,)).tolist()
        a = forced_align(lp, targets, backend="viterbi")
        b = forced_align(lp, targets, backend="torchaudio")
        assert sum(a.path_log_probs) == pytest.approx(sum(b.path_log_probs), abs=1e-3)
        assert_ordered(a.segments, 60)


@pytest.mark.parametrize("n_phonemes", [63, 64, 65, 130, 250])
def test_viterbi_long_sentence_over_int8_states(n_phonemes):
    """정답 음소 64개 이상(확장 상태 129개 이상)에서도 정렬된다. 되짚기 배열이 int8 이라 예전에는 OverflowError."""
    torch.manual_seed(n_phonemes)
    targets = torch.randint(1, NUM_PHONEMES, (n_phonemes,)).tolist()
    frames = 4 * n_phonemes + 2  # 음소마다 1프레임 스파이크 + 사이 blank (실제 CTC 모델처럼)
    probs = torch.full((frames, NUM_PHONEMES), 0.1 / (NUM_PHONEMES - 1))
    probs[:, BLANK_INDEX] = 0.9
    for i, pid in enumerate(targets):
        t = 2 + 4 * i
        probs[t] = 0.1 / (NUM_PHONEMES - 1)
        probs[t, pid] = 0.9
    res = forced_align(probs.log(), targets, backend="viterbi")
    assert len(res.segments) == n_phonemes
    expected = [(2 + 4 * i, 3 + 4 * i) for i in range(n_phonemes)]
    assert [(sg.start_frame, sg.end_frame) for sg in res.segments] == expected
    assert_ordered(res.segments, frames)


def test_viterbi_long_sentence_matches_torchaudio():
    torch.manual_seed(1)
    lp = torch.randn(400, NUM_PHONEMES).log_softmax(-1)
    targets = torch.randint(1, NUM_PHONEMES, (120,)).tolist()
    a = forced_align(lp, targets, backend="viterbi")
    b = forced_align(lp, targets, backend="torchaudio")
    assert sum(a.path_log_probs) == pytest.approx(sum(b.path_log_probs), abs=1e-3)


def test_exact_ties_prefer_blank_over_neighbour():
    """잘못 발음한 구간(정답 음소 모두 낮음)을 이웃 음소가 가져가지 않는다."""
    phonemes = ["AY", "TH", "IH"]
    lp = MockPhonemeModel(phonemes, substitutions={1: "S"}).predict(torch.zeros(60, 80))  # 10프레임씩
    res = forced_align(lp, ids(*phonemes), backend="viterbi")
    assert (res.segments[0].start_frame, res.segments[0].end_frame) == (0, 10)
    assert (res.segments[2].start_frame, res.segments[2].end_frame) == (20, 30)
    assert 10 <= res.segments[1].start_frame < res.segments[1].end_frame <= 20


def test_minimum_frames_ok_and_one_less_fails():
    targets = ids("S", "S", "T")
    lp = torch.randn(4, NUM_PHONEMES).log_softmax(-1)
    assert len(forced_align(lp, targets).segments) == 3
    with pytest.raises(AlignmentError):
        forced_align(lp[:3], targets)


@pytest.mark.parametrize(
    "lp, targets",
    [
        (torch.zeros(10, 39), ids("S")),  # 클래스 수 틀림
        (torch.zeros(10), ids("S")),  # 1차원
        (torch.zeros(10, 40), []),  # 빈 음소열
        (torch.zeros(10, 40), [0, 5]),  # blank 포함
        (torch.zeros(10, 40), [40]),  # 범위 밖
    ],
)
def test_invalid_input(lp, targets):
    with pytest.raises(ValueError):
        forced_align(lp, targets)


def test_backend_from_settings(monkeypatch):
    monkeypatch.setenv("ALIGN_BACKEND", "torchaudio")
    get_settings.cache_clear()
    lp = MockPhonemeModel(["S", "T"]).predict(torch.zeros(20, 80))
    assert forced_align(lp, ids("S", "T")).backend == "torchaudio"


def test_torchaudio_backend_missing(monkeypatch):
    import torchaudio.functional as F

    monkeypatch.delattr(F, "forced_align")
    lp = MockPhonemeModel(["S"]).predict(torch.zeros(20, 80))
    with pytest.raises(RuntimeError, match="viterbi"):
        alignment_mod.forced_align(lp, ids("S"), backend="torchaudio")
