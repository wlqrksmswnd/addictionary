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
        env_ignore_empty=True,  # "KEY=" 처럼 빈 값은 미설정으로 취급
        protected_namespaces=(),
    )

    # 음소 인식 모델 구현체 선택
    MODEL_BACKEND: ModelBackend = "mock"
    # public/custom 백엔드가 사용할 체크포인트 경로 (아직 미사용)
    MODEL_CHECKPOINT_PATH: str | None = None

    # MockPhonemeModel 이 정답 음소에 부여할 확률 (나머지 39개 클래스는 남은 확률을 균등 분배)
    MOCK_TARGET_PROB: float = 0.9

    # SQLAlchemy URL. 개발: sqlite:///./dev.db / 운영: mysql+pymysql://user:pw@host:3306/db
    DATABASE_URL: str = "sqlite:///./dev.db"

    # CORS 허용 origin 목록 (env 에서는 JSON 배열: CORS_ORIGINS='["http://localhost:8081"]')
    # TODO(USER): 운영 배포 시 실제 앱/웹 origin 으로 좁힐 것. 기본값 "*" 는 개발용.
    CORS_ORIGINS: list[str] = ["*"]

    # 업로드 파일 임시 저장 루트. None 이면 OS 임시 디렉터리. 요청마다 하위 디렉터리를 만들고 지운다.
    UPLOAD_TMP_DIR: str | None = None
    # 업로드 비동기 저장 시 청크 크기(바이트)
    UPLOAD_CHUNK_SIZE: int = 1024 * 1024
    # TODO(USER): 업로드 최대 크기(바이트). 녹음 최대 길이·포맷이 정해지면 설정. None = 제한 없음.
    MAX_UPLOAD_BYTES: int | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
