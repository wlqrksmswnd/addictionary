"""최소대립쌍 말하기 게임 판정 (POST /game/speak): 녹음이 target / alternative 중 어느 단어로 들렸는지.

흐름: 두 단어 G2P → 같은 로그확률에 각각 강제 정렬 → 두 단어 점수 비교.
- 음소 수가 같은 쌍(ship/sheep, light/right): 서로 다른 위치 음소들의 GOP 점수(0~100, gop.gop_to_score)를
  각 단어의 정렬 구간에서 계산해 평균. 기준은 MINIMAL_PAIR_MIN_GOP_DIFF.
- 음소 수가 다른 쌍(card/car, 끝 자음 유무): 정렬 신뢰도(AlignmentResult.confidence, 프레임 평균 로그확률)를
  같은 GOP→0~100 규칙으로 환산해 비교. 기준은 MINIMAL_PAIR_MIN_CONFIDENCE_DIFF.
- 점수가 높은 쪽이 들린 단어. 차이가 기준보다 작으면 'unclear'.
- 재녹음: 정렬 불가(프레임 부족) → too_short, 두 단어 모두 정렬 신뢰도가 재녹음 기준(validity.min_align_confidence)
  미만이면 text_mismatch (둘 다 아닌 다른 말). 단어 하나라 /evaluate 의 초/음소 길이 검사(too_slow)는 하지 않는다
  (길게 끈 'sheep' 이 재녹음이 되면 안 됨).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from torch import Tensor

from app.core.config import Settings, get_settings
from app.core.constants import PHONEME_TO_INDEX
from app.core.errors import ApiError
from app.schemas.evaluate import RetryReason
from app.schemas.game import HeardWord
from app.services.alignment import AlignmentError, AlignmentResult, forced_align
from app.services.dictionary import WORD_PATTERN
from app.services.g2p import G2PResourceError, sentence_to_phonemes
from app.services.gop import gop_to_score, phoneme_gop
from app.services.validity import min_align_confidence

Method = Literal["gop", "confidence"]


@dataclass(frozen=True)
class PairJudgement:
    retry_reason: RetryReason | None
    heard: HeardWord | None = None
    target_score: float | None = None
    alternative_score: float | None = None
    method: Method | None = None  # 로그용


@dataclass(frozen=True)
class MinimalPair:
    target: str
    alternative: str
    target_phonemes: list[str]
    alternative_phonemes: list[str]


def _word_phonemes(word: str, field: str) -> list[str]:
    w = word.strip()
    if not WORD_PATTERN.match(w):
        raise ApiError(400, "invalid_request",
                       f"{field} 에는 영어 단어 하나(알파벳, 아포스트로피, 하이픈, 최대 64자)를 넣어 주세요.")
    try:
        phonemes = sentence_to_phonemes(w).phonemes
    except G2PResourceError as e:
        raise ApiError(503, "service_unavailable", "발음 사전을 불러올 수 없습니다. 관리자에게 문의해 주세요.") from e
    if not phonemes:
        raise ApiError(400, "invalid_request", f"{field} 의 발음을 알 수 없습니다.")
    return phonemes


def parse_pair(target: str, alternative: str) -> MinimalPair:
    """두 단어 검사 + G2P. 잘못된 단어·같은 발음은 400 invalid_request, 발음 사전 문제는 503."""
    t_ph = _word_phonemes(target, "target")
    a_ph = _word_phonemes(alternative, "alternative")
    if t_ph == a_ph:
        raise ApiError(400, "invalid_request", "target 과 alternative 의 발음이 같아 구별할 수 없습니다.")
    return MinimalPair(target.strip(), alternative.strip(), t_ph, a_ph)


def _align(log_probs: Tensor, phonemes: list[str], s: Settings) -> AlignmentResult:
    return forced_align(log_probs, [PHONEME_TO_INDEX[p] for p in phonemes], settings=s)


def _gop_score(log_probs: Tensor, alignment: AlignmentResult, positions: list[int], s: Settings) -> float:
    scores = []
    for k in positions:
        gop, _, _ = phoneme_gop(log_probs, alignment.segments[k], s.GOP_EXCLUDE_BLANK)
        scores.append(gop_to_score(gop, s.GOP_SCORE_FLOOR, s.GOP_SCORE_CEIL))
    return sum(scores) / len(scores)


def judge_pair(log_probs: Tensor, pair: MinimalPair, settings: Settings | None = None) -> PairJudgement:
    s = settings or get_settings()
    try:
        t_align = _align(log_probs, pair.target_phonemes, s)
        a_align = _align(log_probs, pair.alternative_phonemes, s)
    except AlignmentError:
        return PairJudgement("too_short")

    floor = min_align_confidence(s)
    if t_align.confidence < floor and a_align.confidence < floor:
        return PairJudgement("text_mismatch")

    method: Method
    if len(pair.target_phonemes) == len(pair.alternative_phonemes):
        method = "gop"
        diff = [k for k, (a, b) in enumerate(zip(pair.target_phonemes, pair.alternative_phonemes, strict=True))
                if a != b]
        t_score = _gop_score(log_probs, t_align, diff, s)
        a_score = _gop_score(log_probs, a_align, diff, s)
        threshold = s.MINIMAL_PAIR_MIN_GOP_DIFF
    else:
        method = "confidence"
        t_score = gop_to_score(t_align.confidence, s.GOP_SCORE_FLOOR, s.GOP_SCORE_CEIL)
        a_score = gop_to_score(a_align.confidence, s.GOP_SCORE_FLOOR, s.GOP_SCORE_CEIL)
        threshold = s.MINIMAL_PAIR_MIN_CONFIDENCE_DIFF

    t_score, a_score = round(t_score, 1), round(a_score, 1)
    if abs(t_score - a_score) < threshold:
        heard: HeardWord = "unclear"
    else:
        heard = "target" if t_score > a_score else "alternative"
    return PairJudgement(None, heard=heard, target_score=t_score, alternative_score=a_score, method=method)
