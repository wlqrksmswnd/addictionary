"""CTC 강제 정렬: 정답 음소열을 가정하고 음소별 프레임 구간을 구한다 (학습 불필요).

입력은 모델 출력 로그확률 [T', 40] (0 = blank)과 정답 음소 인덱스열(1~39).
CTC 규칙: 각 음소는 1프레임 이상 차지하고, 음소 사이와 앞뒤에 blank 가 올 수 있으며,
같은 음소가 연속되면 사이에 blank 가 반드시 하나 있어야 한다.

구간은 두 가지를 제공한다.
- start_frame/end_frame: 음소로 정렬된 프레임만 (GOP 계산용)
- span_start/span_end: 음소 사이 blank 를 양쪽에 반씩 나눠 붙인 표시용 구간 (응답 start_sec/end_sec, 재생용).
  첫 음소 앞, 마지막 음소 뒤 blank(무음)는 포함하지 않는다.

동점 처리(viterbi): 정답 음소 어느 것에도 근거가 없는 프레임(잘못 발음한 구간 등)은
blank 로 정렬한다. 그러지 않으면 이웃 음소가 그 프레임을 가져가 멀쩡한 이웃 점수까지 깎인다.

백엔드
- viterbi (기본): 직접 구현한 동적 계획법
- torchaudio: torchaudio.functional.forced_align (설치된 버전에 있을 때만, 향후 제거될 수 있음)
두 백엔드는 같은 AlignmentResult 를 돌려준다.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Literal

import numpy as np
import torch
from torch import Tensor

from app.core.config import Settings, get_settings
from app.core.constants import BLANK_INDEX, INDEX_TO_PHONEME, MODEL_FRAME_SEC, NUM_PHONEMES

AlignBackend = Literal["viterbi", "torchaudio"]

# 정확히 동점인 경로 중 blank 프레임이 많은 쪽을 고르기 위한 아주 작은 보너스 (실제 확률 차이에는 영향 없음)
BLANK_TIE_BONUS = 1e-6


class AlignmentError(ValueError):
    """정렬 불가 (프레임 수가 음소열을 담기에 부족 등)."""


@dataclass(frozen=True)
class PhonemeSegment:
    index: int  # 정답 음소열에서의 위치
    phoneme_id: int
    start_frame: int  # 포함, 음소로 정렬된 프레임
    end_frame: int  # 미포함
    mean_log_prob: float  # 구간 내 정답 음소 평균 로그확률
    span_start: int  # 표시용 구간 (사이 blank 포함)
    span_end: int

    @property
    def phoneme(self) -> str:
        return INDEX_TO_PHONEME[self.phoneme_id]

    @property
    def num_frames(self) -> int:
        return self.end_frame - self.start_frame

    @property
    def start_sec(self) -> float:
        """표시용 시작 시각 (span_start)."""
        return frames_to_sec(self.span_start)

    @property
    def end_sec(self) -> float:
        """표시용 끝 시각 (span_end)."""
        return frames_to_sec(self.span_end)


@dataclass(frozen=True)
class AlignmentResult:
    segments: list[PhonemeSegment]
    frame_labels: list[int]  # 프레임별 정렬된 클래스 (0 = blank)
    path_log_probs: list[float]  # 프레임별 정렬 경로 로그확률
    backend: str

    @property
    def num_frames(self) -> int:
        return len(self.frame_labels)

    @property
    def confidence(self) -> float:
        """정렬 경로 전체(blank 포함) 프레임 평균 로그확률. 정답 문장과 안 맞을수록 낮다."""
        return float(np.mean(self.path_log_probs))


def frames_to_sec(frame: int | float) -> float:
    """모델 출력 프레임 → 초 (프레임당 0.02초). 부동소수 잡음 제거를 위해 마이크로초 단위로 반올림."""
    return round(frame * MODEL_FRAME_SEC, 6)


def min_frames_required(targets: Sequence[int]) -> int:
    """CTC 로 targets 를 정렬하는 데 필요한 최소 프레임 수 = 음소 수 + 연속 중복 수."""
    repeats = sum(1 for a, b in pairwise(targets) if a == b)
    return len(targets) + repeats


def _validate(log_probs: Tensor, targets: Sequence[int]) -> np.ndarray:
    if log_probs.dim() != 2 or log_probs.shape[1] != NUM_PHONEMES:
        raise ValueError(f"log_probs must have shape [T', {NUM_PHONEMES}], got {tuple(log_probs.shape)}")
    if not targets:
        raise ValueError("targets must not be empty")
    bad = [t for t in targets if not 1 <= t < NUM_PHONEMES]
    if bad:
        raise ValueError(f"target indices must be in 1..{NUM_PHONEMES - 1} (no blank): {bad}")
    need = min_frames_required(targets)
    if log_probs.shape[0] < need:
        raise AlignmentError(f"{log_probs.shape[0]} frames cannot hold {len(targets)} phonemes (need {need})")
    return log_probs.detach().to(torch.float64).cpu().numpy()


def _build(lp: np.ndarray, targets: Sequence[int], token_of_frame: np.ndarray,
           frame_labels: np.ndarray, backend: str) -> AlignmentResult:
    """token_of_frame[t] = 정렬된 정답 음소 위치(blank 프레임은 -1)."""
    bounds = []
    for k in range(len(targets)):
        frames = np.flatnonzero(token_of_frame == k)
        bounds.append((int(frames[0]), int(frames[-1]) + 1))

    # 표시용 경계: 이웃 음소 사이 blank 구간의 가운데
    cuts = [(bounds[k - 1][1] + bounds[k][0]) // 2 for k in range(1, len(bounds))]
    segments = []
    for k, (target, (start, end)) in enumerate(zip(targets, bounds, strict=True)):
        segments.append(PhonemeSegment(
            index=k, phoneme_id=int(target), start_frame=start, end_frame=end,
            mean_log_prob=float(lp[start:end, target].mean()),
            span_start=start if k == 0 else cuts[k - 1],
            span_end=end if k == len(bounds) - 1 else cuts[k],
        ))
    path = lp[np.arange(len(frame_labels)), frame_labels]
    return AlignmentResult(
        segments=segments,
        frame_labels=[int(x) for x in frame_labels],
        path_log_probs=[float(x) for x in path],
        backend=backend,
    )


def _viterbi(lp: np.ndarray, targets: Sequence[int]) -> AlignmentResult:
    # 확장열: [blank, y1, blank, y2, ..., yN, blank] — 홀수 위치가 음소
    ext = np.zeros(2 * len(targets) + 1, dtype=np.int64)
    ext[1::2] = targets
    n_frames, n_states = lp.shape[0], len(ext)
    emit = lp[:, ext].copy()  # [T, S]
    emit[:, 0::2] += BLANK_TIE_BONUS  # 정확한 동점에서만 blank 가 이기도록

    # s-2 → s 건너뛰기: s 가 음소이고 직전 음소와 다를 때만 (같으면 사이에 blank 필수)
    can_skip = np.zeros(n_states, dtype=bool)
    can_skip[3::2] = ext[3::2] != ext[1:-2:2]

    neg = -np.inf
    alpha = np.full(n_states, neg)
    alpha[0] = emit[0, 0]
    alpha[1] = emit[0, 1]
    back = np.zeros((n_frames, n_states), dtype=np.int8)  # 0=유지, 1=s-1 에서, 2=s-2 에서

    for t in range(1, n_frames):
        stay = alpha
        step = np.concatenate(([neg], alpha[:-1]))
        skip = np.where(can_skip, np.concatenate(([neg, neg], alpha[:-2])), neg)
        cand = np.stack([stay, step, skip])
        back[t] = cand.argmax(axis=0)
        alpha = cand.max(axis=0) + emit[t]

    # 끝은 마지막 음소 또는 마지막 blank
    s = n_states - 1 if alpha[n_states - 1] >= alpha[n_states - 2] else n_states - 2
    if not np.isfinite(alpha[s]):
        raise AlignmentError("no valid CTC path")

    states = np.empty(n_frames, dtype=np.int64)
    for t in range(n_frames - 1, -1, -1):
        states[t] = s
        # int() 필수: back 은 int8 이라 그대로 빼면 numpy 2 규칙상 s 가 int8 로 바뀌어 상태 번호 128 이상
        # (정답 음소 64개 이상)에서 OverflowError 가 난다
        s -= int(back[t, s])

    token_of_frame = np.where(states % 2 == 1, states // 2, -1)
    return _build(lp, targets, token_of_frame, ext[states], "viterbi")


def _torchaudio(lp: np.ndarray, targets: Sequence[int]) -> AlignmentResult:
    try:
        import torchaudio.functional as F

        forced_align, merge_tokens = F.forced_align, F.merge_tokens
    except (ImportError, AttributeError) as e:
        raise RuntimeError(
            "ALIGN_BACKEND=torchaudio 이지만 설치된 torchaudio 에 forced_align 이 없습니다. viterbi 를 사용하세요."
        ) from e

    labels, scores = forced_align(
        torch.from_numpy(lp).to(torch.float32)[None],
        torch.tensor([list(targets)], dtype=torch.int32),
        blank=BLANK_INDEX,
    )
    labels = labels[0].numpy()
    spans = merge_tokens(torch.from_numpy(labels), scores[0], blank=BLANK_INDEX)
    if len(spans) != len(targets):
        raise AlignmentError(f"torchaudio returned {len(spans)} spans for {len(targets)} targets")

    token_of_frame = np.full(len(labels), -1, dtype=np.int64)
    for k, span in enumerate(spans):
        token_of_frame[span.start:span.end] = k
    return _build(lp, targets, token_of_frame, labels.astype(np.int64), "torchaudio")


def forced_align(log_probs: Tensor, targets: Sequence[int], backend: AlignBackend | None = None,
                 settings: Settings | None = None) -> AlignmentResult:
    """
    Args:
        log_probs: [T', 40] 로그확률 (PhonemeModel.predict 출력)
        targets: 정답 음소 인덱스열 (1~39). G2P 음소를 PHONEME_TO_INDEX 로 바꾼 것
        backend: None 이면 설정 ALIGN_BACKEND

    Raises:
        AlignmentError: 프레임 수가 부족해 정렬할 수 없음
    """
    lp = _validate(log_probs, targets)
    backend = backend or (settings or get_settings()).ALIGN_BACKEND
    if backend == "viterbi":
        return _viterbi(lp, targets)
    if backend == "torchaudio":
        return _torchaudio(lp, targets)
    raise ValueError(f"unknown align backend: {backend!r}")
