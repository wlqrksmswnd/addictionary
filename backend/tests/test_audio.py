import sys
import wave

import numpy as np
import pytest

from app.core.config import get_settings
from app.services import audio
from app.services.audio import AudioProcessingError, preprocess_audio
from app.services.features import log_mel
from tests.audio_utils import HAS_FFMPEG, encode, silence, voiced, write_wav

pytestmark = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg/ffprobe not installed")

SRC_SR = 44_100  # 원본은 44.1kHz 스테레오 → 16kHz 모노 변환 확인


@pytest.fixture(scope="module")
def utterance_files(tmp_path_factory):
    """0.5초 무음 + 1초 유성음 + 0.5초 무음을 4개 형식으로."""
    d = tmp_path_factory.mktemp("fmt")
    x = np.concatenate([silence(0.5, SRC_SR), voiced(1.0, SRC_SR), silence(0.5, SRC_SR)])
    wav = write_wav(d / "utt.wav", x, SRC_SR, channels=2)
    return {"wav": wav, **{f: encode(wav, f) for f in ("m4a", "webm", "mp3")}}


def _set(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 형식이 달라도 같은 규격
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("fmt", ["wav", "m4a", "webm", "mp3"])
def test_formats_produce_same_spec(utterance_files, tmp_path, fmt):
    res = preprocess_audio(utterance_files[fmt], tmp_path)

    assert res.ok, res.retry_reason
    assert res.detected_format == fmt
    assert res.sample_rate == 16_000
    assert res.waveform.dtype == np.float32 and res.waveform.ndim == 1

    with wave.open(str(tmp_path / "converted.wav")) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16_000, 1, 2)

    # 무음 제거: 발화 1초 (webrtcvad 는 발화 뒤 ~3프레임(0.09초) hangover 가 있어 조금 길게 잡힌다)
    assert 0.95 <= res.speech_sec <= 1.2
    # 앞쪽 0.5초 무음 - 패딩 0.1초 지점부터
    assert res.trim_start_sec == pytest.approx(0.4, abs=0.06)

    mel = log_mel(res.waveform)
    assert mel.ndim == 2 and mel.shape[1] == 80


def test_formats_give_consistent_frame_counts(utterance_files, tmp_path):
    lengths = {}
    for fmt, path in utterance_files.items():
        (tmp_path / fmt).mkdir()
        lengths[fmt] = log_mel(preprocess_audio(path, tmp_path / fmt).waveform).shape[0]
    # 인코더 지연·VAD 프레임(30ms) 차이만 허용
    assert max(lengths.values()) - min(lengths.values()) <= 10, lengths


def test_trim_ignores_low_noise(tmp_path):
    x = np.concatenate([
        silence(0.6, 16_000, noise_db=-45), voiced(0.8, 16_000), silence(0.6, 16_000, noise_db=-45),
    ])
    res = preprocess_audio(write_wav(tmp_path / "n.wav", x, 16_000), tmp_path)
    assert res.ok
    assert 0.75 <= res.speech_sec <= 1.0
    # webrtcvad 시작 직후 잡음 프레임 오판정이 prime 으로 제거되어 앞쪽 잡음이 잘린다
    assert res.trim_start_sec == pytest.approx(0.5, abs=0.06)


def test_speech_at_very_start_is_kept(tmp_path):
    x = np.concatenate([voiced(0.8, 16_000), silence(0.6, 16_000, noise_db=-45)])
    res = preprocess_audio(write_wav(tmp_path / "s.wav", x, 16_000), tmp_path)
    assert res.ok and res.trim_start_sec == 0.0


# ---------------------------------------------------------------------------
# retry 사유 코드
# ---------------------------------------------------------------------------
def test_silent_file_is_no_speech(tmp_path):
    res = preprocess_audio(write_wav(tmp_path / "s.wav", silence(2.0, SRC_SR), SRC_SR), tmp_path)
    assert res.retry_reason == "no_speech"
    assert res.vad_backend == "webrtc"


def test_file_shorter_than_min_is_too_short(tmp_path):
    res = preprocess_audio(write_wav(tmp_path / "short.wav", voiced(0.2, SRC_SR), SRC_SR), tmp_path)
    assert res.retry_reason == "too_short"
    assert res.duration_sec == pytest.approx(0.2, abs=0.01)


def test_short_speech_in_long_file_is_too_short(tmp_path):
    x = np.concatenate([silence(0.5, 16_000), voiced(0.15, 16_000), silence(0.5, 16_000)])
    res = preprocess_audio(write_wav(tmp_path / "s.wav", x, 16_000), tmp_path)
    assert res.retry_reason == "too_short"
    assert res.speech_sec < 0.3


def test_sub_second_file_with_min_one_second(tmp_path, monkeypatch):
    _set(monkeypatch, AUDIO_MIN_SEC=1.0)
    res = preprocess_audio(write_wav(tmp_path / "s.wav", voiced(0.8, 16_000), 16_000), tmp_path)
    assert res.retry_reason == "too_short"


def test_too_long(tmp_path, monkeypatch):
    _set(monkeypatch, AUDIO_MAX_SEC=3)
    res = preprocess_audio(write_wav(tmp_path / "l.wav", voiced(5.0, 16_000), 16_000), tmp_path)
    assert res.retry_reason == "too_long"
    assert res.duration_sec <= 3.5 + 0.01  # 최대 길이 + 0.5초까지만 디코딩


def test_text_file_is_unsupported(tmp_path):
    fake = tmp_path / "fake.wav"
    fake.write_text("this is not audio", encoding="utf-8")
    assert preprocess_audio(fake, tmp_path).retry_reason == "unsupported_format"


def test_valid_but_disallowed_format_is_unsupported(tmp_path):
    ogg = encode(write_wav(tmp_path / "a.wav", voiced(1.0, 16_000), 16_000), "ogg")
    assert preprocess_audio(ogg, tmp_path).retry_reason == "unsupported_format"


def test_truncated_file_is_unsupported(utterance_files, tmp_path):
    broken = tmp_path / "broken.m4a"
    broken.write_bytes(utterance_files["m4a"].read_bytes()[:200])
    assert preprocess_audio(broken, tmp_path).retry_reason == "unsupported_format"


# ---------------------------------------------------------------------------
# VAD 백엔드 / 서버 오류
# ---------------------------------------------------------------------------
def test_energy_vad_backend(utterance_files, tmp_path, monkeypatch):
    _set(monkeypatch, VAD_BACKEND="energy")
    res = preprocess_audio(utterance_files["wav"], tmp_path)
    assert res.ok and res.vad_backend == "energy"
    assert 0.9 <= res.speech_sec <= 1.1


def test_auto_falls_back_to_energy_without_webrtcvad(monkeypatch):
    monkeypatch.setitem(sys.modules, "webrtcvad", None)  # import 실패 흉내
    assert audio.make_vad().name == "energy"


def test_webrtc_required_but_missing_raises(monkeypatch):
    monkeypatch.setitem(sys.modules, "webrtcvad", None)
    _set(monkeypatch, VAD_BACKEND="webrtc")
    with pytest.raises(AudioProcessingError):
        audio.make_vad()


def test_missing_ffmpeg_raises(utterance_files, tmp_path, monkeypatch):
    _set(monkeypatch, FFPROBE_PATH="definitely-not-ffprobe")
    with pytest.raises(AudioProcessingError, match="FFmpeg"):
        preprocess_audio(utterance_files["wav"], tmp_path)
