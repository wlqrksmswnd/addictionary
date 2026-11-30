"""TTS: 엔진 인터페이스(TtsEngine) + Google Cloud Text-to-Speech 구현 + 파일 캐시·일일 상한.

- Google REST: POST {TTS_API_URL}?key=… , audioConfig LINEAR16 / 16000Hz → audioContent(base64) 는 WAV 헤더 포함.
- API 키는 GOOGLE_TTS_API_KEY(SecretStr) 로만 받고 로그·에러 메시지에 남기지 않는다 (app/services/http.py 참고).
- 목소리: TTS_VOICE_MALE / TTS_VOICE_FEMALE (Google 목소리 이름). 비어 있으면 voice.name 없이 ssmlGender 만 보내
  Google 이 고른 기본 목소리를 쓴다. 실제 이름은 scripts/list_voices.py 로 확인 (추측하지 않음).
- 속도: speed(0.25~2.0) → audioConfig.speakingRate. Google 이 음높이를 유지한 채 속도만 바꾼다.
  1.0(보통)이면 보내지 않고 캐시 이름도 예전과 같다.
- 캐시: (텍스트, 언어, 목소리, 인코딩, 샘플레이트, 속도≠1.0일 때만 속도) 해시를 파일 이름으로 TTS_CACHE_DIR 에 저장. 같은 요청은 Google 을
  다시 부르지 않고, 일일 상한에도 세지 않는다.
- 일일 상한: tts_usage 테이블에 UTC 날짜별 호출 수를 기록 (재시작해도 유지). 호출 '시도' 를 센다(실패 포함).
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import wave
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.constants import SAMPLE_RATE
from app.core.errors import ApiError
from app.db.models import TtsUsage
from app.services import http

logger = logging.getLogger(__name__)

BACKEND_ROOT = Path(__file__).resolve().parents[2]
VoiceKind = Literal["male", "female"]


class TtsError(Exception):
    """엔진 호출 실패. message 에 키를 넣지 않는다."""


class TtsNotConfigured(TtsError):
    pass


@dataclass(frozen=True)
class VoiceSpec:
    language_code: str
    name: str  # 빈 문자열이면 엔진 기본 목소리
    gender: VoiceKind
    speaking_rate: float = 1.0  # 말하기 속도 (Google audioConfig.speakingRate, 1.0 = 보통)

    def cache_token(self) -> str:
        return f"{self.language_code}|{self.name or 'default-' + self.gender}"


# ---------------------------------------------------------------------------
# 엔진 인터페이스
# ---------------------------------------------------------------------------
class TtsEngine(ABC):
    """텍스트 → 16kHz 모노 16-bit WAV 바이트. 다른 TTS 엔진으로 바꿀 때 이 인터페이스만 구현한다."""

    name: str

    @abstractmethod
    def synthesize(self, text: str, voice: VoiceSpec) -> bytes: ...


class GoogleTtsEngine(TtsEngine):
    name = "google"

    def __init__(self, settings: Settings | None = None) -> None:
        self.s = settings or get_settings()

    def _key(self) -> str:
        key = self.s.GOOGLE_TTS_API_KEY.get_secret_value() if self.s.GOOGLE_TTS_API_KEY else ""
        if not key.strip():
            raise TtsNotConfigured("GOOGLE_TTS_API_KEY 가 설정되지 않았습니다.")
        return key.strip()

    def synthesize(self, text: str, voice: VoiceSpec) -> bytes:
        key = self._key()
        voice_body: dict[str, str] = {"languageCode": voice.language_code}
        if voice.name:
            voice_body["name"] = voice.name
        else:
            voice_body["ssmlGender"] = voice.gender.upper()
        body = {
            "input": {"text": text},
            "voice": voice_body,
            "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": SAMPLE_RATE},
        }
        if voice.speaking_rate != 1.0:
            body["audioConfig"]["speakingRate"] = voice.speaking_rate
        try:
            resp = http.request_with_retry(
                lambda c: c.post(self.s.TTS_API_URL, params={"key": key}, json=body),
                timeout=self.s.TTS_TIMEOUT_SEC, max_retries=self.s.TTS_MAX_RETRIES, backoff_sec=0.5,
                retry_status=frozenset({500, 502, 503, 504}), service="Google TTS",
            )
        except http.UpstreamError as e:
            raise TtsError(str(e)) from e
        if resp.status_code != 200:
            raise TtsError(f"Google TTS 응답 오류 (HTTP {resp.status_code}{_google_reason(resp)})")
        try:
            audio = base64.b64decode(resp.json()["audioContent"])
        except (ValueError, KeyError, TypeError) as e:
            raise TtsError("Google TTS 응답에 audioContent 가 없습니다") from e
        return ensure_wav(audio)


def _google_reason(resp) -> str:
    """Google 에러 응답의 status(예: PERMISSION_DENIED)만 꺼낸다. message 는 키 관련 문구가 있을 수 있어 쓰지 않는다."""
    try:
        status = resp.json().get("error", {}).get("status")
    except ValueError:
        status = None
    return f", {status}" if isinstance(status, str) and status.isupper() else ""


def ensure_wav(audio: bytes) -> bytes:
    """LINEAR16 응답은 WAV 헤더를 포함한다. 혹시 헤더 없는 PCM 이면 16kHz 모노 16-bit 헤더를 붙인다."""
    if audio[:4] == b"RIFF" and audio[8:12] == b"WAVE":
        return audio
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(audio)
    return buf.getvalue()


def get_engine(settings: Settings | None = None) -> TtsEngine:
    """현재는 Google 만. 엔진을 바꿀 때 여기서 고른다."""
    return GoogleTtsEngine(settings)


# ---------------------------------------------------------------------------
# 서비스: 입력 검증 + 캐시 + 일일 상한
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class TtsResult:
    path: Path
    filename: str
    text: str
    voice: VoiceKind
    cached: bool
    speed: float = 1.0


def normalize_text(text: str, max_words: int) -> str:
    clean = " ".join((text or "").split())
    if not clean:
        raise ApiError(400, "missing_text", "음성으로 만들 문장(text)이 필요합니다.")
    if len(clean.split()) > max_words:
        raise ApiError(400, "text_too_long", f"문장은 최대 {max_words}단어까지 입력할 수 있습니다.")
    return clean


def normalize_speed(speed: float | None) -> float:
    """소수 둘째 자리로 반올림 (0.7000001 같은 값이 다른 캐시 파일을 만들지 않게). 생략하면 1.0"""
    return 1.0 if speed is None else round(float(speed), 2)


def voice_spec(kind: VoiceKind, s: Settings, speed: float = 1.0) -> VoiceSpec:
    name = s.TTS_VOICE_MALE if kind == "male" else s.TTS_VOICE_FEMALE
    return VoiceSpec(language_code=s.TTS_LANGUAGE_CODE, name=name.strip(), gender=kind, speaking_rate=speed)


def cache_dir(s: Settings) -> Path:
    p = Path(s.TTS_CACHE_DIR)
    return p if p.is_absolute() else BACKEND_ROOT / p


def cache_filename(text: str, voice: VoiceSpec) -> str:
    parts: dict[str, object] = {"text": text, "voice": voice.cache_token(), "enc": "LINEAR16", "sr": SAMPLE_RATE}
    if voice.speaking_rate != 1.0:  # 보통 속도는 예전과 같은 파일 이름 (/evaluate 억양 기준 음성과 같은 캐시)
        parts["rate"] = voice.speaking_rate
    key = json.dumps(parts, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(key.encode("utf-8")).hexdigest() + ".wav"


def _reserve_daily_call(db: Session, s: Settings) -> None:
    today = datetime.now(timezone.utc).date()
    usage = db.get(TtsUsage, today) or TtsUsage(day=today, calls=0)
    if usage.calls >= s.TTS_DAILY_LIMIT:
        raise ApiError(429, "tts_daily_limit", "오늘 음성 생성 한도에 도달했습니다. 내일 다시 시도해 주세요.")
    usage.calls += 1
    db.merge(usage)
    db.commit()


def synthesize_cached(text: str, voice: VoiceKind | None, db: Session, settings: Settings | None = None,
                      engine: TtsEngine | None = None, speed: float | None = None) -> TtsResult:
    """
    Raises:
        ApiError: missing_text / text_too_long(400), tts_daily_limit(429), tts_not_configured(503), tts_failed(502)
    """
    s = settings or get_settings()
    kind: VoiceKind = voice or s.TTS_DEFAULT_VOICE
    clean = normalize_text(text, s.MAX_SENTENCE_WORDS)
    rate = normalize_speed(speed)
    spec = voice_spec(kind, s, rate)
    filename = cache_filename(clean, spec)
    path = cache_dir(s) / filename

    if path.exists() and path.stat().st_size > 44:
        return TtsResult(path=path, filename=filename, text=clean, voice=kind, cached=True, speed=rate)

    engine = engine or get_engine(s)
    if isinstance(engine, GoogleTtsEngine):
        try:
            engine._key()  # 키가 없으면 일일 상한을 쓰기 전에 거절
        except TtsNotConfigured as e:
            raise ApiError(503, "tts_not_configured", "음성 생성(TTS)이 서버에 설정되지 않았습니다.") from e
    _reserve_daily_call(db, s)

    try:
        audio = engine.synthesize(clean, spec)
    except TtsNotConfigured as e:
        raise ApiError(503, "tts_not_configured", "음성 생성(TTS)이 서버에 설정되지 않았습니다.") from e
    except TtsError as e:
        logger.warning("TTS 생성 실패: %s", e)
        raise ApiError(502, "tts_failed", "음성 생성에 실패했습니다. 잠시 후 다시 시도해 주세요.") from e

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(audio)
    tmp.replace(path)  # 쓰다 만 파일이 캐시로 쓰이지 않게
    return TtsResult(path=path, filename=filename, text=clean, voice=kind, cached=False, speed=rate)
