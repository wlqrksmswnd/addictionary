"""FastAPI 앱 진입점."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from app.api.account import router as account_router
from app.api.errors import UTF8JSONResponse, register_error_handlers
from app.api.evaluate import router as evaluate_router
from app.api.game import router as game_router
from app.api.health import router as health_router
from app.api.words import router as words_router
from app.core.config import get_settings
from app.core.constants import API_VERSION
from app.core.logging import configure_logging
from app.models.factory import preload_model
from app.services.warmup import start_warmup


@asynccontextmanager
async def lifespan(app: FastAPI):
    # G2P·pitch 등 첫 로딩을 백그라운드로 미리 (서버는 바로 뜨고, 실패해도 계속 동작). 상태는 /health 의 warmup_status
    app.state.warmup = start_warmup(get_settings().WARMUP_ON_STARTUP)
    # public/custom 모델은 시작할 때 한 번 로드해 둔다 (첫 요청이 느려지지 않게, 실패는 바로 로그로 알림)
    app.state.model_status = "not_loaded"
    if get_settings().MODEL_PRELOAD:
        app.state.model_status = await run_in_threadpool(preload_model)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    app = FastAPI(title="Pronunciation Evaluation API", version=API_VERSION,
                  default_response_class=UTF8JSONResponse, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials="*" not in settings.CORS_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    app.include_router(health_router)
    app.include_router(evaluate_router)
    app.include_router(game_router)
    app.include_router(words_router)
    app.include_router(account_router)
    return app


app = create_app()
