"""설정값 MODEL_BACKEND 에 따라 PhonemeModel 구현체를 반환한다."""

from __future__ import annotations

from typing import Any

from app.core.config import get_settings
from app.models.base import PhonemeModel, ScoreCalibrator
from app.models.calibrator_formula import FormulaCalibrator
from app.models.mock import MockPhonemeModel


def get_phoneme_model(backend: str | None = None, **kwargs: Any) -> PhonemeModel:
    """
    Args:
        backend: "mock" | "public" | "custom". None 이면 설정의 MODEL_BACKEND.
        **kwargs: 구현체 생성자에 그대로 전달 (예: mock 의 phonemes, substitutions).
    """
    settings = get_settings()
    backend = backend or settings.MODEL_BACKEND

    if backend == "mock":
        kwargs.setdefault("target_prob", settings.MOCK_TARGET_PROB)
        return MockPhonemeModel(**kwargs)
    if backend == "public":
        # TODO(USER): 사용할 공개 사전학습 모델(예: wav2vec2 계열 음소 인식) 선정 후 어댑터 구현
        raise NotImplementedError("MODEL_BACKEND='public' is not implemented yet")
    if backend == "custom":
        # TODO(USER): 학습 팀 체크포인트 형식(파일 포맷, 로딩 방식) 확정 후 어댑터 구현
        raise NotImplementedError("MODEL_BACKEND='custom' is not implemented yet")
    raise ValueError(f"unknown MODEL_BACKEND: {backend!r} (expected mock|public|custom)")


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
