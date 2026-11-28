"""최소대립쌍 말하기 게임: POST /game/speak (docs/api_schema.md 13절).

로그인과 무관하다 (Authorization 헤더는 읽지 않고, 기록도 남기지 않는다).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.api.evaluate import _dev_inputs
from app.core.config import Settings, get_settings
from app.core.timing import StageTimer
from app.schemas.error import ErrorResponse
from app.schemas.game import GameSpeakResponse
from app.services.features import log_mel
from app.services.minimal_pair import MinimalPair, judge_pair, parse_pair
from app.services.pipeline import infer_log_probs, load_phoneme_model, preprocess
from app.services.storage import request_temp_dir, save_upload

router = APIRouter()
logger = logging.getLogger(__name__)

_ERROR_RESPONSES = {
    400: {"model": ErrorResponse,
          "description": "audio 누락/빈 파일, target·alternative 누락 또는 영어 단어 하나가 아님, 두 단어 발음이 같음"},
    413: {"model": ErrorResponse, "description": "업로드 크기 초과"},
    500: {"model": ErrorResponse, "description": "서버 내부 오류"},
    503: {"model": ErrorResponse, "description": "서버 의존성 문제 (ffmpeg·발음 사전·모델 미준비)"},
}


def _run(audio_path: Path, work_dir: Path, pair: MinimalPair, mock_transcript: str | None,
         timer: StageTimer, s: Settings) -> GameSpeakResponse:
    def respond(status: str, reason=None, heard=None, t_score=None, a_score=None) -> GameSpeakResponse:
        resp = GameSpeakResponse.model_validate({
            "status": status, "retry_reason": reason, "heard": heard,
            "target_score": t_score, "alternative_score": a_score,
            "meta": {"model_backend": s.MODEL_BACKEND, "latency_ms": round(timer.total_ms(), 1)},
        })
        logger.info("game/speak %s/%s %s%s | %s", pair.target, pair.alternative, heard or status,
                    f"({reason})" if reason else "", timer.summary())
        return resp

    with timer.stage("preprocess"):
        audio = preprocess(audio_path, work_dir, s)
    if not audio.ok:
        return respond("retry", audio.retry_reason)
    with timer.stage("features"):
        mel = log_mel(audio.waveform, settings=s)
    with timer.stage("model"):
        # mock 은 기본으로 target 을 정확히 말한 것으로 가정한다 (mock_transcript 로 바꿈)
        model = load_phoneme_model(pair.target_phonemes, s, mock_transcript)
        log_probs = infer_log_probs(model, mel, audio)
    with timer.stage("judge"):
        result = judge_pair(log_probs, pair, s)
    if result.retry_reason:
        return respond("retry", result.retry_reason)
    return respond("ok", heard=result.heard, t_score=result.target_score, a_score=result.alternative_score)


@router.post(
    "/game/speak",
    response_model=GameSpeakResponse,
    responses=_ERROR_RESPONSES,
    summary="최소대립쌍 말하기 판정",
    description=(
        "녹음과 제시 단어(target)·헷갈리는 짝(alternative)을 받아, 녹음이 어느 단어로 들렸는지 판정한다 "
        "(예: sheep / ship). 녹음 문제는 200 + status='retry'."
    ),
)
async def game_speak(
    audio: Annotated[UploadFile, File(description="녹음 파일 (필수). wav, m4a, webm, mp3")],
    target: Annotated[str, Form(description="제시 단어 (필수). 영어 단어 하나, 예: sheep")],
    alternative: Annotated[str, Form(description="헷갈리는 짝 단어 (필수). 영어 단어 하나, 예: ship")],
    tmp_dir: Annotated[Path, Depends(request_temp_dir)],
    request: Request,
) -> GameSpeakResponse:
    timer = StageTimer()
    s = get_settings()
    pair = await run_in_threadpool(parse_pair, target, alternative)  # G2P 첫 로딩이 느릴 수 있음
    mock_transcript, _ = await _dev_inputs(request)
    if s.MODEL_BACKEND != "mock":
        if mock_transcript:
            logger.warning("MODEL_BACKEND=%s: 개발용 입력 mock_transcript 무시", s.MODEL_BACKEND)
        mock_transcript = None

    with timer.stage("upload"):
        audio_path = await save_upload(audio, tmp_dir)
    return await run_in_threadpool(_run, audio_path, tmp_dir, pair, mock_transcript, timer, s)
