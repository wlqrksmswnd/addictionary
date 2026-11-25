"""앱 로그 설정.

uvicorn 은 자기 로거(uvicorn.*)만 설정하므로, 그대로 두면 app.* 로거의 INFO(단계별 시간 등)가 어디에도 출력되지
않는다. 루트 로거에 핸들러가 없을 때만(= pytest 등 다른 곳에서 설정하지 않았을 때) app 로거에 핸들러를 단다.
"""

from __future__ import annotations

import logging

from app.services.http import RedactKeyFilter

_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configure_logging(level: str = "INFO") -> None:
    app_logger = logging.getLogger("app")
    app_logger.setLevel(level.upper())
    if logging.getLogger().handlers or any(getattr(h, "_app_handler", False) for h in app_logger.handlers):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(_FORMAT))
    handler.addFilter(RedactKeyFilter())  # 하위 로거(app.services.*)에서 올라온 기록에도 키 가리기 적용
    handler._app_handler = True  # type: ignore[attr-defined]
    app_logger.addHandler(handler)
