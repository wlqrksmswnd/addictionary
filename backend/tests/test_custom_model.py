"""custom 체크포인트 어댑터: 로드 방식, 규약 검사, 이해하기 쉬운 에러, 한 번만 로드."""

from __future__ import annotations

import logging

import pytest
import torch

from app.core.config import get_settings
from app.models.custom import CustomPhonemeModel
from app.models.factory import get_phoneme_model, preload_model
from app.models.validation import ModelContractError, ModelLoadError
from tests.fake_models import TinyPhonemeNet, save_state_dict, save_torchscript

CLASS = "tests.fake_models:TinyPhonemeNet"


def _set(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    get_settings.cache_clear()


@pytest.fixture
def state_dict_ckpt(tmp_path, monkeypatch):
    path = tmp_path / "model.pt"
    save_state_dict(path)
    _set(monkeypatch, MODEL_BACKEND="custom", MODEL_CHECKPOINT_PATH=str(path), CUSTOM_MODEL_CLASS=CLASS)
    return path


# ---------------------------------------------------------------------------
# 완료 기준: 체크포인트가 없으면 이해하기 쉬운 에러
# ---------------------------------------------------------------------------
def test_missing_checkpoint_path_setting(monkeypatch):
    _set(monkeypatch, MODEL_BACKEND="custom")
    with pytest.raises(ModelLoadError) as e:
        CustomPhonemeModel()
    msg = str(e.value)
    assert "MODEL_CHECKPOINT_PATH" in msg and ".env" in msg and "MODEL_BACKEND=mock" in msg


def test_checkpoint_file_not_found(monkeypatch, tmp_path):
    missing = tmp_path / "nope" / "model.pt"
    _set(monkeypatch, MODEL_BACKEND="custom", MODEL_CHECKPOINT_PATH=str(missing))
    with pytest.raises(ModelLoadError) as e:
        CustomPhonemeModel()
    assert "체크포인트 파일이 없습니다" in str(e.value) and "model.pt" in str(e.value)


def test_relative_path_is_from_backend_root(monkeypatch):
    _set(monkeypatch, MODEL_BACKEND="custom", MODEL_CHECKPOINT_PATH="checkpoints/missing.pt")
    with pytest.raises(ModelLoadError, match="backend"):
        CustomPhonemeModel()


# ---------------------------------------------------------------------------
# 로드 방식
# ---------------------------------------------------------------------------
def test_state_dict_with_class(state_dict_ckpt):
    model = CustomPhonemeModel()
    out = model.predict(torch.randn(101, 80))
    assert out.shape == (50, 40) and out.dtype == torch.float32
    assert torch.allclose(out.logsumexp(dim=1), torch.zeros(50), atol=1e-4)
    assert model.device.type in ("cpu", "cuda") and not model.model.training  # eval 모드


def test_wrapped_state_dict_with_module_prefix(tmp_path, monkeypatch):
    net = TinyPhonemeNet()
    path = tmp_path / "ckpt.pt"
    torch.save({"epoch": 3, "state_dict": {f"module.{k}": v for k, v in net.state_dict().items()}}, path)
    _set(monkeypatch, MODEL_BACKEND="custom", MODEL_CHECKPOINT_PATH=str(path), CUSTOM_MODEL_CLASS=CLASS)
    assert CustomPhonemeModel().predict(torch.randn(40, 80)).shape == (20, 40)


def test_torchscript_needs_no_class(tmp_path, monkeypatch):
    path = tmp_path / "model.ts.pt"
    save_torchscript(path)
    _set(monkeypatch, MODEL_BACKEND="custom", MODEL_CHECKPOINT_PATH=str(path))
    assert CustomPhonemeModel().predict(torch.randn(60, 80)).shape == (30, 40)


def test_model_kwargs_from_settings(tmp_path, monkeypatch):
    path = tmp_path / "big.pt"
    save_state_dict(path, hidden=32)
    _set(monkeypatch, MODEL_BACKEND="custom", MODEL_CHECKPOINT_PATH=str(path), CUSTOM_MODEL_CLASS=CLASS,
         CUSTOM_MODEL_KWARGS='{"hidden": 32}')
    assert CustomPhonemeModel().predict(torch.randn(20, 80)).shape == (10, 40)


# ---------------------------------------------------------------------------
# 로드 실패 메시지
# ---------------------------------------------------------------------------
def test_state_dict_without_class_explains(state_dict_ckpt, monkeypatch):
    _set(monkeypatch, CUSTOM_MODEL_CLASS="")
    with pytest.raises(ModelLoadError, match="CUSTOM_MODEL_CLASS"):
        CustomPhonemeModel()


@pytest.mark.parametrize("spec, text", [("no_colon", "형식"), ("not.a.module:X", "모듈"),
                                        ("tests.fake_models:Missing", "클래스가 없습니다")])
def test_bad_class_spec(state_dict_ckpt, monkeypatch, spec, text):
    _set(monkeypatch, CUSTOM_MODEL_CLASS=spec)
    with pytest.raises(ModelLoadError, match=text):
        CustomPhonemeModel()


def test_weight_size_mismatch_explains_kwargs(state_dict_ckpt, monkeypatch):
    _set(monkeypatch, CUSTOM_MODEL_KWARGS='{"hidden": 64}')  # 학습 때는 16
    with pytest.raises(ModelLoadError, match="CUSTOM_MODEL_KWARGS"):
        CustomPhonemeModel()


def test_bad_kwargs_explained(state_dict_ckpt, monkeypatch):
    _set(monkeypatch, CUSTOM_MODEL_KWARGS='{"no_such_arg": 1}')
    with pytest.raises(ModelLoadError, match="생성 실패"):
        CustomPhonemeModel()


def test_cuda_requested_without_gpu(state_dict_ckpt, monkeypatch):
    if torch.cuda.is_available():
        pytest.skip("GPU 가 있는 환경")
    _set(monkeypatch, MODEL_DEVICE="cuda")
    with pytest.raises(ModelLoadError, match="CUDA"):
        CustomPhonemeModel()


# ---------------------------------------------------------------------------
# 출력 규약 위반 → 로드할 때(시험 추론) 바로 알려 준다
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("kwargs, text", [
    ({"num_classes": 39}, "클래스 수가 39"),
    ({"subsample": 1}, "T // 2"),
    ({"log_softmax": False}, "log_softmax"),
])
def test_contract_violations_detected_at_load(tmp_path, monkeypatch, kwargs, text):
    path = tmp_path / "bad.pt"
    save_torchscript(path, **kwargs)
    _set(monkeypatch, MODEL_BACKEND="custom", MODEL_CHECKPOINT_PATH=str(path))
    with pytest.raises(ModelLoadError, match=text):
        CustomPhonemeModel()


def test_rejects_bad_mel_input(state_dict_ckpt):
    with pytest.raises(ModelContractError, match="80"):
        CustomPhonemeModel().predict(torch.randn(50, 40))


# ---------------------------------------------------------------------------
# 한 번만 로드 / 서버 시작 시 로드 / /evaluate 연결
# ---------------------------------------------------------------------------
def test_loaded_once_and_reused(state_dict_ckpt, monkeypatch):
    import app.models.custom as custom_mod

    calls = []
    original = custom_mod.CustomPhonemeModel.__init__

    def counting(self, *a, **k):
        calls.append(1)
        original(self, *a, **k)

    monkeypatch.setattr(custom_mod.CustomPhonemeModel, "__init__", counting)
    first, second = get_phoneme_model(), get_phoneme_model()
    assert first is second and len(calls) == 1


def test_preload_reports_status(state_dict_ckpt, monkeypatch, caplog):
    assert preload_model() == "ready"
    _set(monkeypatch, MODEL_CHECKPOINT_PATH="nowhere/model.pt")
    caplog.set_level(logging.ERROR)
    assert preload_model() == "error"
    assert any("모델 로드 실패" in r.getMessage() and "체크포인트 파일이 없습니다" in r.getMessage()
               for r in caplog.records)


def _client():
    from fastapi.testclient import TestClient

    from app.db import models  # noqa: F401
    from app.db.base import Base
    from app.db.session import get_engine
    from app.main import create_app

    Base.metadata.create_all(get_engine())
    return TestClient(create_app())


def test_server_without_checkpoint_starts_and_explains(monkeypatch, tmp_path, caplog):
    from tests.audio_utils import voiced, write_wav

    _set(monkeypatch, MODEL_BACKEND="custom")
    caplog.set_level(logging.ERROR)
    with _client() as c:
        health = c.get("/health").json()
        assert health["model_backend"] == "custom" and health["model_status"] == "error"
        wav = write_wav(tmp_path / "r.wav", voiced(1.5, 16000), 16000).read_bytes()
        res = c.post("/evaluate", files={"audio": ("r.wav", wav)}, data={"text": "I think so."})
    assert res.status_code == 503 and res.json()["code"] == "service_unavailable"
    assert any("MODEL_CHECKPOINT_PATH" in r.getMessage() for r in caplog.records)  # 원인은 로그에


def test_evaluate_runs_with_custom_checkpoint(state_dict_ckpt, tmp_path):
    import numpy as np

    from app.schemas.evaluate import EvaluateResponse
    from tests.audio_utils import silence, voiced, write_wav

    x = np.concatenate([silence(0.4, 16000), voiced(1.6, 16000), silence(0.4, 16000)])
    wav = write_wav(tmp_path / "r.wav", x, 16000).read_bytes()
    with _client() as c:
        assert c.get("/health").json()["model_status"] == "ready"
        res = c.post("/evaluate", files={"audio": ("r.wav", wav)}, data={"text": "I think so."})
    # 학습 안 된(무작위) 모델이라 결과 내용은 의미 없음 — 응답이 규약대로 끝까지 오는지만 본다
    assert res.status_code == 200, res.text
    assert EvaluateResponse.model_validate(res.json()).meta.model_backend == "custom"
