import httpx
import pytest

from app.core.config import get_settings
from scripts.list_voices import fetch_voices, format_table, main, voice_type
from tests.fakes import FAKE_KEY, TTS_HOST

VOICES = {"voices": [
    {"languageCodes": ["en-US"], "name": "en-US-Standard-B", "ssmlGender": "MALE", "naturalSampleRateHertz": 24000},
    {"languageCodes": ["en-US"], "name": "en-US-Neural2-F", "ssmlGender": "FEMALE", "naturalSampleRateHertz": 24000},
    {"languageCodes": ["en-US"], "name": "en-US-Chirp3-HD-Achernar", "ssmlGender": "FEMALE",
     "naturalSampleRateHertz": 24000},
]}


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setenv("GOOGLE_TTS_API_KEY", FAKE_KEY)
    get_settings.cache_clear()


@pytest.mark.parametrize("name, t", [
    ("en-US-Standard-B", "Standard"), ("en-US-Neural2-F", "Neural2"),
    ("en-US-Chirp3-HD-Achernar", "Chirp3-HD"), ("odd", "?"),
])
def test_voice_type(name, t):
    assert voice_type(name) == t


def test_fetch_and_filter(mock_http, key):
    mock_http.route(TTS_HOST, lambda r: httpx.Response(200, json=VOICES))
    voices = fetch_voices("en-US")
    req = mock_http.calls_to(TTS_HOST)[0]
    assert req.url.path == "/v1/voices" and req.url.params["languageCode"] == "en-US"
    table = format_table(voices, gender="FEMALE")
    assert "en-US-Neural2-F" in table and "en-US-Chirp3-HD-Achernar" in table and "Standard-B" not in table
    assert "Neural2" in format_table(voices, vtype="neural2")


def test_output_never_contains_key(mock_http, key, capsys):
    mock_http.route(TTS_HOST, lambda r: httpx.Response(200, json=VOICES))
    main([])
    out = capsys.readouterr()
    assert "en-US-Standard-B" in out.out and FAKE_KEY not in out.out + out.err


def test_failure_message_has_no_key(mock_http, key):
    mock_http.route(TTS_HOST, lambda r: httpx.Response(403, json={"error": {"message": f"bad key {FAKE_KEY}"}}))
    with pytest.raises(SystemExit) as e:
        fetch_voices("en-US")
    assert "403" in str(e.value) and FAKE_KEY not in str(e.value)


def test_missing_key(mock_http):
    with pytest.raises(SystemExit, match="GOOGLE_TTS_API_KEY"):
        fetch_voices("en-US")
    assert mock_http.calls == []
