from fastapi import APIRouter, Request

from app.core.config import get_settings
from app.core.constants import API_VERSION

router = APIRouter()


@router.get("/health")
def health(request: Request) -> dict[str, str]:
    """version 은 docs/api_schema.md 의 스키마 버전과 같다. 기대보다 낮으면 예전 코드로 뜬 서버다
    (예: Docker 이미지를 --build 없이 다시 띄운 경우).
    model_status: mock / ready(로드됨) / error(로드 실패, 원인은 서버 로그) / not_loaded(MODEL_PRELOAD=false)."""
    return {"status": "ok", "version": API_VERSION, "model_backend": get_settings().MODEL_BACKEND,
            "model_status": getattr(request.app.state, "model_status", "not_loaded")}
