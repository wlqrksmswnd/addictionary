"""사용자 추가 문장의 억양 기준 = TTS 음성 (reference='tts')."""

import pytest

from app.core.config import get_settings
from app.services.reference_audio import intonation_for_user_sentence, tts_reference
from app.services.tts import TtsEngine, VoiceSpec
from tests.fakes import wav_bytes
from tests.pitch_utils import falling, rise_fall, voice


@pytest.fixture(autouse=True)
def _synthetic_score_range(monkeypatch):
    """합성 신호 기준 점수 컷(BEST 0.2 / WORST 1.0)으로 같은/다른 억양을 구분하는지 본다
    (test_intonation.py 와 같음)."""
    monkeypatch.setenv("INTONATION_DIST_BEST", "0.2")
    monkeypatch.setenv("INTONATION_DIST_WORST", "1.0")
    get_settings.cache_clear()


class VoiceEngine(TtsEngine):
    """TTS 대신 정해진 억양의 합성 음성을 돌려주는 엔진."""

    name = "fake-voice"

    def __init__(self, contour=rise_fall):
        self.contour = contour
        self.calls = 0

    def synthesize(self, text: str, voice_spec: VoiceSpec) -> bytes:
        self.calls += 1
        return wav_bytes(samples=voice(self.contour, 2.0))


def test_tts_reference_is_cached_waveform(db):
    engine = VoiceEngine()
    res, wave = tts_reference("I really like it.", db, engine=engine)
    assert wave.dtype.name == "float32" and len(wave) == 32000
    res2, _ = tts_reference("I really like it.", db, engine=engine)
    assert res2.cached and res2.path == res.path and engine.calls == 1


def test_user_sentence_intonation_uses_tts_reference(db):
    out = intonation_for_user_sentence(voice(rise_fall, 2.6), "I really like it.", db, engine=VoiceEngine())
    assert out.ok
    assert out.result.reference == "tts" and out.result.counts_toward_total is False
    assert out.result.score >= 95  # 같은 억양 (속도만 다름)


def test_user_sentence_with_different_intonation(db):
    out = intonation_for_user_sentence(voice(falling, 2.0), "Really?", db, engine=VoiceEngine(rise_fall))
    assert out.result.reference == "tts" and out.result.score < 70
