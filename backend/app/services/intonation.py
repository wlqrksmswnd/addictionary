"""억양 비교: 사용자와 기준 음성의 반음 곡선을 DTW 로 정렬해 거리·점수를 낸다. 음소 모델과 독립.

- 기본: FastDTW (fastdtw 패키지, 반경 INTONATION_FASTDTW_RADIUS). **근사** 알고리즘이라 정확한 DTW
  거리보다 크거나 같다(정확한 최적 경로를 못 찾을 수 있음).
- 비교용(설정으로 점수에도 사용 가능): Sakoe-Chiba band 제약 DTW (직접 구현). band 안에서는 정확하다.
  두 방식의 실행 시간은 scripts/bench_dtw.py 로 직접 비교한다 (FastDTW 가 항상 빠르지는 않다).
- 주의: 제약 없는 DTW(FastDTW 포함)는 한쪽 곡선의 한 점에 오래 머무는 과도한 시간 늘이기로 서로 다른 억양도
  꽤 가깝게 맞출 수 있다(예: 계속 내려가는 억양을 '올라갔다 내려오는' 억양의 뒷부분에만 맞춤). band 는 이를 막는다.
- 점수: 거리 / 정렬 경로 길이(= 스텝당 평균 반음 차이)를 INTONATION_DIST_BEST~WORST 로 선형 환산.
- 응답 곡선: DTW 경로를 따라 서로 대응하는 점을 짝지어 길이를 맞추고, 최대 INTONATION_CURVE_MAX_POINTS 개로 줄인다.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

from app.core.config import Settings, get_settings
from app.schemas.evaluate import IntonationResult, PitchPoint
from app.services.pitch import PitchCurve, PitchReason, pitch_curve

Reference = Literal["native", "tts"]
Path = list[tuple[int, int]]


@dataclass(frozen=True)
class DtwResult:
    distance: float  # 경로 위 |x_i - y_j| 합 (반음)
    path: Path

    @property
    def normalized(self) -> float:
        """경로 1스텝당 평균 거리 (반음)."""
        return self.distance / len(self.path)


# ---------------------------------------------------------------------------
# DTW
# ---------------------------------------------------------------------------
def dtw_fast(x: np.ndarray, y: np.ndarray, radius: int) -> DtwResult:
    """FastDTW (근사)."""
    from fastdtw import fastdtw

    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    distance, path = fastdtw(x, y, radius=radius, dist=lambda a, b: abs(a - b))
    return DtwResult(float(distance), [(int(i), int(j)) for i, j in path])


def dtw_band(x: np.ndarray, y: np.ndarray, band: int | None) -> DtwResult:
    """Sakoe-Chiba band 제약 DTW. 대각선은 길이 비율(m/n)에 맞춰 기울이고, 그 주변 ±band 칸만 계산한다.
    band=None 이면 제약 없는 정확한 DTW."""
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    n, m = len(x), len(y)
    if n == 0 or m == 0:
        raise ValueError("empty curve")

    inf = np.inf
    cost = np.full((n + 1, m + 1), inf)
    cost[0, 0] = 0.0
    lo = np.zeros(n, dtype=np.int64)
    hi = np.zeros(n, dtype=np.int64)
    for i in range(n):
        if band is None:
            lo[i], hi[i] = 0, m
        else:
            center = i * (m - 1) / max(n - 1, 1)
            lo[i] = max(0, int(np.floor(center - band)))
            hi[i] = min(m, int(np.ceil(center + band)) + 1)
        d = np.abs(x[i] - y[lo[i]:hi[i]])
        prev = cost[i]  # 위 행 (i-1)
        row = cost[i + 1]
        # 대각/위 에서 오는 값은 벡터로, 왼쪽(같은 행)은 순서대로 누적
        best_up = np.minimum(prev[lo[i]:hi[i]], prev[lo[i] + 1:hi[i] + 1])
        for k, j in enumerate(range(lo[i], hi[i])):
            row[j + 1] = d[k] + min(best_up[k], row[j])
    if not np.isfinite(cost[n, m]):
        raise ValueError("band too narrow to connect the curves")

    # 역추적
    path: Path = []
    i, j = n, m
    while (i, j) != (0, 0):
        path.append((i - 1, j - 1))
        steps = ((cost[i - 1, j - 1], i - 1, j - 1), (cost[i - 1, j], i - 1, j), (cost[i, j - 1], i, j - 1))
        _, i, j = min(steps, key=lambda s: s[0])
    path.reverse()
    return DtwResult(float(cost[n, m]), path)


def compute_dtw(x: np.ndarray, y: np.ndarray, settings: Settings | None = None) -> DtwResult:
    """설정(INTONATION_DTW_METHOD)에 따른 DTW."""
    s = settings or get_settings()
    if s.INTONATION_DTW_METHOD == "fastdtw":
        return dtw_fast(x, y, s.INTONATION_FASTDTW_RADIUS)
    if s.INTONATION_DTW_METHOD == "band":
        # 대각선을 길이 비율로 기울이므로 길이 차이가 커도 연결된다 (조건: 2*band+1 >= 길이 비율)
        return dtw_band(x, y, s.INTONATION_DTW_BAND)
    raise ValueError(f"unknown INTONATION_DTW_METHOD: {s.INTONATION_DTW_METHOD!r}")


def compare_dtw_methods(x: np.ndarray, y: np.ndarray, settings: Settings | None = None,
                        exact: bool = False) -> dict[str, tuple[DtwResult, float]]:
    """같은 입력에 FastDTW / band DTW (/ 제약 없는 정확한 DTW) 를 모두 돌려 {이름: (결과, 초)} 를 돌려준다."""
    import time

    s = settings or get_settings()
    runs = {
        "fastdtw": lambda: dtw_fast(x, y, s.INTONATION_FASTDTW_RADIUS),
        "band": lambda: dtw_band(x, y, s.INTONATION_DTW_BAND),
    }
    if exact:
        runs["exact"] = lambda: dtw_band(x, y, None)
    out = {}
    for name, fn in runs.items():
        t0 = time.perf_counter()
        res = fn()
        out[name] = (res, time.perf_counter() - t0)
    return out


# ---------------------------------------------------------------------------
# 점수 / 응답 조립
# ---------------------------------------------------------------------------
def distance_to_score(normalized_distance: float, best: float, worst: float) -> float:
    """스텝당 평균 거리(반음) → 0~100. best 이하 100, worst 이상 0, 사이 선형."""
    if worst <= best:
        raise ValueError(f"INTONATION_DIST_WORST ({worst}) must be greater than INTONATION_DIST_BEST ({best})")
    return float(np.clip((worst - normalized_distance) / (worst - best) * 100.0, 0.0, 100.0))


def counts_toward_total(reference: Reference) -> bool:
    """원어민 녹음 기준일 때만 총점에 반영. TTS 기준은 참고용."""
    if reference not in ("native", "tts"):
        raise ValueError(f"reference must be 'native' or 'tts', got {reference!r}")
    return reference == "native"


def aligned_curves(user: PitchCurve, ref: PitchCurve, path: Path,
                   max_points: int) -> tuple[list[PitchPoint], list[PitchPoint]]:
    """DTW 경로를 따라 대응점을 짝지은 두 곡선 (같은 길이, 최대 max_points). i 번째 점끼리 서로 대응한다."""
    picks = np.unique(np.linspace(0, len(path) - 1, num=min(max_points, len(path))).round().astype(int))
    u, r = [], []
    for k in picks:
        i, j = path[k]
        u.append(PitchPoint(t=round(float(user.times[i]), 3), semitone=round(float(user.semitones[i]), 2)))
        r.append(PitchPoint(t=round(float(ref.times[j]), 3), semitone=round(float(ref.semitones[j]), 2)))
    return u, r


@dataclass(frozen=True)
class IntonationOutcome:
    result: IntonationResult | None  # 사유 코드가 있으면 None (응답의 intonation = null)
    reason: PitchReason | None = None
    source: Literal["user", "ref"] | None = None  # 어느 쪽 곡선이 문제였는지
    dtw: DtwResult | None = None

    @property
    def ok(self) -> bool:
        return self.result is not None


def compare_curves(user: PitchCurve, ref: PitchCurve, reference: Reference,
                   settings: Settings | None = None) -> IntonationOutcome:
    s = settings or get_settings()
    counts = counts_toward_total(reference)
    for curve, source in ((user, "user"), (ref, "ref")):
        if not curve.ok:
            return IntonationOutcome(result=None, reason=curve.reason, source=source)

    dtw = compute_dtw(user.semitones, ref.semitones, s)
    score = distance_to_score(dtw.normalized, s.INTONATION_DIST_BEST, s.INTONATION_DIST_WORST)
    user_pts, ref_pts = aligned_curves(user, ref, dtw.path, s.INTONATION_CURVE_MAX_POINTS)
    result = IntonationResult(
        score=round(score, 1),
        reference=reference,
        counts_toward_total=counts,
        distance=round(dtw.distance, 3),
        user_curve=user_pts,
        ref_curve=ref_pts,
    )
    return IntonationOutcome(result=result, dtw=dtw)


def evaluate_intonation(user_waveform: np.ndarray, ref_waveform: np.ndarray, reference: Reference,
                        settings: Settings | None = None) -> IntonationOutcome:
    """파형 두 개(16kHz 모노) → 억양 비교 결과 (또는 사유 코드)."""
    s = settings or get_settings()
    return compare_curves(pitch_curve(user_waveform, settings=s), pitch_curve(ref_waveform, settings=s), reference, s)
