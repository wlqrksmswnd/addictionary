"""모든 에러를 {code, message} 형식으로 통일한다 (FastAPI 기본 422/{"detail"} 대신)."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.errors import ApiError
from app.schemas.error import ErrorCode, ErrorResponse

logger = logging.getLogger(__name__)

# 필드 이름 → (코드, 메시지). 앞쪽이 우선.
_FIELD_ERRORS: dict[str, tuple[ErrorCode, str]] = {
    "audio": ("missing_audio", "audio 파일이 필요합니다."),
    "text": ("missing_text", "평가할 문장(text)이 필요합니다."),
}

_HTTP_CODES: dict[int, ErrorCode] = {404: "not_found", 405: "method_not_allowed"}


def _json(status_code: int, code: ErrorCode, message: str) -> JSONResponse:
    body = ErrorResponse(code=code, message=message).model_dump()
    return JSONResponse(status_code=status_code, content=body)


async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
    return _json(exc.status_code, exc.code, exc.message)


async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    bad_fields = {err["loc"][-1] for err in exc.errors() if err.get("loc")}
    for field, (code, message) in _FIELD_ERRORS.items():
        if field in bad_fields:
            return _json(400, code, message)
    return _json(400, "invalid_request", "요청 형식이 올바르지 않습니다.")


async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _HTTP_CODES.get(exc.status_code, "invalid_request")
    return _json(exc.status_code, code, str(exc.detail))


async def _unhandled_error(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled error", exc_info=exc)
    return _json(500, "internal_error", "서버 내부 오류가 발생했습니다.")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(Exception, _unhandled_error)
