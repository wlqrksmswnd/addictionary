"""POST /game/speak (최소대립쌍 말하기 판정). mock 모델: 기본은 target 을 말한 것으로, mock_transcript 로 바꿈."""

import numpy as np
import pytest

from app.schemas.error import ErrorResponse
from app.schemas.game import GameSpeakResponse
from tests.audio_utils import silence, voiced, write_wav


@pytest.fixture
def speech_wav(tmp_path) -> bytes:
    x = np.concatenate([silence(0.3, 16000), voiced(0.8, 16000), silence(0.3, 16000)])
    return write_wav(tmp_path / "word.wav", x, 16000).read_bytes()


@pytest.fixture
def silent_wav(tmp_path) -> bytes:
    return write_wav(tmp_path / "silent.wav", silence(1.5, 16000), 16000).read_bytes()


def _post(client, audio: bytes | None, **data):
    files = {"audio": ("rec.wav", audio, "audio/wav")} if audio is not None else None
    return client.post("/game/speak", files=files, data=data)


def _ok(res) -> GameSpeakResponse:
    assert res.status_code == 200, res.text
    body = GameSpeakResponse.model_validate(res.json())
    assert body.meta.model_backend == "mock"
    return body


def _assert_error(res, status, code):
    assert res.status_code == status, res.text
    body = ErrorResponse.model_validate(res.json())
    assert body.code == code
    assert body.message


def test_heard_as_target(client, speech_wav):
    body = _ok(_post(client, speech_wav, target="sheep", alternative="ship"))
    assert body.status == "ok" and body.retry_reason is None
    assert body.heard == "target"
    assert body.target_score > body.alternative_score


def test_heard_as_alternative(client, speech_wav):
    body = _ok(_post(client, speech_wav, target="sheep", alternative="ship", mock_transcript="ship"))
    assert body.heard == "alternative"
    assert body.alternative_score > body.target_score


def test_all_keys_always_present(client, speech_wav, silent_wav):
    keys = {"status", "retry_reason", "heard", "target_score", "alternative_score", "meta"}
    for audio in (speech_wav, silent_wav):
        assert set(_post(client, audio, target="sheep", alternative="ship").json()) == keys


def test_length_differs_uses_alignment_confidence(client, speech_wav):
    """끝 자음 쌍(card/car): 음소 수가 달라 정렬 신뢰도로 비교."""
    body = _ok(_post(client, speech_wav, target="card", alternative="car"))
    assert body.heard == "target"
    body = _ok(_post(client, speech_wav, target="car", alternative="card"))
    assert body.heard == "target"


def test_unclear_when_difference_below_threshold(client, speech_wav, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("MINIMAL_PAIR_MIN_GOP_DIFF", "100")
    get_settings.cache_clear()
    body = _ok(_post(client, speech_wav, target="sheep", alternative="ship"))
    assert body.heard == "unclear"
    assert body.target_score is not None and body.alternative_score is not None


def test_silence_is_retry(client, silent_wav):
    body = _ok(_post(client, silent_wav, target="sheep", alternative="ship"))
    assert body.status == "retry"
    assert body.retry_reason == "no_speech"
    assert body.heard is None and body.target_score is None and body.alternative_score is None


def test_other_word_is_text_mismatch(client, speech_wav):
    body = _ok(_post(client, speech_wav, target="sheep", alternative="ship", mock_transcript="dog"))
    assert body.status == "retry"
    assert body.retry_reason == "text_mismatch"


@pytest.mark.parametrize("target, alternative", [
    ("sh33p", "ship"),
    ("sheep", "two words"),
    ("sheep!", "ship"),
    ("   ", "ship"),
    ("양", "ship"),
])
def test_invalid_word(client, speech_wav, target, alternative):
    _assert_error(_post(client, speech_wav, target=target, alternative=alternative), 400, "invalid_request")


def test_same_pronunciation_rejected(client, speech_wav):
    _assert_error(_post(client, speech_wav, target="their", alternative="there"), 400, "invalid_request")


def test_missing_word_field(client, speech_wav):
    _assert_error(_post(client, speech_wav, target="sheep"), 400, "invalid_request")


def test_missing_audio(client):
    _assert_error(_post(client, None, target="sheep", alternative="ship"), 400, "missing_audio")


def test_model_not_ready_is_503(client, speech_wav, monkeypatch):
    """실제 모델이 준비되지 않으면 /evaluate 와 같이 503. mock_transcript 를 보내도 무시하고 오류가 그대로 나온다."""
    from app.core.config import get_settings

    monkeypatch.setenv("MODEL_BACKEND", "custom")
    monkeypatch.setenv("MODEL_CHECKPOINT_PATH", "does/not/exist.pt")
    get_settings.cache_clear()
    res = _post(client, speech_wav, target="sheep", alternative="ship", mock_transcript="ship")
    _assert_error(res, 503, "service_unavailable")
