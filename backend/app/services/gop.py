"""GOP (Goodness of Pronunciation) 와 0~100 점수 환산 (학습 불필요).

GOP = 구간 평균(정답 음소 로그확률) - 구간 평균(프레임별 최대 음소 로그확률)
- 정답 음소가 매 프레임 가장 확률 높은 음소이면 0, 다른 음소가 우세할수록 음수로 커진다.
- 정렬 구간은 alignment.forced_align 결과를 쓴다.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import torch
from torch import Tensor

from app.core.config import Settings, get_settings
from app.core.constants import BLANK_INDEX
from app.services.alignment import AlignmentResult, PhonemeSegment


@dataclass(frozen=True)
class PhonemeGop:
    gop: float  # <= 0
    score: float  # 0~100
    target_mean: float  # 구간 평균 정답 음소 로그확률
    best_mean: float  # 구간 평균 프레임별 최대 음소 로그확률


def phoneme_gop(log_probs: Tensor, segment: PhonemeSegment, exclude_blank: bool = True) -> tuple[float, float, float]:
    """(gop, target_mean, best_mean)."""
    seg = log_probs[segment.start_frame:segment.end_frame].to(torch.float64)
    if seg.shape[0] == 0:
        raise ValueError(f"empty segment for phoneme #{segment.index}")
    candidates = seg.clone()
    if exclude_blank:
        candidates[:, BLANK_INDEX] = -torch.inf
    target_mean = float(seg[:, segment.phoneme_id].mean())
    best_mean = float(candidates.max(dim=1).values.mean())
    return min(0.0, target_mean - best_mean), target_mean, best_mean


def gop_to_score(gop: float, floor: float, ceil: float) -> float:
    """선형 환산: gop <= floor → 0, gop >= ceil → 100."""
    if ceil <= floor:
        raise ValueError(f"GOP_SCORE_CEIL ({ceil}) must be greater than GOP_SCORE_FLOOR ({floor})")
    return float(min(100.0, max(0.0, (gop - floor) / (ceil - floor) * 100.0)))


def compute_gops(log_probs: Tensor, alignment: AlignmentResult, settings: Settings | None = None) -> list[PhonemeGop]:
    s = settings or get_settings()
    out = []
    for seg in alignment.segments:
        gop, target_mean, best_mean = phoneme_gop(log_probs, seg, s.GOP_EXCLUDE_BLANK)
        out.append(PhonemeGop(
            gop=gop, score=gop_to_score(gop, s.GOP_SCORE_FLOOR, s.GOP_SCORE_CEIL),
            target_mean=target_mean, best_mean=best_mean,
        ))
    return out


def aggregate_word_score(scores: Sequence[float], method: Literal["mean", "min"]) -> float:
    if not scores:
        raise ValueError("word has no phoneme scores")
    if method == "mean":
        return float(sum(scores) / len(scores))
    if method == "min":
        return float(min(scores))
    raise ValueError(f"unknown WORD_SCORE_AGG: {method!r}")
