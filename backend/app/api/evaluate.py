from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.api.deps import OptionalUser
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.timing import StageTimer
from app.db.session import get_db
from app.schemas.error import ErrorResponse
from app.schemas.evaluate import EvaluateResponse
from app.services.pipeline import EvaluateInput, parse_mock_substitutions, run_evaluation
from app.services.storage import request_temp_dir, save_upload

router = APIRouter()
logger = logging.getLogger(__name__)

_ERROR_RESPONSES = {
    400: {"model": ErrorResponse, "description": "audio 누락/빈 파일, text 누락/빈 문자열"},
    413: {"model": ErrorResponse, "description": "업로드 크기 초과"},
    500: {"model": ErrorResponse, "description": "서버 내부 오류"},
    401: {"model": ErrorResponse,
          "description": "Authorization 헤더가 있는데 토큰이 잘못됨/만료 (헤더 없이는 로그인 없이 사용 가능)"},
    503: {"model": ErrorResponse, "description": "서버 의존성 문제 (ffmpeg·발음 사전·모델 미준비)"},
}


async def _dev_inputs(request: Request) -> tuple[str | None, str | None]:
    """[개발용] mock 모델 전용 폼 필드 mock_transcript / mock_substitutions.

    함수 인자로 선언하면 Swagger(OpenAPI)에 노출된다(FastAPI 는 multipart 폼 필드의 include_in_schema=False 를
    반영하지 않음). 앱 팀용 문서에 나오지 않도록 이미 파싱된 요청 폼에서 직접 읽는다 (README '개발' 참고).
    """
    form = await request.form()  # FastAPI 가 본문을 파싱하며 캐시해 둔 폼 (다시 읽지 않음)

    def text(name: str) -> str | None:
        value = form.get(name)
        return value if isinstance(value, str) and value.strip() else None

    return text("mock_transcript"), text("mock_substitutions")


@router.post(
    "/evaluate",
    response_model=EvaluateResponse,
    responses=_ERROR_RESPONSES,
    summary="녹음 발음 평가",
    description=(
        "녹음 파일과 목표 문장을 받아 음소별 점수·오류·교정 팁·억양 비교 결과를 돌려준다. "
        "음소 인식 모델은 서버 설정(MODEL_BACKEND)을 따르며 `meta.model_backend` 에 표시된다."
    ),
)
async def evaluate(
    audio: Annotated[UploadFile, File(description="녹음 파일 (필수). wav, m4a, webm, mp3")],
    text: Annotated[str, Form(description="평가할 문장 (필수)")],
    tmp_dir: Annotated[Path, Depends(request_temp_dir)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
    user: OptionalUser,
    reference_audio: Annotated[UploadFile | None, File(
        description="(선택) 원어민 기준 음성. 있으면 억양을 이 음성과 비교(reference=native), "
                    "없으면 같은 문장의 TTS 음성과 비교(reference=tts)")] = None,
) -> EvaluateResponse:
    timer = StageTimer()
    if not text.strip():
        raise ApiError(400, "missing_text", "평가할 문장(text)이 필요합니다.")
    mock_transcript, mock_substitutions = await _dev_inputs(request)
    if get_settings().MODEL_BACKEND == "mock":
        subs = parse_mock_substitutions(mock_substitutions)
    else:
        # 실제 모델에서는 쓰지 않는다. 실수로 보내도 평가는 막지 않고 무시한다 (형식 검사도 하지 않음)
        if mock_transcript or mock_substitutions:
            logger.warning("MODEL_BACKEND=%s: 개발용 입력 mock_transcript/mock_substitutions 무시",
                           get_settings().MODEL_BACKEND)
        mock_transcript, subs = None, None

    with timer.stage("upload"):
        audio_path = await save_upload(audio, tmp_dir)
        reference_path = None
        if reference_audio is not None and reference_audio.filename:
            ref_dir = tmp_dir / "reference"
            ref_dir.mkdir()
            try:
                reference_path = await save_upload(reference_audio, ref_dir)
            except ApiError:  # 기준 음성이 비었거나 너무 크면 억양만 포기
                reference_path = None

    inp = EvaluateInput(audio_path=audio_path, text=text, work_dir=tmp_dir, reference_path=reference_path,
                        mock_transcript=mock_transcript, mock_substitutions=subs)
    # 전처리·추론·정렬은 CPU/블로킹 작업이라 스레드풀에서 실행
    # 로그인한 경우에만 기록 저장 (Authorization: Bearer <토큰>, 없으면 평가만)
    return await run_in_threadpool(run_evaluation, inp, db, timer, None, user.id if user else None)
