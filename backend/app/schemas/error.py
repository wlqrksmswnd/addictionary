"""에러 응답 스키마. docs/api_schema.md '에러 응답' 절과 일치해야 한다."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

ErrorCode = Literal[
    "missing_audio",
    "empty_audio",
    "missing_text",
    "file_too_large",
    "invalid_request",
    "not_found",
    "method_not_allowed",
    "internal_error",
]


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ErrorCode
    message: str
