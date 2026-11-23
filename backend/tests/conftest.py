from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.session import get_engine, get_sessionmaker

SAMPLE_WAV = Path(__file__).resolve().parents[1] / "data" / "samples" / "tone_440hz_1s.wav"


def _clear_caches():
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()


@pytest.fixture(autouse=True)
def _isolated_settings(monkeypatch, tmp_path):
    # 개발자 .env 나 dev.db 에 영향받지 않도록 테스트마다 격리
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setenv("UPLOAD_TMP_DIR", str(tmp_path / "uploads"))
    _clear_caches()
    yield
    _clear_caches()


@pytest.fixture
def upload_root(tmp_path) -> Path:
    return tmp_path / "uploads"


@pytest.fixture
def client():
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def wav_bytes() -> bytes:
    return SAMPLE_WAV.read_bytes()
