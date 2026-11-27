"""설정값 MODEL_BACKEND 에 따라 PhonemeModel 구현체를 반환한다."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from app.core.config import Settings, get_settings
from app.models.base import PhonemeModel, ScoreCalibrator
from app.models.calibrator_formula import FormulaCalibrator
from app.models.mock import MockPhonemeModel
from app.models.validation import ModelContractError, ModelLoadError

logger = logging.getLogger(__name__)


# 무거운 모델(public/custom)은 한 번만 로드해 요청마다 재사용한다. 키: 로드에 영향을 주는 설정 값
_loaded: dict[tuple, PhonemeModel] = {}
_load_lock = threading.Lock()


def _cache_key(backend: str, s: Settings) -> tuple:
    if backend == "custom":
        return (backend, s.MODEL_CHECKPOINT_PATH, s.CUSTOM_MODEL_CLASS, repr(sorted(s.CUSTOM_MODEL_KWARGS.items())),
                s.MODEL_DEVICE, s.CUSTOM_MODEL_INPUT, s.CUSTOM_EXPORT_INFO_PATH, s.MEL_CENTER)
    return (backend, s.PUBLIC_MODEL_NAME, s.PUBLIC_PHONEME_MAP_PATH, s.MODEL_DEVICE)


def get_phoneme_model(backend: str | None = None, **kwargs: Any) -> PhonemeModel:
    """
    Args:
        backend: "mock" | "public" | "custom". None 이면 설정의 MODEL_BACKEND.
        **kwargs: mock 생성자에 전달 (phonemes, substitutions). public/custom 은 받지 않는다.

    Raises:
        ModelLoadError: public/custom 모델을 불러올 수 없음 (메시지에 원인과 해결 방법)
    """
    settings = get_settings()
    backend = backend or settings.MODEL_BACKEND

    if backend == "mock":
        kwargs.setdefault("target_prob", settings.MOCK_TARGET_PROB)
        return MockPhonemeModel(**kwargs)
    if backend not in ("public", "custom"):
        raise ValueError(f"unknown MODEL_BACKEND: {backend!r} (expected mock|public|custom)")
    if kwargs:
        raise TypeError(f"{backend} 모델은 생성 인자를 받지 않습니다: {sorted(kwargs)}")

    key = _cache_key(backend, settings)
    with _load_lock:  # 동시에 여러 요청이 와도 한 번만 로드
        if key not in _loaded:
            if backend == "custom":
                from app.models.custom import CustomPhonemeModel

                _loaded[key] = CustomPhonemeModel(settings)
            else:
                from app.models.public import PublicPhonemeModel

                _loaded[key] = PublicPhonemeModel(settings)
        return _loaded[key]


def clear_model_cache() -> None:
    """테스트·설정 변경용."""
    with _load_lock:
        _loaded.clear()


WARM_SILENCE_SEC = 0.5


def warm_inference(model: PhonemeModel, seconds: float = WARM_SILENCE_SEC) -> float:
    """짧은 무음으로 파이프라인과 같은 경로(predict / predict_waveform)로 한 번 추론한다 → 걸린 초.

    TorchScript·PyTorch 는 첫 추론에서 그래프 최적화·메모리 할당을 하므로, 서버 시작 때 한 번 돌려 두면
    앱의 첫 요청이 두 번째 요청만큼 빨라진다. 출력 규약 위반이면 ModelContractError.
    """
    import numpy as np

    from app.core.constants import SAMPLE_RATE, model_output_length
    from app.services.features import log_mel

    t0 = time.perf_counter()
    wave = np.zeros(int(SAMPLE_RATE * seconds), dtype=np.float32)
    mel = log_mel(wave)
    if getattr(model, "requires_waveform", False):
        model.predict_waveform(wave, num_frames=model_output_length(mel.shape[0]))
    else:
        model.predict(mel)
    return time.perf_counter() - t0


def preload_model() -> str:
    """서버 시작 시 호출: 모델 로드 + 짧은 무음 추론 1회(warm-up).

    'mock' / 'ready' / 'error' 를 돌려주고, 실패 원인은 로그에 남긴다 (서버는 계속 뜬다).
    """
    settings = get_settings()
    if settings.MODEL_BACKEND == "mock":
        return "mock"
    try:
        t0 = time.perf_counter()
        model = get_phoneme_model()
        load_sec = time.perf_counter() - t0
        warm_sec = warm_inference(model)
        logger.info("모델 준비 완료 (MODEL_BACKEND=%s): 로드 %.2fs, 무음 %.1fs 추론 %.2fs",
                    settings.MODEL_BACKEND, load_sec, WARM_SILENCE_SEC, warm_sec)
        return "ready"
    except (ModelLoadError, ModelContractError) as e:
        logger.error("모델 로드 실패 (MODEL_BACKEND=%s): %s", settings.MODEL_BACKEND, e)
        return "error"


def get_calibrator(backend: str | None = None) -> ScoreCalibrator:
    """설정값 CALIBRATOR_BACKEND 에 따라 점수 보정기를 반환한다."""
    settings = get_settings()
    backend = backend or settings.CALIBRATOR_BACKEND
    if backend == "formula":
        return FormulaCalibrator(settings)
    if backend == "model":
        # TODO(USER): 학습된 보정 모델 어댑터. predict() 출력의 score_source 를 'calibration_model' 로 낼 것
        raise NotImplementedError("CALIBRATOR_BACKEND='model' is not implemented yet")
    raise ValueError(f"unknown CALIBRATOR_BACKEND: {backend!r} (expected formula|model)")
