import base64
import logging
import wave

import httpx
import pytest

from app.core.config import get_settings
from app.core.errors import ApiError
from app.db.models import TtsUsage
from app.services.http import RedactKeyFilter, redact
from app.services.tts import TtsEngine, VoiceSpec, ensure_wav, synthesize_cached
from tests.fakes import FAKE_KEY, TTS_HOST, body, tts_handler, wav_bytes


def _set(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    get_settings.cache_clear()


@pytest.fixture
def key(monkeypatch):
    _set(monkeypatch, GOOGLE_TTS_API_KEY=FAKE_KEY)
    return FAKE_KEY


# ---------------------------------------------------------------------------
# 요청 형식 / 응답 처리
# ---------------------------------------------------------------------------
def test_request_format_with_gender_when_voice_name_empty(db, mock_http, key):
    mock_http.route(TTS_HOST, tts_handler())
    synthesize_cached("Hello there.", "male", db)
    req = mock_http.calls_to(TTS_HOST)[0]
    assert req.method == "POST" and req.url.path == "/v1/text:synthesize"
    assert req.url.params["key"] == key  # 키는 key 쿼리 파라미터로
    assert body(req) == {
        "input": {"text": "Hello there."},
        "voice": {"languageCode": "en-US", "ssmlGender": "MALE"},  # 이름을 추측하지 않음
        "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": 16000},
    }


def test_request_uses_configured_voice_name(db, mock_http, key, monkeypatch):
    _set(monkeypatch, TTS_VOICE_FEMALE="en-US-Example-F")
    mock_http.route(TTS_HOST, tts_handler())
    synthesize_cached("Hello.", "female", db)
    assert body(mock_http.calls_to(TTS_HOST)[0])["voice"] == {"languageCode": "en-US", "name": "en-US-Example-F"}


