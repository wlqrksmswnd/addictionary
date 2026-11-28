"""서버 시작 warm-up: 백그라운드 실행, /health 의 warmup_status, 실패해도 서버는 동작."""

from __future__ import annotations

import logging
import threading

import pytest

from app.core.config import get_settings
from app.services.warmup import WarmupState, run_warmup, start_warmup


def _client():
    from fastapi.testclient import TestClient

    from app.db import models  # noqa: F401
    from app.db.base import Base
    from app.db.session import get_engine
    from app.main import create_app

    Base.metadata.create_all(get_engine())
    return TestClient(create_app())


def _enable(monkeypatch, steps):
    monkeypatch.setenv("WARMUP_ON_STARTUP", "true")
    get_settings.cache_clear()
    # lifespan 이 실제 단계 대신 테스트 단계를 쓰도록 감싼다 (설정 값 enabled 는 그대로 전달)
    monkeypatch.setattr("app.main.start_warmup", lambda enabled: start_warmup(enabled, steps))


def _boom():
    raise RuntimeError("nltk 데이터 없음 (테스트)")


def test_run_warmup_all_ready():
    calls = []
    state = run_warmup(WarmupState(), (("a", lambda: calls.append("a")), ("b", lambda: calls.append("b"))))
    assert state.status == "ready" and calls == ["a", "b"]
    assert state.steps == {"a": "ready", "b": "ready"} and set(state.seconds) == {"a", "b"}
    assert state.done.is_set()


def test_run_warmup_failure_continues_and_marks_error(caplog):
    caplog.set_level(logging.ERROR)
    calls = []
    state = run_warmup(WarmupState(), (("g2p", _boom), ("pitch", lambda: calls.append("pitch"))))
    assert state.status == "error" and state.steps == {"g2p": "error", "pitch": "ready"}
    assert calls == ["pitch"]  # 앞 단계가 실패해도 다음 단계는 실행
    assert any("warm-up 실패: g2p" in r.getMessage() for r in caplog.records)


def test_start_warmup_disabled_does_nothing():
    state = start_warmup(False, (("g2p", _boom),))
    assert state.status == "disabled" and state.steps == {}


def test_start_warmup_runs_in_background():
    gate = threading.Event()
    state = start_warmup(True, (("slow", lambda: gate.wait(5)),))
    assert state.status == "loading"  # 바로 돌아온다 (서버 시작을 막지 않음)
    gate.set()
    assert state.wait(5) and state.status == "ready"


def test_health_shows_loading_then_ready(monkeypatch):
    gate = threading.Event()
    _enable(monkeypatch, (("g2p", lambda: gate.wait(5)),))
    with _client() as c:
        loading = c.get("/health").json()  # warm-up 중에도 서버는 응답
        assert loading["warmup_status"] == "loading" and loading["ready"] is False
        gate.set()
        assert c.app.state.warmup.wait(5)
        body = c.get("/health").json()
    assert body["status"] == "ok" and body["warmup_status"] == "ready" and body["ready"] is True


def test_server_starts_even_if_warmup_fails(monkeypatch, caplog):
    caplog.set_level(logging.ERROR)
    _enable(monkeypatch, (("g2p", _boom),))
    with _client() as c:
        assert c.app.state.warmup.wait(5)
        res = c.get("/health")
    assert res.status_code == 200 and res.json()["warmup_status"] == "error" and res.json()["ready"] is False


def test_health_disabled_by_default_in_tests(client):
    body = client.get("/health").json()
    assert body["warmup_status"] == "disabled" and body["model_status"] == "mock" and body["ready"] is True


@pytest.mark.parametrize("model_status, warmup_status, ready", [
    ("mock", "ready", True), ("ready", "ready", True), ("ready", "disabled", True),
    ("ready", "loading", False), ("error", "ready", False), ("not_loaded", "ready", False), ("ready", "error", False),
])
def test_is_ready(model_status, warmup_status, ready):
    from app.api.health import is_ready

    assert is_ready(model_status, warmup_status) is ready


# ---------------------------------------------------------------------------
# 모델 미리 로드 + 짧은 무음 추론 (preload_model)
# ---------------------------------------------------------------------------
def test_warm_inference_uses_pipeline_path(tmp_path, monkeypatch):
    from app.models.factory import get_phoneme_model, warm_inference
    from tests.fake_models import save_waveform_export

    assert warm_inference(get_phoneme_model("mock")) >= 0  # 멜 경로
    monkeypatch.setenv("MODEL_BACKEND", "custom")
    monkeypatch.setenv("MODEL_CHECKPOINT_PATH", str(save_waveform_export(tmp_path)))
    get_settings.cache_clear()
    model = get_phoneme_model()
    calls = []
    real = model.predict_waveform
    monkeypatch.setattr(model, "predict_waveform", lambda w, num_frames: calls.append((len(w), num_frames)) or real(
        w, num_frames))
    warm_inference(model)
    assert calls == [(8000, 25)]  # 0.5초 무음 → 멜 51프레임 → 출력 25프레임 (파형 경로)


def test_preload_runs_silence_inference_and_logs(tmp_path, monkeypatch, caplog):
    from app.models.factory import preload_model
    from tests.fake_models import save_waveform_export

    monkeypatch.setenv("MODEL_BACKEND", "custom")
    monkeypatch.setenv("MODEL_CHECKPOINT_PATH", str(save_waveform_export(tmp_path)))
    get_settings.cache_clear()
    caplog.set_level(logging.INFO)
    assert preload_model() == "ready"
    assert any("모델 준비 완료" in r.getMessage() and "무음" in r.getMessage() for r in caplog.records)


def test_preload_reports_error_when_warm_inference_breaks_contract(tmp_path, monkeypatch, caplog):
    from app.models import factory
    from app.models.validation import ModelContractError
    from tests.fake_models import save_waveform_export

    monkeypatch.setenv("MODEL_BACKEND", "custom")
    monkeypatch.setenv("MODEL_CHECKPOINT_PATH", str(save_waveform_export(tmp_path)))
    get_settings.cache_clear()

    def broken(model, seconds=0.5):
        raise ModelContractError("출력 프레임 수가 다름 (테스트)")

    monkeypatch.setattr(factory, "warm_inference", broken)
    caplog.set_level(logging.ERROR)
    assert factory.preload_model() == "error"
    assert any("출력 프레임 수가 다름" in r.getMessage() for r in caplog.records)


def test_real_warmup_steps_make_first_g2p_fast(monkeypatch):
    """실제 단계(g2p·features·pitch)가 오류 없이 끝나고, 이후 문장 변환이 바로 된다."""
    import time

    from app.services.g2p import sentence_to_phonemes

    state = run_warmup(WarmupState())
    assert state.status == "ready", state.steps
    t0 = time.perf_counter()
    sentence_to_phonemes("Thank you very much.")
    assert time.perf_counter() - t0 < 1.0
