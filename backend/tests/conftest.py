from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.db.session import get_engine, get_sessionmaker
from app.services import http as http_mod

SAMPLE_WAV = Path(__file__).resolve().parents[1] / "data" / "samples" / "tone_440hz_1s.wav"

# 개발자의 .env (실제 API 키 등)를 테스트에서 절대 읽지 않는다
Settings.model_config["env_file"] = None


def _clear_caches():
    from app.models.factory import clear_model_cache

    get_settings.cache_clear()
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    clear_model_cache()


@dataclass
class MockHttp:
    """외부 HTTP 모킹. handler(request) -> httpx.Response 를 host 별로 등록한다."""

    handlers: dict[str, Callable[[httpx.Request], httpx.Response]] = field(default_factory=dict)
    calls: list[httpx.Request] = field(default_factory=list)

    def route(self, host: str, handler: Callable[[httpx.Request], httpx.Response]) -> None:
        self.handlers[host] = handler

    def calls_to(self, host: str) -> list[httpx.Request]:
        return [r for r in self.calls if r.url.host == host]

    def _dispatch(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        handler = self.handlers.get(request.url.host)
        if handler is None:
            raise AssertionError(f"모킹되지 않은 외부 호출: {request.method} {request.url.host}")
        return handler(request)


@pytest.fixture(autouse=True)
def _isolated_settings(monkeypatch, tmp_path):
    # 개발자 .env 나 dev.db 에 영향받지 않도록 테스트마다 격리
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setenv("UPLOAD_TMP_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("TTS_CACHE_DIR", str(tmp_path / "tts_cache"))
    monkeypatch.setenv("DICTIONARY_BACKOFF_SEC", "0")
    # 실제 공개 모델(1.3GB)을 테스트에서 내려받거나 불러오지 않는다. 필요한 테스트는 가짜 로더를 쓴다
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("PUBLIC_MODEL_NAME", "tests/not-a-real-model")
    # 서버 시작 warm-up(G2P·pitch 첫 로딩, 약 15초)은 테스트마다 돌리지 않는다. test_warmup.py 에서 켜고 확인
    monkeypatch.setenv("WARMUP_ON_STARTUP", "false")
    # 로그인: 테스트용 비밀값 (실제 값은 .env 에만)
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-that-is-at-least-32-characters")
    monkeypatch.setenv("GOOGLE_CLIENT_IDS", '["test-client.apps.googleusercontent.com"]')
    _clear_caches()
    yield
    _clear_caches()


@pytest.fixture(autouse=True)
def mock_http(monkeypatch) -> MockHttp:
    """모든 테스트에서 실제 네트워크 호출을 막는다. 필요한 테스트는 mock_http.route(...) 로 응답을 등록."""
    mock = MockHttp()
    monkeypatch.setattr(http_mod, "client_factory",
                        lambda timeout: httpx.Client(transport=httpx.MockTransport(mock._dispatch), timeout=timeout))
    monkeypatch.setattr(http_mod.time, "sleep", lambda s: None)  # 재시도 대기 생략
    return mock


@pytest.fixture
def db():
    from app.db import models  # noqa: F401
    from app.db.base import Base

    Base.metadata.create_all(get_engine())
    with get_sessionmaker()() as session:
        yield session


@pytest.fixture
def upload_root(tmp_path) -> Path:
    return tmp_path / "uploads"


@pytest.fixture
def client():
    from app.db import models  # noqa: F401
    from app.db.base import Base
    from app.main import create_app

    Base.metadata.create_all(get_engine())
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def wav_bytes() -> bytes:
    return SAMPLE_WAV.read_bytes()


# ---------------------------------------------------------------------------
# 로그인: 가짜 제공자 검증기
# ---------------------------------------------------------------------------
class FakeVerifier:
    """토큰 문자열 → 사용자. 'good-<이름>' 이면 통과, 그 밖에는 검증 실패."""

    provider = "google"

    def verify(self, token, token_type):
        from app.services.auth import ProviderIdentity, ProviderTokenError

        if not token.startswith("good-"):
            raise ProviderTokenError("fake: invalid token")
        name = token.removeprefix("good-")
        return ProviderIdentity(provider="google", subject=f"sub-{name}", email=f"{name}@example.com",
                                name=name.capitalize())


@pytest.fixture
def login(client):
    """login("alice") → {"Authorization": "Bearer <JWT>"}. 가짜 검증기를 앱에 끼운다."""
    from app.api.account import provider_verifier

    client.app.dependency_overrides[provider_verifier] = lambda: FakeVerifier()

    def do(name: str = "alice") -> dict[str, str]:
        res = client.post("/auth/login", json={"provider": "google", "id_token": f"good-{name}"})
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    yield do
    client.app.dependency_overrides.clear()
