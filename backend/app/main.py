"""FastAPI 앱 진입점."""

from fastapi import FastAPI

from app.api.health import router as health_router

app = FastAPI(title="Pronunciation Evaluation API", version="0.1.0")
app.include_router(health_router)
