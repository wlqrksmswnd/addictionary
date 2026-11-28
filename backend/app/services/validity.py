"""재녹음 판정: 녹음이 정답 문장을 읽은 것으로 볼 수 있는지.

1. 발화 길이 / 정답 음소 수 (초/음소): 너무 짧으면 too_short(문장을 다 안 읽음), 너무 길면 too_slow
2. 정렬 신뢰도 (정렬 경로 전체 평균 로그확률): 너무 낮으면 text_mismatch(다른 문장을 읽었거나 알아들을 수 없음)

임계값은 Settings 의 MIN_SEC_PER_PHONEME / MAX_SEC_PER_PHONEME / MIN_ALIGN_CONFIDENCE (모두 TODO(USER)).
정렬 신뢰도 기준은 모델마다 분포가 달라서 mock 은 MOCK_MIN_ALIGN_CONFIDENCE 를 쓴다 (min_align_confidence).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.core.config import Settings, get_settings
from app.schemas.evaluate import RetryReason
from app.services.alignment import AlignmentResult


@dataclass(frozen=True)
class ValidityResult:
    retry_reason: RetryReason | None
    sec_per_phoneme: float | None = None
    confidence: float | None = None  # 정렬 전 단계에서 끝났으면 None

    @property
    def status(self) -> Literal["ok", "retry"]:
        return "ok" if self.retry_reason is None else "retry"


def check_duration(speech_sec: float, num_phonemes: int,
                   settings: Settings | None = None) -> tuple[RetryReason | None, float]:
    """정렬 전에 호출. (사유 또는 None, 초/음소)."""
    s = settings or get_settings()
    if num_phonemes <= 0:
        raise ValueError("num_phonemes must be positive")
    ratio = speech_sec / num_phonemes
    if ratio < s.MIN_SEC_PER_PHONEME:
        return "too_short", ratio
    if ratio > s.MAX_SEC_PER_PHONEME:
        return "too_slow", ratio
    return None, ratio


def min_align_confidence(settings: Settings | None = None) -> float:
    """현재 모델에 쓰는 정렬 신뢰도 기준. mock 은 blank 가 없어 분포가 달라 MOCK_MIN_ALIGN_CONFIDENCE."""
    s = settings or get_settings()
    return s.MOCK_MIN_ALIGN_CONFIDENCE if s.MODEL_BACKEND == "mock" else s.MIN_ALIGN_CONFIDENCE


def check_alignment(alignment: AlignmentResult,
                    settings: Settings | None = None) -> tuple[RetryReason | None, float]:
    """정렬 후 호출. (사유 또는 None, 신뢰도)."""
    s = settings or get_settings()
    conf = alignment.confidence
    return ("text_mismatch" if conf < min_align_confidence(s) else None), conf
