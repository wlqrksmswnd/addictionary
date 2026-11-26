"""PER(음소 오류율)과 음소별 혼동. greedy CTC 디코딩 → 편집 거리 정렬 → 치환/삭제/삽입 집계."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

import torch
from torch import Tensor

from .vocab import BLANK_INDEX

DEL, INS = "<del>", "<ins>"


def greedy_decode(log_probs: Tensor, lengths: Tensor) -> list[list[int]]:
    best = log_probs.argmax(dim=-1).cpu()
    out = []
    for row, n in zip(best, lengths.cpu().tolist(), strict=True):
        seq = torch.unique_consecutive(row[:n]).tolist()
        out.append([i for i in seq if i != BLANK_INDEX])
    return out


def align(ref: Sequence[str], hyp: Sequence[str]) -> list[tuple[str, str]]:
    """Levenshtein 정렬 → [(ref|<ins>, hyp|<del>), ...] (일치 포함)."""
    n, m = len(ref), len(hyp)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = i
    for j in range(m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i][j] = min(d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]), d[i - 1][j] + 1, d[i][j - 1] + 1)
    ops, i, j = [], n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and d[i][j] == d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            ops.append((ref[i - 1], hyp[j - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and d[i][j] == d[i - 1][j] + 1:
            ops.append((ref[i - 1], DEL))
            i -= 1
        else:
            ops.append((INS, hyp[j - 1]))
            j -= 1
    return ops[::-1]


class PerAccumulator:
    def __init__(self) -> None:
        self.pairs: Counter[tuple[str, str]] = Counter()
        self.ref_count: Counter[str] = Counter()
        self.n_utts = 0
        self.examples: list[dict] = []

    def add(self, ref: Sequence[str], hyp: Sequence[str], utt_id: str = "") -> None:
        self.n_utts += 1
        self.ref_count.update(ref)
        ops = align(ref, hyp)
        self.pairs.update(ops)
        if len(self.examples) < 20:
            self.examples.append({"utt_id": utt_id, "ref": " ".join(ref), "hyp": " ".join(hyp)})

    def report(self, top_k: int = 30) -> dict:
        sub = sum(c for (r, h), c in self.pairs.items() if r != h and r != INS and h != DEL)
        dele = sum(c for (r, h), c in self.pairs.items() if h == DEL)
        ins = sum(c for (r, h), c in self.pairs.items() if r == INS)
        n_ref = sum(self.ref_count.values())
        confusions = sorted(((r, h, c) for (r, h), c in self.pairs.items() if r != h), key=lambda x: -x[2])
        per_phoneme = {}
        for p, n in sorted(self.ref_count.items()):
            err = sum(c for (r, h), c in self.pairs.items() if r == p and h != p)
            per_phoneme[p] = {"count": n, "errors": err, "error_rate": round(err / n, 4)}
        return {
            "per": round((sub + dele + ins) / max(1, n_ref), 4),
            "n_utts": self.n_utts, "n_ref_phonemes": n_ref,
            "substitutions": sub, "deletions": dele, "insertions": ins,
            "top_confusions": [{"ref": r, "hyp": h, "count": c} for r, h, c in confusions[:top_k]],
            "per_phoneme": per_phoneme,
            "examples": self.examples,
        }
