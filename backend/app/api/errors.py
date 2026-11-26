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


class UTF8JSONResponse(JSONResponse):
    """Content-Type 에 charset=utf-8 을 명시한다. JSON 표준은 UTF-8 이지만, 표시가 없으면 Windows PowerShell 5.1
    (Invoke-RestMethod) 등이 다른 인코딩으로 읽어 한국어 메시지가 깨진다."""

    media_type = "application/json; charset=utf-8"

# 필드 이름 → (코드, 메시지). 앞쪽이 우선.
_FIELD_ERRORS: dict[str, tuple[ErrorCode, str]] = {
    "audio": ("missing_audio", "audio 파일이 필요합니다."),
    "text": ("missing_text", "문장(text)이 필요합니다."),
}

_HTTP_CODES: dict[int, ErrorCode] = {404: "not_found", 405: "method_not_allowed"}


def _json(status_code: int, code: ErrorCode, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
    body = ErrorResponse(code=code, message=message).model_dump()
    return UTF8JSONResponse(status_code=status_code, content=body, headers=headers)


async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
    return _json(exc.status_code, exc.code, exc.message, exc.headers)


async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    if any(err.get("type") == "json_invalid" for err in exc.errors()):
        # 본문이 JSON 으로 읽히지 않음. Windows cmd/PowerShell 에서 curl -d '{"text":...}' 를 쓰면
        # 큰따옴표가 빠진 채 전달되는 경우가 대표적이다 (README '명령어 예시' 참고)
        return _json(400, "invalid_request",
                     "요청 본문이 올바른 JSON 형식이 아닙니다. 큰따옴표(\")가 빠지지 않았는지 확인해 주세요.")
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
