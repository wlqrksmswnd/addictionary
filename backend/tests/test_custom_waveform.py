"""custom 어댑터의 원본 파형 입력 경로 (학습 팀 wav2vec2 내보내기: phoneme_model.pt + export_info.json).

- 입력 종류 판별: export_info.json 의 input_type / input 설명, CUSTOM_MODEL_INPUT 설정, 둘이 다르면 에러
- export_info.json 과 백엔드 설정 일치 검사 (classes, mel_center, sample_rate)
- 출력 규약 (T // 2 프레임, 40 클래스, log_softmax) 위반은 로드 시점에 명확한 에러
- 파이프라인(/evaluate)이 파형 모델로 정렬·점수까지 끝까지 도는지
- vocab.json 음소 순서가 규약과 다르면 로드 실패 (서버 시작 시 미리 로드 단계에서 드러남)
- 실제 학습 모델(backend/checkpoints/phoneme_model.pt, 또는 TRAINING_EXPORT_DIR)로 같은 확인 — 파일이 있을 때만

학습이 안 된 모델이라 점수 값의 의미는 검증 대상이 아니다.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pytest
import torch

from app.core.config import get_settings
from app.core.constants import PHONEMES
from app.models.custom import CustomPhonemeModel
from app.models.factory import get_phoneme_model
from app.models.validation import ModelContractError, ModelLoadError
from app.services.features import log_mel, mel_num_frames
from tests.audio_utils import HAS_FFMPEG, silence, voiced, write_wav
from tests.fake_models import save_torchscript, save_waveform_export


def _set(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    get_settings.cache_clear()


def _use(monkeypatch, path: Path, **env):
    _set(monkeypatch, MODEL_BACKEND="custom", MODEL_CHECKPOINT_PATH=str(path), **env)


# ---------------------------------------------------------------------------
# 입력 종류 판별
# ---------------------------------------------------------------------------
def test_training_export_info_is_detected_as_waveform(tmp_path, monkeypatch):
    """학습 팀 export_info.json 형식("input": "waveform float32 ...", input_type 키 없음) → 파형 입력."""
    _use(monkeypatch, save_waveform_export(tmp_path))
    model = CustomPhonemeModel()
    assert model.input_type == "waveform" and model.requires_waveform is True
    assert model.load_sec >= 0 and model.self_test_sec >= 0


def test_input_type_key_takes_precedence(tmp_path, monkeypatch):
    _use(monkeypatch, save_waveform_export(tmp_path, info={"input_type": "waveform", "input": "알 수 없는 설명"}))
    assert CustomPhonemeModel().input_type == "waveform"


def test_explicit_setting_without_export_info(tmp_path, monkeypatch):
    _use(monkeypatch, save_waveform_export(tmp_path, write_info=False), CUSTOM_MODEL_INPUT="waveform")
    assert CustomPhonemeModel().requires_waveform is True


def test_waveform_model_without_export_info_explains_how_to_fix(tmp_path, monkeypatch):
    """export_info.json 이 없으면 기존 규약(멜)로 보고 → 자체 시험 실패 → 해결 방법을 알려 준다."""
    _use(monkeypatch, save_waveform_export(tmp_path, write_info=False))
    with pytest.raises(ModelLoadError) as e:
        CustomPhonemeModel()
    assert "입력=mel" in str(e.value) and "CUSTOM_MODEL_INPUT=waveform" in str(e.value)


def test_setting_conflicting_with_export_info_is_rejected(tmp_path, monkeypatch):
    _use(monkeypatch, save_waveform_export(tmp_path), CUSTOM_MODEL_INPUT="mel")
    with pytest.raises(ModelLoadError, match=r"CUSTOM_MODEL_INPUT=mel.*waveform"):
        CustomPhonemeModel()


def test_unknown_input_description_asks_for_input_type(tmp_path, monkeypatch):
    _use(monkeypatch, save_waveform_export(tmp_path, info={"input": "audio tensor"}))
    with pytest.raises(ModelLoadError, match="input_type"):
        CustomPhonemeModel()


def test_bad_input_type_value(tmp_path, monkeypatch):
    _use(monkeypatch, save_waveform_export(tmp_path, info={"input_type": "spectrogram"}))
    with pytest.raises(ModelLoadError, match="'mel' 또는 'waveform'"):
        CustomPhonemeModel()


def test_export_info_path_setting(tmp_path, monkeypatch):
    model = save_waveform_export(tmp_path / "m", write_info=False)
    info = tmp_path / "info" / "custom_info.json"
    info.parent.mkdir()
    info.write_text(json.dumps({"input_type": "waveform"}), encoding="utf-8")
    _use(monkeypatch, model, CUSTOM_EXPORT_INFO_PATH=str(info))
    assert CustomPhonemeModel().requires_waveform
    _use(monkeypatch, model, CUSTOM_EXPORT_INFO_PATH=str(tmp_path / "nope.json"))
    with pytest.raises(ModelLoadError, match="CUSTOM_EXPORT_INFO_PATH"):
        CustomPhonemeModel()


def test_broken_export_info(tmp_path, monkeypatch):
    path = save_waveform_export(tmp_path)
    (tmp_path / "export_info.json").write_text("{not json", encoding="utf-8")
    _use(monkeypatch, path)
    with pytest.raises(ModelLoadError, match="읽을 수 없습니다"):
        CustomPhonemeModel()


def test_mel_model_is_unchanged(tmp_path, monkeypatch):
    """기존 멜 경로: export_info.json 이 없으면 auto = mel, 있고 mel 이라고 적혀 있어도 mel."""
    path = tmp_path / "mel.pt"
    save_torchscript(path)
    _use(monkeypatch, path)
    model = CustomPhonemeModel()
    assert model.input_type == "mel" and model.requires_waveform is False
    mel = torch.zeros(201, 80)
    assert model.predict(mel).shape == (100, 40)
    with pytest.raises(ModelContractError, match="predict\\(mel\\)"):
        model.predict_waveform(np.zeros(16000, dtype=np.float32), 50)

    (tmp_path / "export_info.json").write_text(json.dumps({"input_type": "mel"}), encoding="utf-8")
    assert CustomPhonemeModel().input_type == "mel"


# ---------------------------------------------------------------------------
# export_info.json 과 백엔드 설정 일치
# ---------------------------------------------------------------------------
def test_vocab_json_order_checked(tmp_path, monkeypatch):
    path = save_waveform_export(tmp_path)
    _use(monkeypatch, path)
    assert CustomPhonemeModel().vocab_checked is True  # 규약과 같은 vocab.json → 통과
    swapped = list(PHONEMES)
    swapped[32], swapped[29] = swapped[29], swapped[32]  # TH ↔ S
    (tmp_path / "vocab.json").write_text(json.dumps(swapped), encoding="utf-8")
    with pytest.raises(ModelLoadError, match=r"vocab\.json 의 음소 순서.*인덱스 29: 'TH' ≠ 규약 'S'"):
        CustomPhonemeModel()


@pytest.mark.parametrize("content", ['["<blank>", "AA"]', '{"0": "<blank>"}', "{not json"])
def test_vocab_json_wrong_size_or_format(tmp_path, monkeypatch, content):
    path = save_waveform_export(tmp_path)
    (tmp_path / "vocab.json").write_text(content, encoding="utf-8")
    _use(monkeypatch, path)
    with pytest.raises(ModelLoadError, match=r"vocab\.json"):
        CustomPhonemeModel()


def test_missing_vocab_json_is_allowed(tmp_path, monkeypatch):
    path = save_waveform_export(tmp_path)
    (tmp_path / "vocab.json").unlink()
    _use(monkeypatch, path)
    assert CustomPhonemeModel().vocab_checked is False


def test_server_start_fails_model_load_on_vocab_mismatch(tmp_path, monkeypatch, caplog):
    """음소 순서가 다르면 첫 요청이 아니라 서버 시작(미리 로드) 때 실패가 드러난다. 서버는 떠서 원인을 알려 준다."""
    import logging

    path = save_waveform_export(tmp_path)
    (tmp_path / "vocab.json").write_text(json.dumps(list(reversed(PHONEMES))), encoding="utf-8")
    _use(monkeypatch, path)
    caplog.set_level(logging.ERROR)
    with _client() as c:
        assert any("음소 순서" in r.getMessage() for r in caplog.records)  # 요청 전에 이미 로그에
        health = c.get("/health").json()
    assert health["model_status"] == "error" and health["ready"] is False


def test_classes_mismatch(tmp_path, monkeypatch):
    swapped = list(PHONEMES)
    swapped[1], swapped[2] = swapped[2], swapped[1]
    _use(monkeypatch, save_waveform_export(tmp_path, info={"classes": swapped}))
    with pytest.raises(ModelLoadError, match=r"음소 순서.*인덱스 1"):
        CustomPhonemeModel()


def test_mel_center_mismatch(tmp_path, monkeypatch):
    _use(monkeypatch, save_waveform_export(tmp_path), MEL_CENTER="false")
    with pytest.raises(ModelLoadError, match=r"mel_center=True.*MEL_CENTER=False"):
        CustomPhonemeModel()


def test_mel_center_false_both_sides(tmp_path, monkeypatch):
    path = save_waveform_export(tmp_path, info={"mel_center": False}, center=False)
    _use(monkeypatch, path, MEL_CENTER="false")
    model = CustomPhonemeModel()
    w = np.zeros(32_000, dtype=np.float32)
    frames = log_mel(w).shape[0]
    assert frames == mel_num_frames(len(w)) == 1 + (32_000 - 400) // 160
    assert model.predict_waveform(w, frames // 2).shape == (frames // 2, 40)


def test_sample_rate_mismatch(tmp_path, monkeypatch):
    _use(monkeypatch, save_waveform_export(tmp_path, info={"sample_rate": 22050}))
    with pytest.raises(ModelLoadError, match="22050"):
        CustomPhonemeModel()


# ---------------------------------------------------------------------------
# 출력 규약 (로드 시점 자체 시험에서 걸러진다)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("kwargs, pattern", [
    ({"frame_offset": 1}, r"프레임 수.*T // 2"),
    ({"frame_offset": -1}, r"프레임 수.*T // 2"),
    ({"num_classes": 41}, "클래스 수가 41"),
    ({"log_softmax": False}, "log_softmax"),
])
def test_contract_violation_is_clear_load_error(tmp_path, monkeypatch, kwargs, pattern):
    _use(monkeypatch, save_waveform_export(tmp_path, **kwargs))
    with pytest.raises(ModelLoadError, match=pattern) as e:
        CustomPhonemeModel()
    assert "입력=waveform" in str(e.value)


def test_predict_waveform_contract(tmp_path, monkeypatch):
    _use(monkeypatch, save_waveform_export(tmp_path))
    model = CustomPhonemeModel()
    for n in (4_800, 16_000, 31_999, 48_123):  # T 짝수·홀수 모두
        w = (0.1 * np.random.default_rng(n).standard_normal(n)).astype(np.float32)
        frames = log_mel(w).shape[0] // 2
        out = model.predict_waveform(w, frames)
        assert out.shape == (frames, 40) and torch.allclose(out.exp().sum(1), torch.ones(frames), atol=1e-4)
    assert model.predict_waveform(torch.zeros(1, 16_000), 50).shape == (50, 40)  # [1, N] 도 허용
    with pytest.raises(ModelContractError, match="프레임 수"):
        model.predict_waveform(np.zeros(16_000, dtype=np.float32), 51)  # 파이프라인 기대값과 다르면 에러
    with pytest.raises(ModelContractError, match="1차원"):
        model.predict_waveform(np.zeros((2, 16_000), dtype=np.float32), 50)
    with pytest.raises(ModelContractError, match="predict_waveform"):
        model.predict(torch.zeros(200, 80))


def test_factory_caches_by_input_setting(tmp_path, monkeypatch):
    path = save_waveform_export(tmp_path)
    _use(monkeypatch, path)
    a = get_phoneme_model()
    assert get_phoneme_model() is a
    _use(monkeypatch, path, CUSTOM_MODEL_INPUT="waveform")
    assert get_phoneme_model() is not a  # 입력 설정이 바뀌면 다시 로드


# ---------------------------------------------------------------------------
# 파이프라인 끝까지 (/evaluate)
# ---------------------------------------------------------------------------
def _client():
    from fastapi.testclient import TestClient

    from app.db import models  # noqa: F401
    from app.db.base import Base
    from app.db.session import get_engine
    from app.main import create_app

    Base.metadata.create_all(get_engine())
    return TestClient(create_app())


def _evaluate_end_to_end(tmp_path):
    from app.schemas.evaluate import EvaluateResponse

    x = np.concatenate([silence(0.4, 16000), voiced(1.6, 16000), silence(0.4, 16000)])
    wav = write_wav(tmp_path / "r.wav", x, 16000).read_bytes()
    with _client() as c:
        health = c.get("/health").json()
        assert health["model_backend"] == "custom" and health["model_status"] == "ready", health
        res = c.post("/evaluate", files={"audio": ("r.wav", wav)}, data={"text": "I think so."})
    assert res.status_code == 200, res.text
    body = EvaluateResponse.model_validate(res.json())
    # 학습 안 된 모델이라 정렬 신뢰도 기준을 끄고(아래 MIN_ALIGN_CONFIDENCE) 정렬·GOP·점수까지 도는지만 본다
    assert body.status == "ok", (body.status, body.retry_reason)
    assert body.meta.model_backend == "custom"
    assert body.sentence is not None and 0 <= body.sentence.score <= 100
    phonemes = [p for w in body.words for p in w.phonemes if p.expected]
    assert [p.expected for p in phonemes] == ["AY", "TH", "IH", "NG", "K", "S", "OW"]
    assert all(0 <= p.score <= 100 and p.end_sec >= p.start_sec for p in phonemes)
    return body


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg/ffprobe not installed")
def test_evaluate_runs_with_waveform_checkpoint(tmp_path, monkeypatch):
    _use(monkeypatch, save_waveform_export(tmp_path / "export"), MIN_ALIGN_CONFIDENCE="-1000000")
    _evaluate_end_to_end(tmp_path)


# ---------------------------------------------------------------------------
# 실제 학습 팀 내보내기 (export.py 결과물: phoneme_model.pt + export_info.json + vocab.json)
# 기본: backend/checkpoints/ (학습한 모델을 넣어 두는 곳). TRAINING_EXPORT_DIR 로 다른 폴더(예: 스모크 산출물) 지정.
# 모델 파일은 저장소에 커밋하지 않으므로 없으면 건너뛴다.
# ---------------------------------------------------------------------------
EXPORT_DIR = Path(os.environ.get("TRAINING_EXPORT_DIR") or Path(__file__).resolve().parents[1] / "checkpoints")
needs_training_export = pytest.mark.skipif(
    not (EXPORT_DIR / "phoneme_model.pt").is_file(),
    reason=f"실제 모델 없음: {EXPORT_DIR / 'phoneme_model.pt'} (TRAINING_EXPORT_DIR 로 지정 가능)")


@needs_training_export
def test_real_export_loads_and_meets_contract(monkeypatch):
    folder = EXPORT_DIR
    _use(monkeypatch, folder / "phoneme_model.pt")
    model = CustomPhonemeModel()
    assert model.input_type == "waveform"
    assert model.vocab_checked == (folder / "vocab.json").is_file()
    report = folder / "verify_report.json"
    if report.is_file():
        assert json.loads(report.read_text(encoding="utf-8"))["ok"] is True
    for n in (8_000, 32_000, 48_123):
        w = (0.1 * np.random.default_rng(n).standard_normal(n)).astype(np.float32)
        frames = log_mel(w).shape[0] // 2
        assert model.predict_waveform(w, frames).shape == (frames, 40)


@needs_training_export
@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg/ffprobe not installed")
def test_real_export_runs_pipeline(tmp_path, monkeypatch):
    _use(monkeypatch, EXPORT_DIR / "phoneme_model.pt", MIN_ALIGN_CONFIDENCE="-1000000")
    _evaluate_end_to_end(tmp_path)
