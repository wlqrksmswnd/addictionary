from fastapi import APIRouter

from app.core.config import get_settings
from app.core.constants import API_VERSION

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    """version 은 docs/api_schema.md 의 스키마 버전과 같다. 기대보다 낮으면 예전 코드로 뜬 서버다
    (예: Docker 이미지를 --build 없이 다시 띄운 경우)."""
    return {"status": "ok", "version": API_VERSION, "model_backend": get_settings().MODEL_BACKEND}
