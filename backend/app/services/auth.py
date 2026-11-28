"""소셜 로그인과 자체 JWT.

흐름: 앱이 구글에서 받은 토큰(id_token 또는 access_token) → POST /auth/login → 서버가 구글 토큰 검증
     → 사용자 생성/조회 → 자체 JWT 발급 → 앱은 이후 Authorization: Bearer <JWT> 로 호출

구글 토큰 검증 (GoogleVerifier)
- id_token: 구글 공개키(JWKS)로 서명을 서버에서 직접 검증하고
  iss(발급자), aud(우리 클라이언트 ID), exp(만료)를 확인한다.
- access_token: 구글 tokeninfo 로 조회하고 aud/azp 가 우리 클라이언트 ID 인지 확인한다. 다른 앱용으로 발급된 토큰을
  들고 와서 로그인하는 것(confused deputy)을 막기 위해서다.
- 제공자 검증기는 ProviderVerifier 인터페이스로 감싸 테스트에서 가짜로 바꿔 끼운다 (get_verifier 의존성).

자체 JWT: HS256, 시크릿은 JWT_SECRET(.env). sub = 사용자 ID, iss/aud 를 넣어 다른 서비스 토큰과 섞이지 않게 한다.
"""

from __future__ import annotations

import logging
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import ApiError
from app.db.models import User, utcnow
from app.services import http

logger = logging.getLogger(__name__)

Provider = Literal["google"]
TokenType = Literal["id_token", "access_token"]
JWT_ALGORITHM = "HS256"
JWT_ISSUER = "addictionary-backend"
JWT_AUDIENCE = "addictionary-app"
GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")
_MIN_SECRET_LEN = 32
_JWKS_MIN_REFRESH_SEC = 60


class ProviderTokenError(Exception):
    """제공자 토큰 검증 실패. message 는 서버 로그용 (토큰 값은 넣지 않는다)."""


class AuthNotConfigured(Exception):
    pass


@dataclass(frozen=True)
class ProviderIdentity:
    provider: str
    subject: str  # 제공자 쪽 고유 사용자 ID (구글 sub)
    email: str | None = None
    name: str | None = None


# ---------------------------------------------------------------------------
# 제공자 검증기
# ---------------------------------------------------------------------------
class ProviderVerifier(ABC):
    provider: str

    @abstractmethod
    def verify(self, token: str, token_type: TokenType) -> ProviderIdentity:
        """검증에 실패하면 ProviderTokenError, 서버 설정이 없으면 AuthNotConfigured."""


class GoogleVerifier(ProviderVerifier):
    provider = "google"
    _jwks: dict | None = None
    _jwks_at: float = 0.0
    _lock = threading.Lock()

    def __init__(self, settings: Settings | None = None) -> None:
        self.s = settings or get_settings()
        if not self.s.GOOGLE_CLIENT_IDS:
            raise AuthNotConfigured("GOOGLE_CLIENT_IDS 가 비어 있습니다 (.env).")

    # --- 공개키 ---
    def _fetch_jwks(self) -> dict:
        resp = http.request_with_retry(lambda c: c.get(self.s.GOOGLE_JWKS_URL), timeout=self.s.GOOGLE_TIMEOUT_SEC,
                                       max_retries=1, backoff_sec=0.5, service="Google JWKS")
        if resp.status_code != 200:
            raise ProviderTokenError(f"구글 공개키를 받을 수 없음 (HTTP {resp.status_code})")
        return resp.json()

    def _key_for(self, kid: str | None):
        cls = type(self)

        def find():
            return next((k for k in (cls._jwks or {}).get("keys", []) if k.get("kid") == kid), None)

        def refresh():
            cls._jwks, cls._jwks_at = self._fetch_jwks(), time.monotonic()

        with cls._lock:
            age = time.monotonic() - cls._jwks_at
            if cls._jwks is None or age > self.s.GOOGLE_JWKS_CACHE_SEC:
                refresh()
            elif find() is None and age > _JWKS_MIN_REFRESH_SEC:
                # 모르는 kid: 구글이 키를 교체했을 수 있으니 다시 받는다. 단 엉터리 토큰으로 매 요청마다
                # 구글을 부르지 않도록 최소 간격을 둔다
                refresh()
            key = find()
        if key is None:
            raise ProviderTokenError("서명 키(kid)를 구글 공개키에서 찾을 수 없음")
        return jwt.PyJWK(key).key

    # --- 검증 ---
    def verify(self, token: str, token_type: TokenType) -> ProviderIdentity:
        if token_type == "id_token":
            return self._verify_id_token(token)
        return self._verify_access_token(token)

    def _verify_id_token(self, token: str) -> ProviderIdentity:
        try:
            header = jwt.get_unverified_header(token)
            claims = jwt.decode(token, self._key_for(header.get("kid")), algorithms=["RS256"],
                                audience=self.s.GOOGLE_CLIENT_IDS, leeway=30,
                                options={"require": ["exp", "iat", "iss", "aud", "sub"]})
        except jwt.ExpiredSignatureError as e:
            raise ProviderTokenError("구글 id_token 만료") from e
        except jwt.InvalidAudienceError as e:
            raise ProviderTokenError("구글 id_token 의 aud 가 우리 클라이언트 ID 가 아님") from e
        except jwt.PyJWTError as e:
            raise ProviderTokenError(f"구글 id_token 검증 실패 ({type(e).__name__})") from e
        if claims.get("iss") not in GOOGLE_ISSUERS:
            raise ProviderTokenError("구글 id_token 의 iss 가 구글이 아님")
        return self._identity(claims)

    def _verify_access_token(self, token: str) -> ProviderIdentity:
        try:
            resp = http.request_with_retry(
                lambda c: c.get(self.s.GOOGLE_TOKENINFO_URL, params={"access_token": token}),
                timeout=self.s.GOOGLE_TIMEOUT_SEC, max_retries=1, backoff_sec=0.5, service="Google tokeninfo")
        except http.UpstreamError as e:
            raise ProviderTokenError(f"구글 tokeninfo 호출 실패 ({e})") from e
        if resp.status_code != 200:
            raise ProviderTokenError(f"구글 access_token 이 유효하지 않음 (HTTP {resp.status_code})")
        info = resp.json()
        audience = {info.get("aud"), info.get("azp")} - {None}
        if not audience & set(self.s.GOOGLE_CLIENT_IDS):
            raise ProviderTokenError("구글 access_token 이 우리 클라이언트 ID 로 발급되지 않음")
        try:
            if int(info.get("expires_in", 0)) <= 0:
                raise ProviderTokenError("구글 access_token 만료")
        except ValueError as e:
            raise ProviderTokenError("구글 tokeninfo 응답 형식 오류") from e
        if not info.get("sub"):
            raise ProviderTokenError("구글 tokeninfo 에 sub 가 없음")
        return self._identity(info)

    @staticmethod
    def _identity(claims: dict) -> ProviderIdentity:
        verified = str(claims.get("email_verified", "")).lower() == "true"
        return ProviderIdentity(provider="google", subject=str(claims["sub"]),
                                email=claims.get("email") if verified else None, name=claims.get("name"))


