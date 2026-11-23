import pytest
import torch

from app.core.constants import BLANK_INDEX, NUM_PHONEMES, PHONEME_TO_INDEX
from app.models.base import PhonemeModel
from app.models.mock import MockPhonemeModel

HELLO = ["HH", "AH", "L", "OW"]


@pytest.mark.parametrize("t", [0, 1, 2, 3, 100, 101, 257])
def test_output_shape(t):
    out = MockPhonemeModel(HELLO).predict(torch.randn(t, 80))
    assert isinstance(out, torch.Tensor)
    assert out.shape == (t // 2, NUM_PHONEMES)
    assert out.dtype == torch.float32


def test_is_phoneme_model():
    assert isinstance(MockPhonemeModel(), PhonemeModel)


def test_rows_are_log_probabilities():
    out = MockPhonemeModel(HELLO).predict(torch.zeros(200, 80))
    assert torch.allclose(out.exp().sum(dim=1), torch.ones(100), atol=1e-5)
    assert (out <= 0).all()


def test_equal_segments_follow_target_sequence():
    out = MockPhonemeModel(HELLO).predict(torch.zeros(80, 80))  # T' = 40 → 10 frames each
    best = out.argmax(dim=1).tolist()
    expected = [PHONEME_TO_INDEX[p] for p in HELLO for _ in range(10)]
    assert best == expected


def test_target_prob():
    out = MockPhonemeModel(HELLO, target_prob=0.8).predict(torch.zeros(80, 80))
    assert out[0].exp().max().item() == pytest.approx(0.8, abs=1e-6)


def test_no_target_is_all_blank():
    out = MockPhonemeModel().predict(torch.zeros(20, 80))
    assert (out.argmax(dim=1) == BLANK_INDEX).all()


def test_substitution_by_position():
    model = MockPhonemeModel(["R", "IY", "L", "IY"], substitutions={0: "L"})
    assert model.heard_phonemes == ["L", "IY", "L", "IY"]
    best = model.predict(torch.zeros(80, 80)).argmax(dim=1)
    assert (best[:10] == PHONEME_TO_INDEX["L"]).all()
    assert (best[10:20] == PHONEME_TO_INDEX["IY"]).all()


def test_substitution_by_phoneme_name_and_position_priority():
    model = MockPhonemeModel(["R", "AH", "R"], substitutions={"R": "L", 2: "W"})
    assert model.heard_phonemes == ["L", "AH", "W"]


def test_short_input_does_not_crash():
    # T' (2) < 음소 수 (4): 일부 음소는 0프레임
    out = MockPhonemeModel(HELLO).predict(torch.zeros(4, 80))
    assert out.shape == (2, NUM_PHONEMES)


@pytest.mark.parametrize("shape", [(10,), (10, 40), (1, 10, 80)])
def test_rejects_bad_mel_shape(shape):
    with pytest.raises(ValueError):
        MockPhonemeModel(HELLO).predict(torch.zeros(*shape))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"phonemes": ["XX"]},
        {"phonemes": ["<blank>"]},
        {"phonemes": HELLO, "substitutions": {9: "L"}},
        {"phonemes": HELLO, "substitutions": {"R": "QQ"}},
        {"phonemes": HELLO, "target_prob": 1.0},
        {"phonemes": HELLO, "target_prob": 0.01},
    ],
)
def test_rejects_bad_arguments(kwargs):
    with pytest.raises(ValueError):
        MockPhonemeModel(**kwargs)
