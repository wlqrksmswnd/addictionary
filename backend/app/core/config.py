"""런타임 설정. 환경변수 또는 .env 에서 읽는다."""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, SecretStr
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

    # 앱 로그 레벨 (app.* 로거). INFO 면 /evaluate 단계별 시간이 찍힌다
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # 음소 인식 모델 구현체 선택
    MODEL_BACKEND: ModelBackend = "mock"
    # 모델을 올릴 장치: auto = CUDA 가 있으면 GPU, 없으면 CPU
    MODEL_DEVICE: Literal["auto", "cpu", "cuda"] = "auto"
    # 서버 시작 시 모델을 미리 한 번 로드할지 (public/custom). 실패해도 서버는 뜨고 /evaluate 는 503
    MODEL_PRELOAD: bool = True
    # 서버 시작 시 G2P(발음 사전)·pitch 첫 로딩을 백그라운드로 미리 할지
    # (첫 요청 6~15초 지연 방지, app/services/warmup.py). 상태는 /health 의 warmup_status
    WARMUP_ON_STARTUP: bool = True

    # --- custom: 학습 팀 체크포인트 (docs/model_contract.md) ---
    # 체크포인트 파일 경로 (상대 경로는 backend/ 기준). TorchScript(.pt) 또는 state_dict
    MODEL_CHECKPOINT_PATH: str | None = None
    # state_dict 체크포인트일 때 모델 클래스 "패키지.모듈:클래스" (TorchScript 면 비워 둔다)
    CUSTOM_MODEL_CLASS: str = ""
    # 모델 클래스 생성자 인자 (env 에서는 JSON: CUSTOM_MODEL_KWARGS='{"hidden": 256}')
    CUSTOM_MODEL_KWARGS: dict[str, Any] = {}
    # 모델 입력 종류. auto = 체크포인트 옆 export_info.json 으로 판별 (없으면 mel = 기존 규약)
    #   mel      : 정규화된 로그 멜 [1, T, 80]
    #   waveform : 16kHz 모노 float32 원본 파형 [1, N] (VAD 후, 정규화는 모델 안에서). 학습 팀 wav2vec2 내보내기
    CUSTOM_MODEL_INPUT: Literal["auto", "mel", "waveform"] = "auto"
    # export_info.json 경로 (비우면 체크포인트와 같은 폴더의 export_info.json, 상대 경로는 backend/ 기준)
    CUSTOM_EXPORT_INFO_PATH: str | None = None

    # --- public: 파이프라인 동작 확인용 공개 모델 (최종 제출용 아님) ---
    # TODO(USER): 사용할 공개 모델 확정. 기본값은 espeak IPA 음소를 내는 wav2vec2 CTC 모델(약 1.3GB, apache-2.0)
    PUBLIC_MODEL_NAME: str = "facebook/wav2vec2-lv-60-espeak-cv-ft"
    # 공개 모델 음소 → ARPAbet 39 매핑 (상대 경로는 backend/ 기준)
    PUBLIC_PHONEME_MAP_PATH: str = "data/phoneme_map_public.json"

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

    # ------------------------------------------------------------------
    # 강제 정렬 (app/services/alignment.py)
    # ------------------------------------------------------------------
    # viterbi = 직접 구현(기본), torchaudio = torchaudio.functional.forced_align (설치 버전에 있을 때만)
    ALIGN_BACKEND: Literal["viterbi", "torchaudio"] = "viterbi"

    # ------------------------------------------------------------------
    # GOP / 점수 (app/services/gop.py)
    # GOP = 구간 평균(정답 음소 로그확률) - 구간 평균(프레임별 최대 음소 로그확률), 항상 <= 0
    # ------------------------------------------------------------------
    # 프레임별 최대를 구할 때 blank 를 제외할지 ("최대 '음소' 로그확률")
    GOP_EXCLUDE_BLANK: bool = True
    # 0~100 선형 환산: GOP <= GOP_SCORE_FLOOR → 0점, GOP >= GOP_SCORE_CEIL → 100점
    # TODO(USER): 임시값 — 2026-11-28 실제 모델 + 원어민 10·사용자 녹음 10·TH→S 1개 기준 조합 B
    #   (docs/design_notes.md '실제 모델 확인 결과').
    #   실제 모델은 GOP 가 0 아니면 -5 이하로 갈려 -5 에서는 조금 어긋난 소리도 0점이 됐다 (이전 -5.0).
    #   녹음(화자·문장 종류)을 더 모아 다시 정할 것.
    GOP_SCORE_FLOOR: float = -10.0
    GOP_SCORE_CEIL: float = 0.0
    # 단어 점수 = 단어 내 음소 점수 집계
    WORD_SCORE_AGG: Literal["mean", "min"] = "mean"

    # ------------------------------------------------------------------
    # 오류 유형 판별 (app/services/errors.py)
    # 확률 비교는 GOP 와 같이 GOP_EXCLUDE_BLANK=True 면 blank 를 빼고 음소끼리 다시 정규화한 확률을 쓴다.
    # TODO(USER): 아래 판정 기준은 모두 임시값. 실제 모델 출력(정상 / 혼동 / 탈락 / 모음 삽입 녹음)으로 조정할 것.
    # ------------------------------------------------------------------
    # 상대 경로는 backend/ 기준
    CONFUSIONS_PATH: str = "data/confusions.json"
    CORRECTIONS_PATH: str = "data/corrections.json"
    # 치환: 음소 구간에서 (혼동 후보 평균 확률 - 정답 평균 확률) 이 이 값 이상이면 substitution
    SUBSTITUTION_MIN_PROB_DIFF: float = 0.4  # TODO(USER) 임시값 (조합 B, 이전 0.2). TH→S 는 차이 0.99 라 그대로 잡힘
    # 탈락: 정렬 구간이 이 길이(초) 이하이고 ...
    DELETION_MAX_SEC: float = 0.04  # TODO(USER) 임시값
    # ... 정답 음소 평균 확률이 이 값 미만이고, 구간이 blank 나 이웃 음소로 설명되면 deletion.
    #     확률은 치환·GOP 와 같은 값 (GOP_EXCLUDE_BLANK=True 면 blank 를 뺀 음소 확률)
    DELETION_MAX_PROB: float = 0.3  # TODO(USER) 임시값
    # 탈락을 판정할 음소 범위: 단어 끝 자음만 / 자음 전체 / 전체
    DELETION_SCOPE: Literal["word_final_consonant", "consonant", "any"] = "consonant"  # TODO(USER) 임시값
    # 삽입: 정렬상 blank 인 구간에서 한 모음의 확률이 이 값 이상으로 ...
    INSERTION_MIN_PROB: float = 0.5  # TODO(USER) 임시값
    # ... 이 길이(초) 이상 연속되면 insertion
    INSERTION_MIN_SEC: float = 0.06  # TODO(USER) 임시값
    # 삽입이 감지된 단어의 점수에서 삽입 1개당 빼는 점수. 1 이상이어야 삽입이 있는 단어가 100점이 되지 않는다
    # (1 미만이면 소수점 반올림으로 100.0 이 될 수 있음)
    INSERTION_PENALTY: float = Field(10.0, ge=1.0, le=100.0)  # TODO(USER) 임시값
    # error_type 이 null 인데 음소 점수가 이 값 미만이면 corrections.json 의 low_score 일반 안내 문구를 tip 에 넣는다
    LOW_SCORE_TIP_THRESHOLD: float = Field(50.0, ge=0.0, le=100.0)  # TODO(USER) 임시값

    # ------------------------------------------------------------------
    # pitch / 억양 (app/services/pitch.py, app/services/intonation.py). 음소 모델과 독립
    # ------------------------------------------------------------------
    # pyin 탐색 범위(Hz). 성인 남성 약 85~180, 여성 약 165~255, 아이는 400 이상까지 → 여유를 둔 일반적인 말소리 범위
    PITCH_FMIN: float = 65.0
    PITCH_FMAX: float = 600.0
    # pyin 분석 창(샘플). 64ms @16kHz — 65Hz(주기 15ms)를 여러 주기 담을 수 있는 길이. 홉은 10ms(160) 고정
    PITCH_FRAME_LENGTH: int = 1024
    # 무성음(NaN) 처리: interpolate = 유성음 사이 구간 선형 보간(앞뒤 무성음은 잘라냄), drop = 무성음 프레임 제외
    PITCH_UNVOICED: Literal["interpolate", "drop"] = "interpolate"
    # 유성음 프레임 합계가 이 길이(초) 미만이면 사유 코드 too_short (전부 무성음이면 no_voiced)
    PITCH_MIN_VOICED_SEC: float = 0.3  # TODO(USER) 임시값
    # 가짜 유성음 제거 (2026-11-28, 실제 녹음에서 잡음·숨소리가 유성음으로 잡혀 억양 점수 0 이 된 사례)
    # TODO(USER): 임시값. 실제 녹음을 더 모아 다시 볼 것
    #   - 이 프레임 수(10ms 단위)보다 짧게 끊긴 유성 구간은 무성음으로 본다 (1 이면 끔)
    PITCH_MIN_VOICED_RUN: int = Field(5, ge=1)
    #   - 앞뒤가 긴 공백(PITCH_MAX_INTERP_GAP_SEC 초과) 또는 녹음 끝으로 떨어져 있는 이 길이(초) 미만의 유성 구간이
    #     그 사람의 평소 높이(유성음 중앙값)에서 PITCH_ISOLATED_OUTLIER_SEMITONES 넘게 벗어나면 잡음으로 보고 뺀다.
    #     (탐색 하한 65Hz 에 붙은 값을 일괄로 지우면 낮은 남성 목소리의 실제 문장 끝 하강까지 지워져서 이 방식을 쓴다)
    PITCH_ISOLATED_MAX_SEC: float = 0.2
    PITCH_ISOLATED_OUTLIER_SEMITONES: float = 6.0
    #   - interpolate 일 때 이 길이(초)보다 긴 무성음 공백은 보간하지 않고 잘라낸다 (말을 멈춘 구간을 가짜 곡선으로
    #     잇지 않도록). 0 이하면 모두 보간(예전 동작)
    PITCH_MAX_INTERP_GAP_SEC: float = 0.3

    # 점수에 쓰는 DTW: fastdtw(기본, 근사) / band(Sakoe-Chiba band 안에서 정확, 과도한 시간 늘이기를 막음)
    # TODO(USER): 원어민 음성으로 두 방식의 점수 분리도와 속도(scripts/bench_dtw.py)를 비교해 결정
    INTONATION_DTW_METHOD: Literal["fastdtw", "band"] = "fastdtw"
    # FastDTW 반경(프레임). 10ms 곡선 기준 10 = 0.1초. 근사 정확도용이며 시간 늘이기 폭을 제한하지는 않는다
    INTONATION_FASTDTW_RADIUS: int = 10
    # Sakoe-Chiba band 반폭(프레임). 대각선은 두 곡선 길이 비율에 맞춰 기울인다(말 속도 차이는 band 밖으로 안 나감)
    INTONATION_DTW_BAND: int = 30
    # 점수 환산: 정렬 경로 1스텝당 평균 거리(반음)가 BEST 이하 → 100점, WORST 이상 → 0점, 사이는 선형
    # TODO(USER): 임시값 (2026-11-28, 이전 0.2 / 1.0). 0.2 / 1.0 은 합성 신호로 잡은 값이라
    #   실제 음성은 거의 모두 0점이었다
    #   (영어 합성 음성도 46점). TTS 기준과의 거리: 영어 합성 0.63, 한국어 억양 합성 0.47, 사용자 녹음 1.1~1.5.
    #   원어민·학습자 녹음을 더 모아 다시 정할 것
    INTONATION_DIST_BEST: float = 0.5
    INTONATION_DIST_WORST: float = 2.0
    # 응답 user_curve / ref_curve 최대 점 수 (앱 그래프용)
    INTONATION_CURVE_MAX_POINTS: int = Field(100, ge=2)

    # ------------------------------------------------------------------
    # 단어 사전 (app/services/dictionary.py) — Free Dictionary API, 키 불필요
    # ------------------------------------------------------------------
    DICTIONARY_API_URL: str = "https://api.dictionaryapi.dev/api/v2/entries/en/{word}"
    DICTIONARY_TIMEOUT_SEC: float = 5.0
    # 429(호출 제한)·5xx·타임아웃일 때 재시도 횟수와 첫 대기(초, 매번 2배). Retry-After 헤더가 있으면 그 값(최대 10초)
    DICTIONARY_MAX_RETRIES: int = 2
    DICTIONARY_BACKOFF_SEC: float = 0.5
    # 사전에 없는 단어(404)를 캐시해 두는 시간. 지나면 다시 조회한다 (뜻이 있는 단어는 영구 캐시)
    DICTIONARY_NOT_FOUND_TTL_HOURS: float = 24.0  # TODO(USER) 임시값
    # 품사별로 응답에 담을 뜻 최대 개수
    DICTIONARY_MAX_DEFINITIONS: int = 3

    # ------------------------------------------------------------------
    # TTS (app/services/tts.py) — Google Cloud Text-to-Speech REST API
    # ------------------------------------------------------------------
    # API 키는 환경변수(.env)로만. 저장소·로그에 남기지 않는다. 비어 있으면 TTS 요청은 tts_not_configured 에러
    GOOGLE_TTS_API_KEY: SecretStr | None = None
    TTS_API_URL: str = "https://texttospeech.googleapis.com/v1/text:synthesize"
    TTS_VOICES_URL: str = "https://texttospeech.googleapis.com/v1/voices"
    TTS_LANGUAGE_CODE: str = "en-US"
    # TODO(USER): 목소리 확정. scripts/list_voices.py 로 실제 이름을 확인해서 넣을 것 (추측해서 넣지 않음).
    #             비워 두면 voice.name 없이 ssmlGender(MALE/FEMALE)만 보내 Google 기본 목소리를 쓴다.
    #             목소리 종류(Standard/WaveNet/Neural2/Chirp 3 HD …)마다 무료 한도·단가가 다르다 (README 참고)
    TTS_VOICE_MALE: str = ""
    TTS_VOICE_FEMALE: str = ""
    TTS_DEFAULT_VOICE: Literal["male", "female"] = "female"  # TODO(USER) 임시값
    # Google TTS 호출 타임아웃(초)
    TTS_TIMEOUT_SEC: float = 10.0
    # 5xx·타임아웃일 때만 재시도 (4xx 는 재시도해도 같은 결과)
    TTS_MAX_RETRIES: int = 1
    # 하루 Google 호출 상한 (캐시 적중은 세지 않음). 과금 방지용. 0 이면 호출 금지
    TTS_DAILY_LIMIT: int = Field(500, ge=0)  # TODO(USER) 임시값
    # 생성한 WAV 캐시 폴더 (상대 경로는 backend/ 기준). 같은 (텍스트, 목소리)는 다시 호출하지 않는다
    TTS_CACHE_DIR: str = "data/tts_cache"

    # TTS / 문장 입력 최대 단어 수
    MAX_SENTENCE_WORDS: int = Field(20, ge=1)

    # ------------------------------------------------------------------
    # 로그인 / 인증 (app/services/auth.py). 비밀값은 .env 로만 받는다
    # ------------------------------------------------------------------
    # 구글 OAuth 클라이언트 ID 목록 (env 에서는 JSON 배열). 앱 플랫폼마다(Android/iOS/Web) 다르다.
    # 토큰의 aud(대상 앱)가 이 중 하나여야 로그인된다. 비어 있으면 구글 로그인은 503 auth_not_configured
    GOOGLE_CLIENT_IDS: list[str] = []
    # 자체 JWT 서명 키 (HS256). 32자 이상 무작위 문자열. 비어 있으면 로그인·인증 API 는 503 auth_not_configured
    JWT_SECRET: SecretStr | None = None
    # 자체 JWT 유효 시간(분)
    JWT_EXPIRE_MINUTES: int = Field(60 * 24 * 7, ge=1)  # TODO(USER) 임시값 (7일, 갱신 토큰 없음)
    GOOGLE_JWKS_URL: str = "https://www.googleapis.com/oauth2/v3/certs"
    GOOGLE_TOKENINFO_URL: str = "https://oauth2.googleapis.com/tokeninfo"
    GOOGLE_TIMEOUT_SEC: float = 5.0
    # 구글 공개키(JWKS) 캐시 시간(초). 키가 바뀌면(모르는 kid) 캐시와 상관없이 다시 받는다
    GOOGLE_JWKS_CACHE_SEC: int = 3600

    # 사용자별 API 기본값
    HISTORY_DEFAULT_LIMIT: int = Field(20, ge=1)
    HISTORY_MAX_LIMIT: int = Field(100, ge=1)
    # 자주 틀리는 소리: 최근 이 개수의 평가 기록에서 집계
    WEAK_PHONEME_WINDOW: int = Field(100, ge=1)  # TODO(USER) 임시값
    # 이 횟수 미만으로 나온 음소는 순위에서 뺀다 (한두 번 틀린 것으로 '약점'이 되지 않게)
    WEAK_PHONEME_MIN_COUNT: int = Field(3, ge=1)  # TODO(USER) 임시값

    # ------------------------------------------------------------------
    # 점수 보정 (app/models/calibrator_formula.py) / 평가 파이프라인 (app/services/pipeline.py)
    # ------------------------------------------------------------------
    # formula = 수식 보정기 (score_source='formula'), model = 학습된 보정 모델 (아직 없음 → 503)
    CALIBRATOR_BACKEND: Literal["formula", "model"] = "formula"
    # 발음 점수 = W_MEAN x 음소 점수 평균 + W_MIN x 음소 점수 최솟값 (두 값의 합으로 나눠 정규화)
    # 최솟값을 섞어 '대부분 잘했지만 한 음소를 크게 틀린' 문장이 너무 높게 나오지 않게 한다
    # TODO(USER): 임시값 (조합 B, 이전 0.7 / 0.3). 0.3 이면 0점 음소 하나로 문장이 평균의 70% 로 깎였다
    SENTENCE_SCORE_W_MEAN: float = Field(0.9, ge=0.0)
    SENTENCE_SCORE_W_MIN: float = Field(0.1, ge=0.0)
    # 문장 점수에서 억양 점수 비중 (reference=native 로 counts_toward_total=true 일 때만 반영)
    INTONATION_WEIGHT: float = Field(0.2, ge=0.0, le=1.0)  # TODO(USER) 임시값

    # ------------------------------------------------------------------
    # 재녹음 판정 (app/services/validity.py)
    # TODO(USER): 모두 임시값. 실제 녹음(정상 / 다른 문장 / 중간에 멈춤)으로 분포를 본 뒤 조정할 것.
    # ------------------------------------------------------------------
    # 정렬 경로 전체(blank 포함) 프레임 평균 로그확률이 이보다 낮으면 text_mismatch
    # TODO(USER): 실제 녹음 3개와 합성 음성 기준의 임시값. 녹음을 종류별로 더 모아 다시 정할 것 (todo_user.md 0절).
    #   2026-11-28 학습 모델 기준: 맞게 읽음 -0.22 / TH→S 오류 -0.41 / 다른 문장 -1.03 (사용자 녹음),
    #   합성 음성 맞는 문장 최저 -0.75(한국어 억양) · 다른 문장 최고 -0.72 → 일부 겹침.
    #   (이전 값 -3.0 은 다른 문장을 못 거름)
    MIN_ALIGN_CONFIDENCE: float = -0.85
    # mock 모델(MODEL_BACKEND=mock)에만 쓰는 기준. mock 은 blank 프레임이 없어 음소 하나만 바꿔도(개발용
    # mock_substitutions) 짧은 문장의 평균이 약 -0.9 로 떨어진다
    # → 실제 모델 기준(-0.85)을 쓰면 오류 흉내가 재녹음이 된다.
    # 시연·개발 도구라 기존 값을 유지한다 (실제 모델 판정과 무관).
    MOCK_MIN_ALIGN_CONFIDENCE: float = -3.0
    # 발화 길이 / 정답 음소 수 (초/음소). 보통 말하기는 약 0.08~0.12
    MIN_SEC_PER_PHONEME: float = 0.03  # TODO(USER) 임시값. 미만 → too_short (문장을 다 읽지 않음)
    MAX_SEC_PER_PHONEME: float = 0.5  # TODO(USER) 임시값. 초과 → too_slow

    # ------------------------------------------------------------------
    # 최소대립쌍 말하기 게임 판정 (app/services/minimal_pair.py, POST /game/speak)
    # 두 단어(target/alternative) 점수 차이가 기준보다 작으면 heard='unclear'. 점수가 높은 쪽이 들린 단어
    # ------------------------------------------------------------------
    # 음소 수가 같은 쌍(ship/sheep): 서로 다른 위치 음소의 GOP 점수(0~100) 평균 차이
    MINIMAL_PAIR_MIN_GOP_DIFF: float = Field(15.0, ge=0.0, le=100.0)  # TODO(USER) 임시값. 실제 녹음으로 조정
    # 음소 수가 다른 쌍(card/car): 정렬 신뢰도(평균 로그확률)를 GOP 와 같은 규칙으로 0~100 환산한 점수 차이.
    # 공통 음소 프레임이 많아 차이가 작게 나오고, 짧은 단어로 들렸을 때(긴 단어의 끝 음소가 1프레임만 억지로
    # 정렬됨) 특히 작다 → GOP 기준과 따로 둔다
    MINIMAL_PAIR_MIN_CONFIDENCE_DIFF: float = Field(0.5, ge=0.0, le=100.0)  # TODO(USER) 임시값. 실제 녹음으로 조정


@lru_cache
def get_settings() -> Settings:
    return Settings()
