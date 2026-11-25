"""GET /words/{word}, POST /tts, GET /audio/tts/{file} — 외부 API 는 모킹."""

import httpx
import pytest

from app.core.config import get_settings
from app.schemas.error import ErrorResponse
from app.schemas.words import TtsResponse, WordResponse
from tests.fakes import DICT_HOST, FAKE_KEY, TTS_HOST, dict_entry, dictionary_handler, tts_handler, wav_bytes


def _set(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    get_settings.cache_clear()


@pytest.fixture
def key(monkeypatch):
    _set(monkeypatch, GOOGLE_TTS_API_KEY=FAKE_KEY)


@pytest.fixture
def dictionary(mock_http):
    mock_http.route(DICT_HOST, dictionary_handler({
        "hello": dict_entry("hello", audio="https://api.dictionaryapi.dev/media/pronunciations/en/hello-us.mp3"),
        "zymurgy": dict_entry("zymurgy", audio="", phonetic="/ˈzaɪmɜːdʒi/"),  # 사전에 음성이 없음
    }))
    return mock_http


def _error(res, status, code):
    assert res.status_code == status, res.text
    assert ErrorResponse.model_validate(res.json()).code == code


# ---------------------------------------------------------------------------
# 완료 기준: 뜻과 음성 / TTS 대체 / 두 번째는 캐시
# ---------------------------------------------------------------------------
def test_word_with_dictionary_audio_then_cache(client, dictionary):
    first = WordResponse.model_validate(client.get("/words/Hello").json())
    assert first.word == "hello" and first.phonetic == "/həˈləʊ/"
    assert first.meanings[0].part_of_speech == "noun" and first.meanings[0].definitions[0].definition
    assert first.audio_source == "dictionary" and first.audio_url.endswith("hello-us.mp3")
    assert first.cached is False

    second = WordResponse.model_validate(client.get("/words/hello").json())
    assert second.cached is True and second.audio_url == first.audio_url
    assert len(dictionary.calls_to(DICT_HOST)) == 1  # 두 번째는 외부 호출 없음


def test_word_without_audio_falls_back_to_tts_then_cache(client, dictionary, key):
    dictionary.route(TTS_HOST, tts_handler(audio=wav_bytes(0.4)))
    first = WordResponse.model_validate(client.get("/words/zymurgy").json())
    assert first.audio_source == "tts" and first.audio_error is None
    assert "/audio/tts/" in first.audio_url and first.audio_url.endswith(".wav")

    audio = client.get(first.audio_url)
    assert audio.status_code == 200 and audio.headers["content-type"] == "audio/wav"
    assert audio.content == wav_bytes(0.4)

    second = WordResponse.model_validate(client.get("/words/zymurgy").json())
    assert second.cached is True and second.audio_url == first.audio_url and second.audio_source == "tts"
    assert len(dictionary.calls_to(DICT_HOST)) == 1  # 사전 캐시
    assert len(dictionary.calls_to(TTS_HOST)) == 1  # TTS 파일 캐시


def test_word_without_audio_and_no_tts_key_still_returns_meaning(client, dictionary):
    res = client.get("/words/zymurgy")
    assert res.status_code == 200
    body = WordResponse.model_validate(res.json())
    assert body.meanings and body.audio_url is None and body.audio_source is None
    assert body.audio_error == "tts_not_configured"


# ---------------------------------------------------------------------------
# /words 에러
# ---------------------------------------------------------------------------
def test_unknown_word(client, dictionary):
    _error(client.get("/words/qwxzv"), 404, "word_not_found")


@pytest.mark.parametrize("word", ["hello%20world", "123", "x" * 65])
def test_invalid_word(client, word):
    _error(client.get(f"/words/{word}"), 400, "invalid_word")


def test_dictionary_down(client, mock_http):
    mock_http.route(DICT_HOST, lambda r: httpx.Response(503))
    _error(client.get("/words/hello"), 503, "dictionary_unavailable")


# ---------------------------------------------------------------------------
# POST /tts
# ---------------------------------------------------------------------------
def test_tts_creates_audio_and_caches(client, mock_http, key):
    mock_http.route(TTS_HOST, tts_handler())
    first = TtsResponse.model_validate(client.post("/tts", json={"text": "How are you?", "voice": "male"}).json())
    assert first.voice == "male" and first.cached is False and first.text == "How are you?"
    assert client.get(first.audio_url).status_code == 200

    second = TtsResponse.model_validate(client.post("/tts", json={"text": "How  are you?", "voice": "male"}).json())
    assert second.cached is True and second.audio_url == first.audio_url
    assert len(mock_http.calls_to(TTS_HOST)) == 1


def test_tts_default_voice(client, mock_http, key):
    mock_http.route(TTS_HOST, tts_handler())
    assert client.post("/tts", json={"text": "Hi."}).json()["voice"] == get_settings().TTS_DEFAULT_VOICE


def test_tts_max_words(client, key):
    _error(client.post("/tts", json={"text": " ".join(["word"] * 21)}), 400, "text_too_long")


@pytest.mark.parametrize("payload, code", [
    ({}, "missing_text"), ({"text": "   "}, "missing_text"),
    ({"text": "Hi.", "voice": "robot"}, "invalid_request"),
])
def test_tts_bad_input(client, key, payload, code):
    _error(client.post("/tts", json=payload), 400, code)


def test_tts_without_key(client, mock_http):
    _error(client.post("/tts", json={"text": "Hi."}), 503, "tts_not_configured")
    assert mock_http.calls == []


def test_tts_daily_limit(client, mock_http, key, monkeypatch):
    _set(monkeypatch, TTS_DAILY_LIMIT=1)
    mock_http.route(TTS_HOST, tts_handler())
    assert client.post("/tts", json={"text": "one"}).status_code == 200
    _error(client.post("/tts", json={"text": "two"}), 429, "tts_daily_limit")


def test_tts_google_failure_does_not_leak_key(client, mock_http, key):
    mock_http.route(TTS_HOST, tts_handler(status=403))
    res = client.post("/tts", json={"text": "Hi."})
    _error(res, 502, "tts_failed")
    assert FAKE_KEY not in res.text


@pytest.mark.parametrize("name", ["nope.wav", "../.env", "a" * 64 + ".wav"])
def test_audio_file_not_found(client, name):
    assert client.get(f"/audio/tts/{name}").status_code == 404


def test_openapi_lists_new_endpoints(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/words/{word}", "/tts", "/audio/tts/{filename}"} <= set(paths)


# ---------------------------------------------------------------------------
# Windows 터미널에서 큰따옴표가 빠진 JSON
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("raw", ["{text:Hello}", "'{text:Hello}'", "{\"text\":}"])
def test_broken_json_body_gets_clear_message(client, raw):
    res = client.post("/tts", content=raw, headers={"Content-Type": "application/json"})
    _error(res, 400, "invalid_request")
    assert "JSON" in res.json()["message"]


def test_json_responses_declare_utf8(client, mock_http):
    mock_http.route(DICT_HOST, dictionary_handler({}))
    for res in (client.get("/health"), client.get("/words/qwxzvb"), client.post("/tts", content="{x}",
                headers={"Content-Type": "application/json"})):
        assert res.headers["content-type"] == "application/json; charset=utf-8"
