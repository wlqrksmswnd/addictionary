"""FastAPI 앱 진입점."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import UTF8JSONResponse, register_error_handlers
from app.api.evaluate import router as evaluate_router
from app.api.health import router as health_router
from app.api.words import router as words_router
from app.core.config import get_settings
from app.core.constants import API_VERSION
from app.core.logging import configure_logging


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    app = FastAPI(title="Pronunciation Evaluation API", version=API_VERSION,
                  default_response_class=UTF8JSONResponse)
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
    app.include_router(words_router)
    return app


app = create_app()
