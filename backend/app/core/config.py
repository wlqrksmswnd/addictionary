"""런타임 설정. 환경변수 또는 .env 에서 읽는다."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ModelBackend = Literal["mock", "public", "custom"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        protected_namespaces=(),
    )

    # 음소 인식 모델 구현체 선택
    MODEL_BACKEND: ModelBackend = "mock"
    # public/custom 백엔드가 사용할 체크포인트 경로 (아직 미사용)
    MODEL_CHECKPOINT_PATH: str | None = None

    # MockPhonemeModel 이 정답 음소에 부여할 확률 (나머지 39개 클래스는 남은 확률을 균등 분배)
    MOCK_TARGET_PROB: float = 0.9

    DATABASE_URL: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