def get_verifier(provider: str) -> ProviderVerifier:
    """FastAPI 의존성으로도 쓴다 (테스트에서 app.dependency_overrides 로 가짜 검증기를 넣는다)."""
    if provider == "google":
        return GoogleVerifier()
    raise ApiError(400, "invalid_request", f"지원하지 않는 로그인 제공자입니다: {provider}")


# ---------------------------------------------------------------------------
# 자체 JWT
# ---------------------------------------------------------------------------
def _secret(s: Settings) -> str:
    secret = s.JWT_SECRET.get_secret_value() if s.JWT_SECRET else ""
    if len(secret) < _MIN_SECRET_LEN:
        raise AuthNotConfigured(f"JWT_SECRET 이 없거나 {_MIN_SECRET_LEN}자 미만입니다 (.env).")
    return secret


def issue_token(user: User, settings: Settings | None = None) -> tuple[str, int]:
    """(JWT, 유효 시간 초)."""
    s = settings or get_settings()
    now = datetime.now(timezone.utc)
    expires = timedelta(minutes=s.JWT_EXPIRE_MINUTES)
    claims = {"sub": str(user.id), "iss": JWT_ISSUER, "aud": JWT_AUDIENCE, "iat": now, "exp": now + expires}
    return jwt.encode(claims, _secret(s), algorithm=JWT_ALGORITHM), int(expires.total_seconds())


def decode_token(token: str, settings: Settings | None = None) -> int:
    """JWT → 사용자 ID. 실패하면 ApiError 401 unauthorized."""
    s = settings or get_settings()
    try:
        claims = jwt.decode(token, _secret(s), algorithms=[JWT_ALGORITHM], issuer=JWT_ISSUER,
                            audience=JWT_AUDIENCE, options={"require": ["exp", "sub", "iss", "aud"]})
        return int(claims["sub"])
    except jwt.ExpiredSignatureError as e:
        raise ApiError(401, "unauthorized", "로그인이 만료되었습니다. 다시 로그인해 주세요.") from e
    except (jwt.PyJWTError, ValueError) as e:
        raise ApiError(401, "unauthorized", "로그인 정보가 올바르지 않습니다. 다시 로그인해 주세요.") from e


# ---------------------------------------------------------------------------
# 로그인
# ---------------------------------------------------------------------------
def _nickname(identity: ProviderIdentity) -> str:
    if identity.name:
        return identity.name[:50]
    if identity.email:
        return identity.email.split("@")[0][:50]
    return "사용자"


def login(provider_token: str, token_type: TokenType, verifier: ProviderVerifier, db: Session,
          settings: Settings | None = None) -> tuple[User, str, int, bool]:
    """(사용자, JWT, 유효 초, 새로 가입했는지)."""
    s = settings or get_settings()
    try:
        _secret(s)  # 시크릿이 없으면 제공자에 묻기 전에 거절
        identity = verifier.verify(provider_token, token_type)
    except AuthNotConfigured as e:
        logger.error("로그인 설정 없음: %s", e)
        raise ApiError(503, "auth_not_configured", "로그인 기능이 서버에 설정되지 않았습니다.") from e
    except ProviderTokenError as e:
        logger.info("로그인 실패 (%s): %s", verifier.provider, e)
        raise ApiError(401, "login_failed", "로그인에 실패했습니다. 다시 시도해 주세요.") from e

    user = db.scalars(select(User).where(User.provider == identity.provider,
                                         User.provider_subject == identity.subject)).one_or_none()
    created = user is None
    if created:
        user = User(provider=identity.provider, provider_subject=identity.subject, nickname=_nickname(identity))
        db.add(user)
    user.email = identity.email or user.email
    user.last_login_at = utcnow()
    db.commit()
    db.refresh(user)
    token, expires_in = issue_token(user, s)
    return user, token, expires_in, created
