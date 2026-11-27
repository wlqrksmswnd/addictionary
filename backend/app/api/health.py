from typing import Any

from fastapi import APIRouter, Request

from app.core.config import get_settings
from app.core.constants import API_VERSION

router = APIRouter()


def is_ready(model_status: str, warmup_status: str) -> bool:
    """요청을 바로(첫 요청 지연 없이) 처리할 수 있는지: 모델이 준비됐고(mock 포함) warm-up 이 끝났거나 꺼져 있음."""
    return model_status in ("mock", "ready") and warmup_status in ("ready", "disabled")


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    """version 은 docs/api_schema.md 의 스키마 버전과 같다. 기대보다 낮으면 예전 코드로 뜬 서버다
    (예: Docker 이미지를 --build 없이 다시 띄운 경우).
    model_status: mock / ready(로드됨) / error(로드 실패, 원인은 서버 로그) / not_loaded(MODEL_PRELOAD=false).
    warmup_status: G2P·pitch 첫 로딩 상태. loading(진행 중, 요청은 받지만 첫 요청이 느릴 수 있음) / ready /
    error(일부 실패, 원인은 서버 로그. 해당 기능은 첫 요청에서 다시 시도) / disabled(WARMUP_ON_STARTUP=false).
    ready: 준비 완료 여부 (true/false). 모델 로드·무음 추론과 G2P 등 warm-up 이 모두 끝났으면 true.
    false 여도 status 는 ok(서버는 동작) — loading 이면 잠시 뒤 true, error 면 서버 로그 확인."""
    warmup = getattr(request.app.state, "warmup", None)
    model_status = getattr(request.app.state, "model_status", "not_loaded")
    warmup_status = warmup.status if warmup is not None else "disabled"
    return {"status": "ok", "version": API_VERSION, "model_backend": get_settings().MODEL_BACKEND,
            "model_status": model_status, "warmup_status": warmup_status,
            "ready": is_ready(model_status, warmup_status)}
