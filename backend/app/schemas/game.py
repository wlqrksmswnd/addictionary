"""/game/speak 응답 스키마. docs/api_schema.md 13절과 항상 일치해야 한다."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.evaluate import Meta, RetryReason

HeardWord = Literal["target", "alternative", "unclear"]


class GameSpeakResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ok", "retry"]
    retry_reason: RetryReason | None
    heard: HeardWord | None
    target_score: float | None = Field(ge=0, le=100)
    alternative_score: float | None = Field(ge=0, le=100)
    meta: Meta

    @model_validator(mode="after")
    def _check(self) -> GameSpeakResponse:
        results = (self.heard, self.target_score, self.alternative_score)
        if self.status == "ok":
            if self.retry_reason is not None:
                raise ValueError("status=ok requires retry_reason=null")
            if any(v is None for v in results):
                raise ValueError("status=ok requires heard/target_score/alternative_score")
        else:
            if self.retry_reason is None:
                raise ValueError("status=retry requires retry_reason")
            if any(v is not None for v in results):
                raise ValueError("status=retry requires heard/target_score/alternative_score=null")
        return self
