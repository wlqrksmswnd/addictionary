from datetime import timedelta

import httpx
import pytest

from app.core.config import get_settings
from app.core.errors import ApiError
from app.db.models import WordEntry
from app.services import http as http_mod
from app.services.dictionary import lookup_word, normalize_word, parse_entries
from tests.fakes import DICT_HOST, NOT_FOUND, dict_entry, dictionary_handler


def _set(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 파싱
# ---------------------------------------------------------------------------
def test_parse_prefers_us_audio_and_fixes_protocol_relative_url():
    entries = dict_entry("hello", audio="//ssl.gstatic.com/dictionary/static/sounds/hello--_gb_1.mp3")
    entries[0]["phonetics"].append({"text": "/həˈloʊ/", "audio": "https://api.dictionaryapi.dev/media/hello-us.mp3"})
    info = parse_entries("hello", entries, max_defs=3)
    assert info.audio_url == "https://api.dictionaryapi.dev/media/hello-us.mp3"
    assert info.phonetic == "/həˈləʊ/"
    assert not info.needs_tts

    entries = dict_entry("hello", audio="//ssl.gstatic.com/x.mp3")
    assert parse_entries("hello", entries, 3).audio_url == "https://ssl.gstatic.com/x.mp3"


def test_parse_meanings_capped_per_part_of_speech():
    info = parse_entries("run", dict_entry("run"), max_defs=3)
    assert [m["part_of_speech"] for m in info.meanings] == ["noun", "verb"]
    assert len(info.meanings[0]["definitions"]) == 3
    assert info.meanings[0]["definitions"][0] == {"definition": "run definition 0", "example": "example 0"}


def test_empty_audio_needs_tts():
    info = parse_entries("zymurgy", dict_entry("zymurgy", audio=""), 3)
    assert info.audio_url is None and info.needs_tts


@pytest.mark.parametrize("word", ["", "hello world", "123", "héllo", "a" * 65, "drop;table"])
def test_invalid_word(word):
    with pytest.raises(ApiError) as e:
        normalize_word(word)
    assert e.value.code == "invalid_word" and e.value.status_code == 400


@pytest.mark.parametrize("word, key", [("Hello", "hello"), (" don't ", "don't"), ("well-known", "well-known")])
def test_normalize_word(word, key):
    assert normalize_word(word) == key


# ---------------------------------------------------------------------------
# 캐시
# ---------------------------------------------------------------------------
def test_second_lookup_comes_from_db_cache(db, mock_http):
    mock_http.route(DICT_HOST, dictionary_handler({"hello": dict_entry("hello", audio="https://x/hello-us.mp3")}))
    first = lookup_word("Hello", db)
    second = lookup_word("hello", db)
    assert (first.cached, second.cached) == (False, True)
    assert len(mock_http.calls_to(DICT_HOST)) == 1  # 두 번째는 외부 호출 없음
    assert second.audio_url == first.audio_url and second.meanings == first.meanings
    assert db.get(WordEntry, "hello").found is True


def test_not_found_is_cached_until_ttl(db, mock_http, monkeypatch):
    mock_http.route(DICT_HOST, dictionary_handler({}))
    for _ in range(2):
        with pytest.raises(ApiError) as e:
            lookup_word("qwxz", db)
        assert e.value.code == "word_not_found" and e.value.status_code == 404
    assert len(mock_http.calls_to(DICT_HOST)) == 1

    entry = db.get(WordEntry, "qwxz")  # TTL 이 지난 것처럼
    entry.fetched_at -= timedelta(hours=get_settings().DICTIONARY_NOT_FOUND_TTL_HOURS + 1)
    db.commit()
    with pytest.raises(ApiError):
        lookup_word("qwxz", db)
    assert len(mock_http.calls_to(DICT_HOST)) == 2


def test_found_word_cache_never_expires(db, mock_http):
    mock_http.route(DICT_HOST, dictionary_handler({"cat": dict_entry("cat", audio="https://x/cat-us.mp3")}))
    lookup_word("cat", db)
    db.get(WordEntry, "cat").fetched_at -= timedelta(days=3650)
    db.commit()
    assert lookup_word("cat", db).cached is True
    assert len(mock_http.calls_to(DICT_HOST)) == 1


# ---------------------------------------------------------------------------
# 실패 / 재시도
# ---------------------------------------------------------------------------
def test_rate_limit_is_retried_with_retry_after(db, mock_http, monkeypatch):
    sleeps = []
    monkeypatch.setattr(http_mod.time, "sleep", sleeps.append)
    responses = iter([httpx.Response(429, headers={"Retry-After": "2"}), httpx.Response(200, json=dict_entry("dog"))])
    mock_http.route(DICT_HOST, lambda r: next(responses))
    assert lookup_word("dog", db).word == "dog"
    assert len(mock_http.calls_to(DICT_HOST)) == 2
    assert sleeps == [2.0]


def test_server_errors_exhaust_retries(db, mock_http, monkeypatch):
    _set(monkeypatch, DICTIONARY_MAX_RETRIES=2)
    mock_http.route(DICT_HOST, lambda r: httpx.Response(503))
    with pytest.raises(ApiError) as e:
        lookup_word("dog", db)
    assert e.value.code == "dictionary_unavailable" and e.value.status_code == 503
    assert len(mock_http.calls_to(DICT_HOST)) == 3  # 첫 호출 + 재시도 2회
    assert db.get(WordEntry, "dog") is None  # 실패는 캐시하지 않는다


def test_timeout_is_retried_then_unavailable(db, mock_http):
    def timeout(request):
        raise httpx.ReadTimeout("timed out", request=request)

    mock_http.route(DICT_HOST, timeout)
    with pytest.raises(ApiError) as e:
        lookup_word("dog", db)
    assert e.value.code == "dictionary_unavailable"
    assert len(mock_http.calls_to(DICT_HOST)) == 1 + get_settings().DICTIONARY_MAX_RETRIES


def test_timeout_then_success(db, mock_http):
    state = {"n": 0}

    def flaky(request):
        state["n"] += 1
        if state["n"] == 1:
            raise httpx.ConnectTimeout("slow", request=request)
        return httpx.Response(200, json=dict_entry("dog"))

    mock_http.route(DICT_HOST, flaky)
    assert lookup_word("dog", db).cached is False


def test_non_json_response_is_unavailable(db, mock_http):
    mock_http.route(DICT_HOST, lambda r: httpx.Response(200, text="<html>maintenance</html>"))
    with pytest.raises(ApiError) as e:
        lookup_word("dog", db)
    assert e.value.code == "dictionary_unavailable"


def test_not_found_body_shape(db, mock_http):
    mock_http.route(DICT_HOST, lambda r: httpx.Response(404, json=NOT_FOUND))
    with pytest.raises(ApiError) as e:
        lookup_word("zzzq", db)
    assert e.value.code == "word_not_found"


def test_timeout_setting_is_used(db, mock_http, monkeypatch):
    seen = []
    monkeypatch.setattr(http_mod, "client_factory", lambda t: seen.append(t) or httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=dict_entry("dog")))))
    _set(monkeypatch, DICTIONARY_TIMEOUT_SEC=1.5)
    lookup_word("dog", db)
    assert seen == [1.5]
