import numpy as np
import pytest
import torch

from app.core.config import get_settings
from app.core.constants import model_output_length
from app.models.mock import MockPhonemeModel
from app.services.features import log_mel
from tests.audio_utils import voiced


@pytest.mark.parametrize("n", [16_000, 16_001, 4_800, 160 * 37])
def test_shape_center(n):
    mel = log_mel(np.random.default_rng(0).normal(0, 0.1, n).astype(np.float32))
    assert mel.shape == (1 + n // 160, 80)
    assert mel.dtype == torch.float32


def test_shape_no_center(monkeypatch):
    monkeypatch.setenv("MEL_CENTER", "false")
    get_settings.cache_clear()
    n = 16_000
    assert log_mel(np.full(n, 0.01, np.float32)).shape == (1 + (n - 400) // 160, 80)


def test_utterance_normalization():
    mel = log_mel(voiced(1.0, 16_000))
    assert torch.allclose(mel.mean(dim=0), torch.zeros(80), atol=1e-4)
    stds = mel.std(dim=0, unbiased=False)
    assert torch.all((stds > 0.99) & (stds < 1.01))


def test_constant_input_is_finite():
    assert torch.isfinite(log_mel(np.zeros(8000, np.float32))).all()


def test_accepts_tensor_and_channel_dim():
    x = torch.from_numpy(voiced(0.5, 16_000))
    assert torch.equal(log_mel(x), log_mel(x[None, :]))


@pytest.mark.parametrize(
    "x, sr",
    [
        (np.zeros(16_000, np.float32), 8_000),  # 샘플레이트 불일치
        (np.zeros((2, 16_000), np.float32), 16_000),  # 스테레오
        (np.zeros(100, np.float32), 16_000),  # 너무 짧음
    ],
)
def test_rejects_bad_input(x, sr):
    with pytest.raises(ValueError):
        log_mel(x, sample_rate=sr)


def test_feeds_model_interface():
    mel = log_mel(voiced(1.0, 16_000))
    out = MockPhonemeModel(["HH", "AH", "L", "OW"]).predict(mel)
    assert out.shape == (model_output_length(mel.shape[0]), 40)
