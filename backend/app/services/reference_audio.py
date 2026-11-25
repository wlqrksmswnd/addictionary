"""억양 비교 기준 음성 연결.

사용자가 직접 추가한 문장(sentences)은 원어민 녹음이 없으므로 TTS 음성을 기준으로 쓴다(reference='tts').
TTS 기준 억양은 counts_toward_total=false (총점에 반영하지 않음).
"""

from __future__ import annotations

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.services.audio import load_wav
from app.services.intonation import IntonationOutcome, evaluate_intonation
from app.services.tts import TtsEngine, TtsResult, VoiceKind, synthesize_cached


def tts_reference(sentence: str, db: Session, voice: VoiceKind | None = None,
                  settings: Settings | None = None, engine: TtsEngine | None = None) -> tuple[TtsResult, np.ndarray]:
    """문장의 TTS 기준 음성 (캐시 사용) → (생성 결과, 16kHz 모노 float32 파형)."""
    res = synthesize_cached(sentence, voice, db, settings or get_settings(), engine)
    return res, load_wav(res.path)


def intonation_for_user_sentence(user_waveform: np.ndarray, sentence: str, db: Session,
                                 voice: VoiceKind | None = None, settings: Settings | None = None,
                                 engine: TtsEngine | None = None) -> IntonationOutcome:
    """사용자 추가 문장: TTS 음성을 기준으로 억양 비교 (reference='tts')."""
    s = settings or get_settings()
    _, ref = tts_reference(sentence, db, voice, s, engine)
    return evaluate_intonation(user_waveform, ref, reference="tts", settings=s)
