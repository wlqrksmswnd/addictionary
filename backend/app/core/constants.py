"""고정 규약 상수.

CLAUDE.md의 '고정 규약 (바꾸지 말 것)'을 코드로 옮긴 것이다.
모델 학습 팀(Colab)과 공유하는 계약이므로 임의로 수정하지 않는다.
설정으로 바꿀 수 있는 임계값·기준값은 여기 두지 말고 app/core/config.py 또는 configs/ 에 둔다.
"""

from __future__ import annotations

from typing import Final

# API 버전 = docs/api_schema.md 의 스키마 버전. 스키마를 바꾸면 함께 올린다 (/health, /docs 에 표시)
API_VERSION: Final[str] = "0.14.0"

# ---------------------------------------------------------------------------
# 음소 집합: ARPAbet 39개(강세 숫자 제외) + blank
# ---------------------------------------------------------------------------
BLANK_TOKEN: Final[str] = "<blank>"
BLANK_INDEX: Final[int] = 0

# 인덱스 1~39. 순서가 모델 출력 차원의 순서이므로 절대 바꾸지 않는다.
ARPABET_PHONEMES: Final[tuple[str, ...]] = (
    "AA", "AE", "AH", "AO", "AW", "AY", "B", "CH", "D", "DH",
    "EH", "ER", "EY", "F", "G", "HH", "IH", "IY", "JH", "K",
    "L", "M", "N", "NG", "OW", "OY", "P", "R", "S", "SH",
    "T", "TH", "UH", "UW", "V", "W", "Y", "Z", "ZH",
)

# 인덱스 0 = blank, 1~39 = ARPAbet
PHONEMES: Final[tuple[str, ...]] = (BLANK_TOKEN, *ARPABET_PHONEMES)
NUM_PHONEMES: Final[int] = len(PHONEMES)  # 40

PHONEME_TO_INDEX: Final[dict[str, int]] = {p: i for i, p in enumerate(PHONEMES)}
INDEX_TO_PHONEME: Final[dict[int, str]] = dict(enumerate(PHONEMES))

# ARPAbet 모음 15개 (이중모음, ER 포함). 나머지 24개는 자음
VOWELS: Final[frozenset[str]] = frozenset({
    "AA", "AE", "AH", "AO", "AW", "AY", "EH", "ER", "EY", "IH", "IY", "OW", "OY", "UH", "UW",
})

# ---------------------------------------------------------------------------
# 오디오 규약
# ---------------------------------------------------------------------------
SAMPLE_RATE: Final[int] = 16_000  # Hz
NUM_CHANNELS: Final[int] = 1  # 모노
AUDIO_DTYPE: Final[str] = "float32"

# ---------------------------------------------------------------------------
# 멜 스펙트로그램 규약
# ---------------------------------------------------------------------------
WIN_LENGTH: Final[int] = 400  # 25ms @ 16kHz
HOP_LENGTH: Final[int] = 160  # 10ms @ 16kHz
N_MELS: Final[int] = 80
WIN_SEC: Final[float] = WIN_LENGTH / SAMPLE_RATE  # 0.025
HOP_SEC: Final[float] = HOP_LENGTH / SAMPLE_RATE  # 0.010
# 로그 멜 + 발화 단위 평균/분산 정규화(CMVN)를 적용한다.
# TODO(USER): n_fft, 윈도우 함수(hann 등), fmin/fmax, log 오프셋(eps)은 규약에 없다.
#             학습 팀 전처리 코드와 동일한 값으로 맞춰야 하므로 확인 후 추가할 것.

# ---------------------------------------------------------------------------
# 모델 출력 규약
# ---------------------------------------------------------------------------
MODEL_SUBSAMPLING: Final[int] = 2  # 입력 프레임 2개당 출력 1개 (T' = T // 2)
MODEL_FRAME_SEC: Final[float] = HOP_SEC * MODEL_SUBSAMPLING  # 0.020


def model_output_length(num_input_frames: int) -> int:
    """멜 프레임 수 T에 대한 모델 출력 프레임 수 T' = T // 2."""
    return num_input_frames // MODEL_SUBSAMPLING
