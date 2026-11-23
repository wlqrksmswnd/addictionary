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

    # ------------------------------------------------------------------
    # 오디오 전처리 (app/services/audio.py)
    # ------------------------------------------------------------------
    FFMPEG_PATH: str = "ffmpeg"
    FFPROBE_PATH: str = "ffprobe"
    FFMPEG_TIMEOUT_SEC: float = 30.0
    # 허용 컨테이너. ffprobe format_name 목록에 이 이름이 있으면 통과 (m4a 는 mp4 계열 전체 포함)
    ALLOWED_AUDIO_FORMATS: list[str] = ["wav", "m4a", "webm", "mp3"]
    # 발화(무음 제거 후 음성 구간) 최소 길이 → 미만이면 retry_reason=too_short
    AUDIO_MIN_SEC: float = 0.3
    # 녹음 최대 길이 → 초과하면 retry_reason=too_long
    AUDIO_MAX_SEC: float = 30.0

    # VAD: auto = webrtcvad 가 import 되면 webrtc, 아니면 energy
    VAD_BACKEND: Literal["auto", "webrtc", "energy"] = "auto"
    VAD_FRAME_MS: Literal[10, 20, 30] = 30
    # TODO(USER): 아래 VAD 값들은 실제 녹음(한국인 학습자, 폰 마이크)으로 튜닝 필요. 현재는 출발점.
    VAD_AGGRESSIVENESS: int = 2  # webrtcvad 모드 0~3 (클수록 엄격)
    VAD_MIN_SPEECH_FRAMES: int = 3  # 연속 음성 프레임이 이 이상이어야 발화로 인정 (잡음 튐 무시)
    VAD_PADDING_SEC: float = 0.1  # 잘라낼 때 발화 앞뒤로 남길 여유
    ENERGY_VAD_THRESHOLD_DBFS: float = -40.0  # energy VAD: 프레임 RMS 가 이 값 초과면 음성

    # ------------------------------------------------------------------
    # 로그 멜 (app/services/features.py)
    # 윈도우 400 / 홉 160 / 80 bins 는 constants.py 고정 규약. 아래는 규약에 없는 세부값.
    # TODO(USER): 학습 팀(Colab) 전처리 코드와 반드시 동일하게 맞출 것. 현재는 torchaudio 기본값.
    # ------------------------------------------------------------------
    MEL_N_FFT: int = 400
    MEL_CENTER: bool = True  # True: T = 1 + N // 160, False: T = 1 + (N - 400) // 160
    MEL_F_MIN: float = 0.0
    MEL_F_MAX: float | None = None  # None = sample_rate / 2
    MEL_LOG_EPS: float = 1e-6  # log(mel + eps)
    MEL_NORM_EPS: float = 1e-5  # (x - mean) / (std + eps)

    # ------------------------------------------------------------------
    # G2P (app/services/g2p.py)
    # ------------------------------------------------------------------
    # NLTK 데이터 위치. None 이면 NLTK 기본 경로(~/nltk_data 등). 없으면 자동 다운로드한다.
    NLTK_DATA_DIR: str | None = None
    NLTK_AUTO_DOWNLOAD: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
