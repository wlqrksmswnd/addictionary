"""인증 의존성. Authorization: Bearer <자체 JWT> 를 검사한다.

- current_user: 로그인 필수. 토큰이 없거나 잘못되면 401 unauthorized (WWW-Authenticate: Bearer).
- optional_user: 로그인 선택(/evaluate). 헤더가 없으면 None. **헤더가 있는데 잘못되면 401** — 잘못된 토큰을 조용히
  비로그인으로 처리하면 앱은 기록이 저장되지 않는 것을 모르기 때문이다.
- JWT_SECRET 이 없으면 503 auth_not_configured (토큰을 검증할 수 없음).
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db.models import User
from app.db.session import get_db
from app.services.auth import AuthNotConfigured, decode_token

logger = logging.getLogger(__name__)

# auto_error=False: 헤더가 없을 때의 응답을 직접 만든다 ({code, message} 형식). Swagger 의 Authorize 버튼도 생긴다
bearer = HTTPBearer(auto_error=False, description="POST /auth/login 으로 받은 access_token")
_CHALLENGE = {"WWW-Authenticate": "Bearer"}


def _unauthorized(message: str) -> ApiError:
    return ApiError(401, "unauthorized", message, headers=_CHALLENGE)


def _user_from_token(token: str, db: Session) -> User:
    try:
        user_id = decode_token(token)
    except AuthNotConfigured as e:
        logger.error("인증 설정 없음: %s", e)
        raise ApiError(503, "auth_not_configured", "로그인 기능이 서버에 설정되지 않았습니다.") from e
    except ApiError as e:
        raise _unauthorized(e.message) from e
    user = db.get(User, user_id)
    if user is None:  # 토큰은 맞지만 사용자가 삭제됨
        raise _unauthorized("사용자를 찾을 수 없습니다. 다시 로그인해 주세요.")
    return user


def optional_user(request: Request, db: Annotated[Session, Depends(get_db)],
                  creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> User | None:
    if creds is None:
        if request.headers.get("authorization"):  # 'Basic …', 'Bearer' 만 있음 등 형식이 틀림
            raise _unauthorized("Authorization 헤더 형식은 'Bearer <토큰>' 입니다.")
        return None
    return _user_from_token(creds.credentials, db)


def current_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise _unauthorized("로그인이 필요합니다.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
OptionalUser = Annotated[User | None, Depends(optional_user)]
