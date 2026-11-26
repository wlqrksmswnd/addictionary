"""서비스 계층에서 던지는 도메인 에러. app/api/errors.py 가 {code, message} 응답으로 변환한다."""

from __future__ import annotations

from app.schemas.error import ErrorCode


class ApiError(Exception):
    def __init__(self, status_code: int, code: ErrorCode, message: str,
                 headers: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers  # 예: 401 의 WWW-Authenticate
