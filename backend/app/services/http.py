"""외부 HTTP 호출 공통: 클라이언트 생성(테스트에서 교체), 재시도, 로그의 API 키 가리기.

API 키 보호:
- httpx 는 INFO 로그에 요청 URL 전체를 남기고, 예외 메시지에도 URL 이 들어간다. 키를 ?key= 로 보내면
  그대로 노출되므로 (1) 예외 문자열을 메시지·로그에 쓰지 않고 (2) httpx/httpcore 로거에 키를 가리는 필터를 단다.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable

import httpx

logger = logging.getLogger(__name__)

_KEY_PATTERN = re.compile(r"(?i)([?&](?:key|api_key|apikey)=)[^&\s'\"]+")


def redact(text: str) -> str:
    """URL 쿼리의 key=… 값을 *** 로 바꾼다."""
    return _KEY_PATTERN.sub(r"\1***", text)


class RedactKeyFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        clean = redact(msg)
        if clean != msg:
            record.msg, record.args = clean, None
        return True


def install_log_redaction() -> None:
    """httpx/httpcore/앱 로거에 키 가리기 필터를 단다 (여러 번 불러도 한 번만)."""
    for name in ("httpx", "httpcore", "app"):
        lg = logging.getLogger(name)
        if not any(isinstance(f, RedactKeyFilter) for f in lg.filters):
            lg.addFilter(RedactKeyFilter())


install_log_redaction()


def default_client_factory(timeout: float) -> httpx.Client:
    return httpx.Client(timeout=timeout, follow_redirects=True)


# 테스트에서 httpx.MockTransport 를 쓰는 클라이언트로 바꿔 끼운다
client_factory: Callable[[float], httpx.Client] = default_client_factory


class UpstreamError(Exception):
    """외부 서비스 호출 실패. message 에는 키·URL 을 넣지 않는다."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


RETRY_STATUS = frozenset({429, 500, 502, 503, 504})


def request_with_retry(
    send: Callable[[httpx.Client], httpx.Response],
    *,
    timeout: float,
    max_retries: int,
    backoff_sec: float,
    retry_status: frozenset[int] = RETRY_STATUS,
    service: str,
    sleep: Callable[[float], None] | None = None,
) -> httpx.Response:
    """send(client) 를 호출하고, 재시도 대상 상태코드·타임아웃·연결 오류면 지수 백오프로 다시 시도한다.
    마지막 응답(재시도 대상이 아닌 상태 포함)을 돌려주고, 끝까지 연결이 안 되면 UpstreamError."""
    attempt = 0
    while True:
        try:
            with client_factory(timeout) as client:
                resp = send(client)
        except httpx.TimeoutException:
            failure, resp = "timeout", None
        except httpx.TransportError as e:
            failure, resp = type(e).__name__, None  # 예외 문자열에는 URL(키)이 있을 수 있어 이름만 쓴다
        else:
            if resp.status_code not in retry_status:
                return resp
            failure = f"HTTP {resp.status_code}"

        if attempt >= max_retries:
            if resp is not None:
                return resp
            raise UpstreamError(f"{service} 호출 실패 ({failure})")
        delay = backoff_sec * (2 ** attempt)
        if resp is not None and resp.status_code == 429:
            try:
                delay = min(10.0, max(delay, float(resp.headers.get("Retry-After", 0))))
            except ValueError:
                pass
        logger.warning("%s 호출 재시도 %d/%d (%s), %.1f초 대기", service, attempt + 1, max_retries, failure, delay)
        (sleep or time.sleep)(delay)  # 호출 시점에 찾아야 테스트에서 바꿀 수 있다
        attempt += 1
