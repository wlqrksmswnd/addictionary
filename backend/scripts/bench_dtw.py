"""FastDTW 와 Sakoe-Chiba band DTW 의 실행 시간·거리 비교 (FastDTW 가 항상 빠른지 직접 확인).

실행: python -m scripts.bench_dtw [--repeat 3] [--lengths 100 300 1000 3000]

- 입력: 10ms 간격 반음 곡선을 흉내낸 무작위 곡선 한 쌍 (y 는 x 를 시간 늘이기 + 잡음). 길이 100 = 1초.
- exact: 제약 없는 정확한 DTW (근사 오차 기준). O(n*m) 이라 긴 곡선에서는 생략.
- 거리 오차: (방법의 거리 - exact 거리) / exact 거리. FastDTW 는 근사라 0 이상, band 는 band 가 최적 경로를
  포함하면 0.
"""

from __future__ import annotations

import argparse
import statistics
import time

import numpy as np

from app.core.config import get_settings
from app.services.intonation import dtw_band, dtw_fast

EXACT_MAX_LEN = 1000


def make_pair(n: int, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    x = np.cumsum(rng.normal(0, 0.15, n))  # 천천히 움직이는 억양 곡선
    x -= x.mean()
    m = int(n * 1.25)  # 25% 느리게 말함
    warp = np.linspace(0, n - 1, m) + 3 * np.sin(np.linspace(0, 3 * np.pi, m))  # 지역적인 속도 변화
    y = np.interp(np.clip(warp, 0, n - 1), np.arange(n), x) + rng.normal(0, 0.2, m)
    return x, y - y.mean()


def timed(fn, repeat: int) -> tuple[float, object]:
    times, res = [], None
    for _ in range(repeat):
        t0 = time.perf_counter()
        res = fn()
        times.append(time.perf_counter() - t0)
    return statistics.median(times), res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--lengths", type=int, nargs="+", default=[100, 300, 1000, 3000])
    args = ap.parse_args()
    s = get_settings()

    try:
        import fastdtw._fastdtw  # noqa: F401
        impl = "C 확장"
    except ImportError:
        impl = "순수 Python (C 확장 없음)"
    print(f"FastDTW radius={s.INTONATION_FASTDTW_RADIUS} [{impl}], band 반폭={s.INTONATION_DTW_BAND}, "
          f"반복 {args.repeat}회 중앙값")
    print(f"{'길이(초)':>10} {'FastDTW':>10} {'band':>10} {'exact':>10} {'빠른 쪽':>10} "
          f"{'Fast 오차':>10} {'band 오차':>10}")

    for n in args.lengths:
        x, y = make_pair(n)
        t_fast, r_fast = timed(lambda x=x, y=y: dtw_fast(x, y, s.INTONATION_FASTDTW_RADIUS), args.repeat)
        t_band, r_band = timed(lambda x=x, y=y: dtw_band(x, y, s.INTONATION_DTW_BAND), args.repeat)
        if n <= EXACT_MAX_LEN:
            t_exact, r_exact = timed(lambda x=x, y=y: dtw_band(x, y, None), 1)
            err_fast = f"{(r_fast.distance - r_exact.distance) / r_exact.distance:+.2%}"
            err_band = f"{(r_band.distance - r_exact.distance) / r_exact.distance:+.2%}"
            exact = f"{t_exact * 1000:.0f}ms"
        else:
            exact, err_fast, err_band = "생략", "-", "-"
        faster = "FastDTW" if t_fast < t_band else "band"
        ratio = max(t_fast, t_band) / min(t_fast, t_band)
        print(f"{n:>5}x{len(y):<4}({n / 100:.0f}s) {t_fast * 1000:>8.1f}ms {t_band * 1000:>8.1f}ms {exact:>10} "
              f"{faster:>7} x{ratio:.1f} {err_fast:>10} {err_band:>10}")


if __name__ == "__main__":
    main()
