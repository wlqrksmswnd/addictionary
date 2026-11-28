"""정렬·GOP·재녹음 판정 결과를 응답 스키마의 words[] / phonemes[] 로 조립한다.

흐름: 길이 비율 확인 → 강제 정렬 → 정렬 신뢰도 확인 → 음소별 GOP·점수 → 오류 판별(치환·탈락·삽입, 교정 문구)
→ 단어별 묶기.
- 삽입 음소는 앞 음소의 단어에 넣는다. 단어 점수 = 정답 음소 점수 집계 − INSERTION_PENALTY x 삽입 수
  (삽입이 있으면 100점이 되지 않고, error_prob 도 0 이 되지 않는다).
- 오류 유형이 null 인데 점수가 LOW_SCORE_TIP_THRESHOLD 미만인 음소는 corrections.json 의 low_score 안내를 tip 에 넣는다.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from typing import Literal

from torch import Tensor

from app.core.config import Settings, get_settings
from app.core.constants import PHONEME_TO_INDEX
from app.core.timing import StageTimer, maybe_stage
from app.schemas.evaluate import PhonemeResult, RetryReason, WordResult
from app.services.alignment import AlignmentError, AlignmentResult, forced_align, frames_to_sec
from app.services.errors import ErrorReport, detect_errors, load_corrections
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
    errors: ErrorReport | None = None

    @property
    def status(self) -> Literal["ok", "retry"]:
        return self.validity.status

    @property
    def retry_reason(self) -> RetryReason | None:
        return self.validity.retry_reason


def build_words(g2p: G2PResult, alignment: AlignmentResult, gops: list[PhonemeGop],
                time_offset_sec: float = 0.0, settings: Settings | None = None,
                errors: ErrorReport | None = None) -> list[WordResult]:
    """
    Args:
        time_offset_sec: 음소 시각에 더할 값. 무음 제거로 잘라낸 앞부분(AudioResult.trim_start_sec)을
            넣으면 시각이 원본 녹음 기준이 된다.
        errors: detect_errors 결과. None 이면 오류 판별 없이 heard = expected, error_type = tip = null.
    """
    s = settings or get_settings()
    n = len(g2p.phonemes)
    if len(alignment.segments) != n or len(gops) != n or (errors and len(errors.judgements) != n):
        raise ValueError("alignment/gops/errors do not match G2P phoneme sequence")

    def sec(frame_sec: float) -> float:
        return round(time_offset_sec + frame_sec, 3)

    # 시간 순서대로 (항목 dict, 단어 인덱스) 목록을 만든다. 삽입은 해당 음소 바로 뒤.
    insertions = sorted(errors.insertions, key=lambda i: i.start_frame) if errors else []
    items: list[tuple[dict, int]] = []

    def add_insertions(after: int) -> None:
        for ins in insertions:
            if ins.after_index == after:
                items.append(({
                    "expected": None, "heard": ins.phoneme,
                    "start_sec": sec(ins.start_sec), "end_sec": sec(ins.end_sec),
                    "gop": None, "score": 0.0, "error_type": "insertion", "tip": ins.tip,
                }, ins.word_index))

    corrections = load_corrections(s) if errors else None
    add_insertions(-1)
    for k, (seg, g) in enumerate(zip(alignment.segments, gops, strict=True)):
        j = errors.judgements[k] if errors else None
        score = round(g.score, 1)
        tip = j.tip if j else None
        if j and j.error_type is None and score < s.LOW_SCORE_TIP_THRESHOLD:
            tip = corrections.low_score_tip(seg.phoneme)  # 유형은 모르지만 점수가 낮음
        items.append(({
            "expected": seg.phoneme,
            "heard": j.heard if j else seg.phoneme,
            "start_sec": sec(seg.start_sec), "end_sec": sec(seg.end_sec),
            "gop": round(g.gop, 4), "score": score,
            "error_type": j.error_type if j else None,
            "tip": tip,
        }, g2p.phoneme_to_word[k]))
        add_insertions(k)

    # 표시용 구간이 삽입 구간과 겹치지 않도록 이웃 음소 구간을 잘라 낸다
    for (a, _), (b, _) in pairwise(items):
        if a["end_sec"] > b["start_sec"]:
            if b["error_type"] == "insertion":
                a["end_sec"] = b["start_sec"]
            else:
                b["start_sec"] = a["end_sec"]

    phonemes = [PhonemeResult(**d) for d, _ in items]
    words = []
    for group in group_by_word([w.word for w in g2p.words], phonemes, [w for _, w in items]):
        scored = [p.score for p in group.items if p.error_type != "insertion"]
        n_insertions = len(group.items) - len(scored)
        score = aggregate_word_score(scored, s.WORD_SCORE_AGG) - s.INSERTION_PENALTY * n_insertions
        score = max(0.0, score)
        words.append(WordResult(
            word=group.word,
            score=round(score, 1),
            # TODO(USER): 임시 정의(1 - 점수/100). 점수 보정 단계(보정 모델/수식)에서 교체할 것.
            error_prob=round(1.0 - score / 100.0, 3),
            phonemes=group.items,
        ))
    return words


def evaluate_phonemes(log_probs: Tensor, g2p: G2PResult, speech_sec: float | None = None,
                      time_offset_sec: float = 0.0, settings: Settings | None = None,
                      timer: StageTimer | None = None) -> PhonemeEvaluation:
    """
    Args:
        log_probs: PhonemeModel.predict 출력 [T', 40]
        g2p: 정답 문장의 G2P 결과
        speech_sec: 발화 길이(초). None 이면 T' x 0.02
        time_offset_sec: build_words 참고
        timer: 주면 alignment / gop / errors / assemble 단계 시간을 기록한다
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
        with maybe_stage(timer, "alignment"):
            alignment = forced_align(log_probs, targets, settings=s)
    except AlignmentError:
        # 길이 기준을 느슨하게 설정해 프레임이 음소 수보다 적은 경우
        return PhonemeEvaluation(ValidityResult("too_short", sec_per_phoneme=ratio))

    reason, conf = check_alignment(alignment, s)
    validity = ValidityResult(reason, sec_per_phoneme=ratio, confidence=conf)
    if reason:
        return PhonemeEvaluation(validity, alignment=alignment)

    with maybe_stage(timer, "gop"):
        gops = compute_gops(log_probs, alignment, s)
    with maybe_stage(timer, "errors"):
        errors = detect_errors(log_probs, alignment, g2p, s)
    with maybe_stage(timer, "assemble"):
        words = build_words(g2p, alignment, gops, time_offset_sec, s, errors=errors)
    return PhonemeEvaluation(validity, words=words, alignment=alignment, gops=gops, errors=errors)
