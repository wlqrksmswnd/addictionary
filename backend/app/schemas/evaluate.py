"""/evaluate 응답 스키마. docs/api_schema.md 와 항상 일치해야 한다."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ErrorType = Literal["substitution", "deletion", "insertion"]
RetryReason = Literal[
    "unsupported_format", "no_speech", "too_short", "too_long", "too_slow", "text_mismatch",
    "too_noisy", "clipping",
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PhonemeResult(_Strict):
    expected: str | None = Field(description="정답 ARPAbet 음소. insertion 이면 null")
    heard: str | None = Field(description="인식된 음소. deletion 이면 null")
    start_sec: float = Field(ge=0)
    end_sec: float = Field(ge=0)
    gop: float | None = Field(description="Goodness of Pronunciation 원점수. insertion 이면 null")
    score: float = Field(ge=0, le=100)
    error_type: ErrorType | None
    tip: str | None

    @model_validator(mode="after")
    def _check(self) -> PhonemeResult:
        if self.end_sec < self.start_sec:
            raise ValueError("end_sec must be >= start_sec")
        if self.error_type == "insertion" and self.expected is not None:
            raise ValueError("insertion must have expected=null")
        if self.error_type == "deletion" and self.heard is not None:
            raise ValueError("deletion must have heard=null")
        if self.error_type is None and self.expected != self.heard:
            raise ValueError("error_type=null requires expected == heard")
        return self


class WordResult(_Strict):
    word: str
    score: float = Field(ge=0, le=100)
    error_prob: float = Field(ge=0, le=1)
    phonemes: list[PhonemeResult]


class SentenceResult(_Strict):
    text: str
    score: float = Field(ge=0, le=100)
    score_source: Literal["formula", "calibration_model"]


class PitchPoint(_Strict):
    t: float = Field(ge=0, description="그 곡선의 녹음 기준 시각(초)")
    semitone: float = Field(description="화자 평균 높이 기준 반음 (0 = 평균, +는 높게, -는 낮게)")


class IntonationResult(_Strict):
    score: float = Field(ge=0, le=100)
    reference: Literal["native", "tts"]
    counts_toward_total: bool
    distance: float = Field(ge=0)
    user_curve: list[PitchPoint]
    ref_curve: list[PitchPoint]

    @model_validator(mode="after")
    def _check(self) -> IntonationResult:
        if len(self.user_curve) != len(self.ref_curve):
            raise ValueError("user_curve and ref_curve must have the same length (i-th points correspond)")
        return self


class Meta(_Strict):
    model_backend: Literal["fake", "mock", "public", "custom"]
    latency_ms: float = Field(ge=0)


class EvaluateResponse(_Strict):
    status: Literal["ok", "retry"]
    retry_reason: RetryReason | None
    sentence: SentenceResult | None
    words: list[WordResult] | None
    intonation: IntonationResult | None
    meta: Meta

    @model_validator(mode="after")
    def _check(self) -> EvaluateResponse:
        if self.status == "ok":
            if self.retry_reason is not None:
                raise ValueError("status=ok requires retry_reason=null")
            if self.sentence is None or self.words is None:
                raise ValueError("status=ok requires sentence and words")
        else:
            if self.retry_reason is None:
                raise ValueError("status=retry requires retry_reason")
            if any(v is not None for v in (self.sentence, self.words, self.intonation)):
                raise ValueError("status=retry requires sentence/words/intonation=null")
        return self
