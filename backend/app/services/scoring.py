"""정렬·GOP·재녹음 판정 결과를 응답 스키마의 words[] / phonemes[] 로 조립한다.

흐름: 길이 비율 확인 → 강제 정렬 → 정렬 신뢰도 확인 → 음소별 GOP·점수 → 단어별 묶기
오류 판별(error_type, tip)은 다음 단계에서 채운다. 지금은 heard = expected, error_type = tip = null.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from torch import Tensor

from app.core.config import Settings, get_settings
from app.core.constants import PHONEME_TO_INDEX
from app.schemas.evaluate import PhonemeResult, RetryReason, WordResult
from app.services.alignment import AlignmentError, AlignmentResult, forced_align, frames_to_sec
from app.services.g2p import G2PResult
from app.services.gop import PhonemeGop, aggregate_word_score, compute_gops
from app.services.grouping import group_by_word
from app.services.validity import ValidityResult, check_alignment, check_duration


@dataclass(frozen=True)
class PhonemeEvaluation:
    validity: ValidityResult
    words: list[WordResult] | None = None  # retry 면 None
    alignment: AlignmentResult | None = None
    gops: list[PhonemeGop] | None = None

    @property
    def status(self) -> Literal["ok", "retry"]:
        return self.validity.status

    @property
    def retry_reason(self) -> RetryReason | None:
        return self.validity.retry_reason


def build_words(g2p: G2PResult, alignment: AlignmentResult, gops: list[PhonemeGop],
                time_offset_sec: float = 0.0, settings: Settings | None = None) -> list[WordResult]:
    """
    Args:
        time_offset_sec: 음소 시각에 더할 값. 무음 제거로 잘라낸 앞부분(AudioResult.trim_start_sec)을
            넣으면 시각이 원본 녹음 기준이 된다.
    """
    s = settings or get_settings()
    if len(alignment.segments) != len(g2p.phonemes) or len(gops) != len(g2p.phonemes):
        raise ValueError("alignment/gops do not match G2P phoneme sequence")

    phonemes = [
        PhonemeResult(
            expected=seg.phoneme,
            heard=seg.phoneme,  # 오류 판별 전: 정답대로 들린 것으로 둔다
            start_sec=round(time_offset_sec + seg.start_sec, 3),
            end_sec=round(time_offset_sec + seg.end_sec, 3),
            gop=round(g.gop, 4),
            score=round(g.score, 1),
            error_type=None,
            tip=None,
        )
        for seg, g in zip(alignment.segments, gops)
    ]

    words = []
    for group in group_by_word([w.word for w in g2p.words], phonemes, g2p.phoneme_to_word):
        score = aggregate_word_score([p.score for p in group.items], s.WORD_SCORE_AGG)
        words.append(WordResult(
            word=group.word,
            score=round(score, 1),
            # TODO(USER): 임시 정의(1 - 점수/100). 점수 보정 단계(보정 모델/수식)에서 교체할 것.
            error_prob=round(1.0 - score / 100.0, 3),
            phonemes=group.items,
        ))
    return words


def evaluate_phonemes(log_probs: Tensor, g2p: G2PResult, speech_sec: float | None = None,
                      time_offset_sec: float = 0.0, settings: Settings | None = None) -> PhonemeEvaluation:
    """
    Args:
        log_probs: PhonemeModel.predict 출력 [T', 40]
        g2p: 정답 문장의 G2P 결과
        speech_sec: 발화 길이(초). None 이면 T' x 0.02
        time_offset_sec: build_words 참고
    """
    s = settings or get_settings()
    if not g2p.phonemes:
        raise ValueError("G2P result has no phonemes (empty sentence)")

    speech_sec = frames_to_sec(log_probs.shape[0]) if speech_sec is None else speech_sec
    reason, ratio = check_duration(speech_sec, len(g2p.phonemes), s)
    if reason:
        return PhonemeEvaluation(ValidityResult(reason, sec_per_phoneme=ratio))

    targets = [PHONEME_TO_INDEX[p] for p in g2p.phonemes]
    try:
        alignment = forced_align(log_probs, targets, settings=s)
    except AlignmentError:
        # 길이 기준을 느슨하게 설정해 프레임이 음소 수보다 적은 경우
        return PhonemeEvaluation(ValidityResult("too_short", sec_per_phoneme=ratio))

    reason, conf = check_alignment(alignment, s)
    validity = ValidityResult(reason, sec_per_phoneme=ratio, confidence=conf)
    if reason:
        return PhonemeEvaluation(validity, alignment=alignment)

    gops = compute_gops(log_probs, alignment, s)
    words = build_words(g2p, alignment, gops, time_offset_sec, s)
    return PhonemeEvaluation(validity, words=words, alignment=alignment, gops=gops)
