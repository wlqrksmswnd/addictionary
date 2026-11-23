from __future__ import annotations

import time
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.core.errors import ApiError
from app.schemas.error import ErrorResponse
from app.schemas.evaluate import EvaluateResponse
from app.services.fake_evaluator import fake_evaluate
from app.services.storage import request_temp_dir, save_upload

router = APIRouter()

_ERROR_RESPONSES = {
    400: {"model": ErrorResponse, "description": "audio 누락/빈 파일, text 누락/빈 문자열"},
    413: {"model": ErrorResponse, "description": "업로드 크기 초과"},
    500: {"model": ErrorResponse, "description": "서버 내부 오류"},
}


@router.post(
    "/evaluate",
    response_model=EvaluateResponse,
    responses=_ERROR_RESPONSES,
    summary="녹음 발음 평가",
    description=(
        "녹음 파일과 목표 문장을 받아 발음 평가 결과를 돌려준다. "
        "**현재는 고정 가짜 응답**을 반환하며 `meta.model_backend = \"fake\"` 로 구분한다."
    ),
)
async def evaluate(
    audio: Annotated[UploadFile, File(description="녹음 파일 (필수)")],
    text: Annotated[str, Form(description="평가할 문장 (필수)")],
    tmp_dir: Annotated[Path, Depends(request_temp_dir)],
) -> EvaluateResponse:
    started = time.perf_counter()
    if not text.strip():
        raise ApiError(400, "missing_text", "평가할 문장(text)이 필요합니다.")

    await save_upload(audio, tmp_dir)
    # TODO: 전처리 → G2P → 모델 → 정렬 → GOP → 오류 판별 → 점수 → 억양 파이프라인으로 교체
    return fake_evaluate(latency_ms=(time.perf_counter() - started) * 1000)