def test_audio_content_is_decoded_and_saved_as_wav(db, mock_http, key):
    mock_http.route(TTS_HOST, tts_handler(audio=wav_bytes(0.7)))
    res = synthesize_cached("Good morning.", None, db)
    assert res.path.name == res.filename and res.filename.endswith(".wav")
    with wave.open(str(res.path)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
        assert w.getnframes() == int(0.7 * 16000)
    assert res.voice == get_settings().TTS_DEFAULT_VOICE and res.cached is False


def test_headerless_pcm_gets_wav_header():
    pcm = b"\x00\x01" * 1600
    out = ensure_wav(pcm)
    assert out[:4] == b"RIFF" and out[8:12] == b"WAVE" and out.endswith(pcm)
    assert ensure_wav(out) == out


# ---------------------------------------------------------------------------
# 캐시
# ---------------------------------------------------------------------------
def test_same_request_is_served_from_file_cache(db, mock_http, key):
    mock_http.route(TTS_HOST, tts_handler())
    first = synthesize_cached("See you  later.", "female", db)
    second = synthesize_cached("  See you later. ", "female", db)  # 공백만 다름
    assert (first.cached, second.cached) == (False, True)
    assert first.path == second.path
    assert len(mock_http.calls_to(TTS_HOST)) == 1
    assert db.get(TtsUsage, _today()).calls == 1  # 캐시 적중은 일일 상한에 세지 않음


def test_different_voice_or_text_is_different_file(db, mock_http, key):
    mock_http.route(TTS_HOST, tts_handler())
    a = synthesize_cached("Hello.", "female", db)
    b = synthesize_cached("Hello.", "male", db)
    c = synthesize_cached("Hello!", "female", db)
    assert len({a.path, b.path, c.path}) == 3
    assert len(mock_http.calls_to(TTS_HOST)) == 3


def test_voice_name_change_invalidates_cache(db, mock_http, key, monkeypatch):
    mock_http.route(TTS_HOST, tts_handler())
    a = synthesize_cached("Hello.", "female", db)
    _set(monkeypatch, TTS_VOICE_FEMALE="en-US-Other-F")
    b = synthesize_cached("Hello.", "female", db)
    assert a.path != b.path and not b.cached


# ---------------------------------------------------------------------------
# 입력 제한 / 일일 상한 / 키 없음 / 실패
# ---------------------------------------------------------------------------
def test_max_words(db, mock_http, key, monkeypatch):
    mock_http.route(TTS_HOST, tts_handler())
    synthesize_cached(" ".join(["word"] * 20), None, db)
    with pytest.raises(ApiError) as e:
        synthesize_cached(" ".join(["word"] * 21), None, db)
    assert (e.value.status_code, e.value.code) == (400, "text_too_long")
    _set(monkeypatch, MAX_SENTENCE_WORDS=3)
    with pytest.raises(ApiError):
        synthesize_cached("one two three four", None, db)


@pytest.mark.parametrize("text", ["", "   ", "\n"])
def test_empty_text(db, key, text):
    with pytest.raises(ApiError) as e:
        synthesize_cached(text, None, db)
    assert e.value.code == "missing_text"


def test_daily_limit(db, mock_http, key, monkeypatch):
    _set(monkeypatch, TTS_DAILY_LIMIT=2)
    mock_http.route(TTS_HOST, tts_handler())
    synthesize_cached("one.", None, db)
    synthesize_cached("two.", None, db)
    synthesize_cached("one.", None, db)  # 캐시 → 상한과 무관
    with pytest.raises(ApiError) as e:
        synthesize_cached("three.", None, db)
    assert (e.value.status_code, e.value.code) == (429, "tts_daily_limit")
    assert len(mock_http.calls_to(TTS_HOST)) == 2
    assert db.get(TtsUsage, _today()).calls == 2  # DB 에 남아 재시작해도 유지


def test_missing_key_is_not_configured_without_calling_google(db, mock_http):
    with pytest.raises(ApiError) as e:
        synthesize_cached("Hello.", None, db)
    assert (e.value.status_code, e.value.code) == (503, "tts_not_configured")
    assert mock_http.calls_to(TTS_HOST) == []
    assert db.get(TtsUsage, _today()) is None  # 상한도 쓰지 않음


@pytest.mark.parametrize("status", [400, 403, 429])
def test_google_client_errors_are_tts_failed_without_retry(db, mock_http, key, status):
    mock_http.route(TTS_HOST, tts_handler(status=status))
    with pytest.raises(ApiError) as e:
        synthesize_cached("Hello.", None, db)
    assert (e.value.status_code, e.value.code) == (502, "tts_failed")
    assert len(mock_http.calls_to(TTS_HOST)) == 1
    assert not any(get_settings().TTS_CACHE_DIR and p.suffix == ".wav"
                   for p in __import__("pathlib").Path(get_settings().TTS_CACHE_DIR).glob("*"))


def test_google_server_error_is_retried(db, mock_http, key):
    responses = iter([httpx.Response(503), tts_handler()(None)])
    mock_http.route(TTS_HOST, lambda r: next(responses))
    assert synthesize_cached("Hello.", None, db).cached is False
    assert len(mock_http.calls_to(TTS_HOST)) == 2


def test_bad_audio_content_is_tts_failed(db, mock_http, key):
    mock_http.route(TTS_HOST, lambda r: httpx.Response(200, json={"nope": 1}))
    with pytest.raises(ApiError) as e:
        synthesize_cached("Hello.", None, db)
    assert e.value.code == "tts_failed"


# ---------------------------------------------------------------------------
# API 키가 로그·에러에 남지 않는다
# ---------------------------------------------------------------------------
def test_key_never_appears_in_logs_or_errors(db, mock_http, key, caplog):
    caplog.set_level(logging.DEBUG)
    for logger in ("httpx", "httpcore", "app"):  # caplog 핸들러 레코드에도 필터가 적용되는지
        assert any(isinstance(f, RedactKeyFilter) for f in logging.getLogger(logger).filters)

    messages = []
    mock_http.route(TTS_HOST, tts_handler())
    synthesize_cached("Success case.", None, db)  # httpx 가 INFO 로 요청 URL(키 포함)을 남긴다

    mock_http.route(TTS_HOST, tts_handler(status=403))  # 에러 본문에 키가 들어 있는 응답
    with pytest.raises(ApiError) as e:
        synthesize_cached("Forbidden case.", None, db)
    messages.append(e.value.message)

    def boom(request):  # 예외 메시지에 URL(키 포함)이 들어가는 연결 오류
        raise httpx.ConnectError(f"cannot connect to {request.url}", request=request)

    mock_http.route(TTS_HOST, boom)
    with pytest.raises(ApiError) as e:
        synthesize_cached("Connect error case.", None, db)
    messages.append(e.value.message)
    messages.append(str(e.value.__cause__))

    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "HTTP Request" in logged  # httpx 로그가 실제로 남았고
    assert key not in logged  # 키는 가려졌다
    assert all(key not in m for m in messages)


def test_settings_repr_hides_key(key):
    s = get_settings()
    assert key not in repr(s) and key not in str(s.model_dump())


def test_redact():
    assert redact("POST https://h/v1/x?key=SECRET&a=1") == "POST https://h/v1/x?key=***&a=1"
    assert redact("https://h/v1/voices?languageCode=en-US&key=SECRET") == \
        "https://h/v1/voices?languageCode=en-US&key=***"


# ---------------------------------------------------------------------------
# 엔진 교체
# ---------------------------------------------------------------------------
class FakeEngine(TtsEngine):
    name = "fake"

    def __init__(self):
        self.calls = []

    def synthesize(self, text: str, voice: VoiceSpec) -> bytes:
        self.calls.append((text, voice))
        return wav_bytes(0.2)


def test_other_engine_can_be_plugged_in(db, mock_http):
    engine = FakeEngine()
    res = synthesize_cached("No Google here.", "male", db, engine=engine)  # 키가 없어도 다른 엔진은 동작
    assert res.path.exists() and engine.calls[0][1].gender == "male"
    assert mock_http.calls == []
    assert synthesize_cached("No Google here.", "male", db, engine=engine).cached is True
    assert len(engine.calls) == 1


def _today():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).date()


