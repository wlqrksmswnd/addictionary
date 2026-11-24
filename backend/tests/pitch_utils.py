"""테스트용 합성 음성: 지정한 F0 곡선(Hz)을 따르는 하모닉 신호."""

from __future__ import annotations

import numpy as np

SR = 16_000


def voice(contour, sec: float, base_hz: float = 150.0, gaps=()) -> np.ndarray:
    """contour(u) = 반음 오프셋 (u: 0~1 진행률). gaps = [(시작 u, 끝 u)] 무성 구간(무음)."""
    t = np.arange(int(sec * SR)) / SR
    u = t / sec
    f0 = base_hz * 2 ** (contour(u) / 12)
    phase = 2 * np.pi * np.cumsum(f0) / SR
    x = sum((1 / k) * np.sin(k * phase) for k in range(1, 15))
    x = 0.3 * x / np.abs(x).max()
    for a, b in gaps:
        x[(u >= a) & (u < b)] = 0.0
    return x.astype(np.float32)


def rise_fall(u):  # 평서문 비슷: 올라갔다 내려옴
    return 4 * np.sin(np.pi * u) - 2 * u


def rising(u):  # 의문문 비슷: 끝이 올라감
    return -1 + 6 * u ** 2


def falling(u):
    return 3 - 6 * u
