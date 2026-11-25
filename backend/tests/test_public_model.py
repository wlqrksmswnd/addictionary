"""public 어댑터: 음소 매핑, 리샘플링, 파형 입력 경로 (Hugging Face 는 가짜로 대체 — 네트워크 없음)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from app.core.config import get_settings
from app.core.constants import ARPABET_PHONEMES, BLANK_INDEX, PHONEME_TO_INDEX
from app.models.public import BACKEND_ROOT, build_mapping_matrix, load_phoneme_map, resample_probs
from app.models.validation import ModelContractError, ModelLoadError

MAP_PATH = BACKEND_ROOT / "data" / "phoneme_map_public.json"
# 실제 모델 vocab 의 일부를 흉내 (특수 토큰 + 영어 음소 + split + 다른 언어 + 성조)
VOCAB_TOKENS = ["<pad>", "<s>", "</s>", "<unk>", "θ", "ɪ", "ŋ", "k", "s", "oʊ", "aɪ", "ɑːɹ", "ɾ", "ə", "ʁ", "β", "i5"]
VOCAB = {t: i for i, t in enumerate(VOCAB_TOKENS)}


def _set(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 매핑 표
# ---------------------------------------------------------------------------
def test_shipped_map_covers_all_39_phonemes():
    pm = load_phoneme_map(MAP_PATH)
    covered = {t for v in pm["map"].values() for t in ([v] if isinstance(v, str) else v)}
    assert covered == set(ARPABET_PHONEMES)
    assert "<pad>" in pm["blank"]


def test_mapping_matrix_rules():
    m, report = build_mapping_matrix(VOCAB, load_phoneme_map(MAP_PATH))
    assert torch.allclose(m.sum(dim=1), torch.ones(len(VOCAB)))  # 모든 토큰 확률이 빠짐없이 옮겨진다
    row = lambda t: m[VOCAB[t]]  # noqa: E731
    assert row("θ")[PHONEME_TO_INDEX["TH"]] == 1  # merge
    assert row("ʁ")[PHONEME_TO_INDEX["R"]] == 1  # 가장 가까운 항목에 합침
    assert row("ɑːɹ")[PHONEME_TO_INDEX["AA"]] == 0.5 and row("ɑːɹ")[PHONEME_TO_INDEX["R"]] == 0.5  # split
    assert row("ɾ")[PHONEME_TO_INDEX["T"]] == 0.5 and row("ɾ")[PHONEME_TO_INDEX["D"]] == 0.5
    for t in ("<pad>", "<unk>", "β", "i5"):  # blank / 다른 언어 / 성조 → blank
        assert row(t)[BLANK_INDEX] == 1
    assert set(report["excluded"]) == {"β", "i5"} and "ɑːɹ" in report["split"]


def test_map_with_invalid_target_is_rejected(tmp_path):
    bad = tmp_path / "map.json"
    bad.write_text(json.dumps({"map": {"θ": "THH"}}), encoding="utf-8")
    with pytest.raises(ModelLoadError, match="THH"):
        load_phoneme_map(bad)


def test_map_missing_phoneme_is_rejected(tmp_path):
    partial = tmp_path / "map.json"
    partial.write_text(json.dumps({"map": {"θ": "TH"}}), encoding="utf-8")
    with pytest.raises(ModelLoadError, match="매핑되지 않은 ARPAbet"):
        load_phoneme_map(partial)


# ---------------------------------------------------------------------------
# 리샘플링
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("n_src, n_dst", [(49, 50), (51, 50), (100, 50), (25, 50), (50, 50)])
def test_resample_probs(n_src, n_dst):
    probs = torch.rand(n_src, 40).softmax(dim=1)
    out = resample_probs(probs, n_dst)
    assert out.shape == (n_dst, 40)
    assert torch.allclose(out.sum(dim=1), torch.ones(n_dst), atol=1e-5)
    assert torch.allclose(out[0], probs[0]) and torch.allclose(out[-1], probs[-1])  # 양 끝 보존


def test_resample_identity_returns_same():
    probs = torch.rand(10, 40).softmax(dim=1)
    assert resample_probs(probs, 10) is probs


# ---------------------------------------------------------------------------
# 가짜 Hugging Face 로 PublicPhonemeModel 전체 경로
# ---------------------------------------------------------------------------
class FakeExtractor:
    def __call__(self, wave, sampling_rate, return_tensors):
        x = torch.as_tensor(wave)[None]
        return SimpleNamespace(input_values=(x - x.mean()) / (x.std() + 1e-7))


class FakeCTC(torch.nn.Module):
    """앞 절반 프레임은 'θ', 뒤 절반은 's' 가 우세한 logits. 출력 간격 20ms(stride 320)."""

    config = SimpleNamespace(vocab_size=len(VOCAB), conv_stride=[5, 2, 2, 2, 2, 2, 2])

    def forward(self, input_values):
        n = input_values.shape[1] // 320 - 1  # 실제 wav2vec2 처럼 멜 기준 T//2 와 1프레임쯤 어긋남
        logits = torch.full((1, n, len(VOCAB)), -5.0)
        logits[0, : n // 2, VOCAB["θ"]] = 5.0
        logits[0, n // 2 :, VOCAB["s"]] = 5.0
        return SimpleNamespace(logits=logits)


@pytest.fixture
def fake_hf(monkeypatch):
    import app.models.public as public

    monkeypatch.setattr(public, "load_from_hub", lambda name: (dict(VOCAB), FakeExtractor(), FakeCTC()))
    _set(monkeypatch, MODEL_BACKEND="public", PUBLIC_MODEL_NAME="fake/wav2vec2")


def test_predict_waveform_maps_and_resamples(fake_hf):
    from app.models.public import PublicPhonemeModel

    model = PublicPhonemeModel()
    assert model.requires_waveform and model.frame_sec == pytest.approx(0.02)
    wave = np.random.default_rng(0).normal(0, 0.1, 32000).astype(np.float32)  # 2초
    out = model.predict_waveform(wave, num_frames=100)  # 멜 201프레임 → 100
    assert out.shape == (100, 40)
    assert torch.allclose(out.logsumexp(dim=1), torch.zeros(100), atol=1e-4)
    best = out.argmax(dim=1)
    assert (best[:45] == PHONEME_TO_INDEX["TH"]).all() and (best[-45:] == PHONEME_TO_INDEX["S"]).all()


def test_public_model_rejects_mel(fake_hf):
    from app.models.public import PublicPhonemeModel

    with pytest.raises(ModelContractError, match="파형"):
        PublicPhonemeModel().predict(torch.zeros(100, 80))


def test_vocab_size_mismatch(fake_hf, monkeypatch):
    from app.models.public import PublicPhonemeModel

    monkeypatch.setattr(FakeCTC, "config", SimpleNamespace(vocab_size=999, conv_stride=[320]))
    with pytest.raises(ModelLoadError, match="vocab"):
        PublicPhonemeModel()


def test_unavailable_model_gives_clear_error(monkeypatch):
    from app.models.public import PublicPhonemeModel

    _set(monkeypatch, MODEL_BACKEND="public")  # conftest: 오프라인 + 존재하지 않는 모델 이름
    with pytest.raises(ModelLoadError, match="Hugging Face"):
        PublicPhonemeModel()


def test_evaluate_uses_waveform_path(fake_hf, tmp_path):
    from fastapi.testclient import TestClient

    from app.db import models  # noqa: F401
    from app.db.base import Base
    from app.db.session import get_engine
    from app.main import create_app
    from app.schemas.evaluate import EvaluateResponse
    from tests.audio_utils import silence, voiced, write_wav

    x = np.concatenate([silence(0.4, 16000), voiced(1.6, 16000), silence(0.4, 16000)])
    wav = write_wav(tmp_path / "r.wav", x, 16000).read_bytes()
    Base.metadata.create_all(get_engine())
    with TestClient(create_app()) as c:
        assert c.get("/health").json()["model_status"] == "ready"
        res = c.post("/evaluate", files={"audio": ("r.wav", wav)}, data={"text": "Think."})
    assert res.status_code == 200, res.text
    body = EvaluateResponse.model_validate(res.json())
    assert body.meta.model_backend == "public"