def test_fake_audio_roundtrip():
    assert base64.b64decode(base64.b64encode(wav_bytes())) == wav_bytes()


# ---------------------------------------------------------------------------
# 말하기 속도 (speed → audioConfig.speakingRate)
# ---------------------------------------------------------------------------
def test_speed_is_sent_as_speaking_rate(db, mock_http, key):
    mock_http.route(TTS_HOST, tts_handler())
    res = synthesize_cached("Hello there.", "male", db, speed=0.7)
    assert body(mock_http.calls_to(TTS_HOST)[0])["audioConfig"] == {
        "audioEncoding": "LINEAR16", "sampleRateHertz": 16000, "speakingRate": 0.7,
    }
    assert res.speed == 0.7


def test_speed_changes_cache_file_but_normal_speed_keeps_old_name(db, mock_http, key):
    mock_http.route(TTS_HOST, tts_handler())
    normal = synthesize_cached("Good morning.", None, db)
    same = synthesize_cached("Good morning.", None, db, speed=1.0)
    slow = synthesize_cached("Good morning.", None, db, speed=0.7)
    slow_noise = synthesize_cached("Good morning.", None, db, speed=0.7000001)
    assert normal.filename == same.filename and same.cached is True  # 1.0 은 생략과 같은 파일
    assert slow.filename != normal.filename and slow.cached is False
    assert slow_noise.filename == slow.filename and slow_noise.cached is True  # 반올림
    assert "speakingRate" not in body(mock_http.calls_to(TTS_HOST)[0])["audioConfig"]
    assert len(mock_http.calls_to(TTS_HOST)) == 2


def test_tts_endpoint_speed(client, mock_http, key):
    mock_http.route(TTS_HOST, tts_handler())
    normal = client.post("/tts", json={"text": "How are you?"}).json()
    slow = client.post("/tts", json={"text": "How are you?", "speed": 0.7}).json()
    assert normal["speed"] == 1.0 and slow["speed"] == 0.7
    assert normal["audio_url"] != slow["audio_url"]
    assert client.post("/tts", json={"text": "How are you?", "speed": 0.1}).status_code == 400
    assert client.post("/tts", json={"text": "How are you?", "speed": 3}).status_code == 400
