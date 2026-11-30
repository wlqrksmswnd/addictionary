"""단어 사전, TTS, 생성 음성 파일 제공."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.db.session import get_db
from app.schemas.error import ErrorResponse
from app.schemas.words import TtsRequest, TtsResponse, WordResponse
from app.services.dictionary import lookup_word
from app.services.tts import cache_dir, synthesize_cached

router = APIRouter()
_FILENAME = re.compile(r"^[0-9a-f]{64}\.wav$")


def _err(*codes: int) -> dict:
    return {c: {"model": ErrorResponse} for c in codes}


@router.get("/words/{word}", response_model=WordResponse, responses=_err(400, 404, 503),
            summary="단어 뜻·발음기호·예시 음성")
def get_word(word: str, request: Request, db: Annotated[Session, Depends(get_db)]) -> WordResponse:
    """사전 결과는 서버에 캐시된다. 사전에 음성이 없으면 TTS 음성으로 대체하고, TTS 도 실패하면 audio_url 은 null."""
    info = lookup_word(word, db)
    audio_url, source, audio_error = info.audio_url, ("dictionary" if info.audio_url else None), None
    if info.needs_tts:
        try:
            res = synthesize_cached(info.word, None, db)
            audio_url, source = str(request.url_for("tts_audio", filename=res.filename)), "tts"
        except ApiError as e:  # 뜻은 돌려주고 음성만 비운다
            audio_error = e.code
    return WordResponse(word=info.word, phonetic=info.phonetic, meanings=info.meanings, audio_url=audio_url,
                        audio_source=source, audio_error=audio_error, cached=info.cached)


@router.post("/tts", response_model=TtsResponse, responses=_err(400, 429, 502, 503), summary="문장 → 음성 파일")
def create_tts(body: TtsRequest, request: Request, db: Annotated[Session, Depends(get_db)]) -> TtsResponse:
    res = synthesize_cached(body.text, body.voice, db, speed=body.speed)
    return TtsResponse(text=res.text, voice=res.voice, speed=res.speed, cached=res.cached,
                       audio_url=str(request.url_for("tts_audio", filename=res.filename)))


@router.get("/audio/tts/{filename}", name="tts_audio", response_class=FileResponse, responses=_err(404),
            summary="생성된 TTS 음성 파일 (WAV)")
def tts_audio(filename: str) -> FileResponse:
    path = cache_dir(get_settings()) / filename
    if not _FILENAME.match(filename) or not path.is_file():
        raise ApiError(404, "not_found", "음성 파일을 찾을 수 없습니다.")
    return FileResponse(path, media_type="audio/wav")
