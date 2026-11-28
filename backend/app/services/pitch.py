"""F0(pitch) 곡선 추출과 정규화. 음소 모델과 독립.

1. librosa.pyin 으로 F0 추출 (10ms 간격, 무성음은 NaN)
2. 가짜 유성음 제거: PITCH_MIN_VOICED_RUN 보다 짧게 끊긴 유성 구간, 긴 공백으로 떨어진 짧은 구간 중 평소 높이에서 크게
   벗어난 것(잡음·숨소리). 실제 발화에 붙어 있는 낮은 목소리(문장 끝 하강 등)는 지우지 않는다
3. 반음 단위로 변환 후 유성음 평균을 빼서 화자 간 목소리 높이 차이 제거 → 0 = 그 사람의 평균 높이
4. 무성음 처리: interpolate(유성음 사이 선형 보간, 앞뒤 무성음은 잘라냄. PITCH_MAX_INTERP_GAP_SEC 보다 긴 공백은
   잇지 않고 잘라냄) 또는 drop(무성음 프레임 제외)
5. 유성음이 없거나 너무 짧으면 예외 대신 사유 코드(no_voiced / too_short)를 돌려준다

참고: librosa.pyin 은 첫 호출에서 numba 컴파일로 수 초가 걸린다(이후 호출은 빠름).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from app.core.config import Settings, get_settings
from app.core.constants import HOP_LENGTH, HOP_SEC, SAMPLE_RATE

PitchReason = Literal["no_voiced", "too_short"]


@dataclass(frozen=True)
class PitchCurve:
    reason: PitchReason | None
    times: np.ndarray = field(default_factory=lambda: np.zeros(0))  # 초
    semitones: np.ndarray = field(default_factory=lambda: np.zeros(0))  # 화자 평균 기준 반음
    voiced_sec: float = 0.0
    mean_hz: float | None = None  # 빼낸 유성음 평균 높이 (참고용)

    @property
    def ok(self) -> bool:
        return self.reason is None

    def __len__(self) -> int:
        return len(self.semitones)


def extract_f0(waveform: np.ndarray, sample_rate: int = SAMPLE_RATE,
               settings: Settings | None = None) -> tuple[np.ndarray, np.ndarray]:
    """(times[초], f0[Hz, 무성음은 NaN]). 10ms 간격."""
    import librosa  # 무거운 import 는 필요할 때만

    s = settings or get_settings()
    if sample_rate != SAMPLE_RATE:
        raise ValueError(f"sample_rate must be {SAMPLE_RATE}, got {sample_rate}")
    x = np.asarray(waveform, dtype=np.float32)
    if x.ndim != 1:
        raise ValueError(f"waveform must be 1-D (mono), got shape {x.shape}")
    if len(x) < s.PITCH_FRAME_LENGTH:
        return np.zeros(0), np.zeros(0)
    f0, _, _ = librosa.pyin(
        x, fmin=s.PITCH_FMIN, fmax=s.PITCH_FMAX, sr=sample_rate,
        frame_length=s.PITCH_FRAME_LENGTH, hop_length=HOP_LENGTH,
    )
    times = np.arange(len(f0)) * HOP_SEC
    return times, f0.astype(np.float64)


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """True 가 이어진 구간 [(시작, 끝), ...] (끝은 포함 안 함)."""
    edges = np.flatnonzero(np.diff(np.concatenate(([0], mask.astype(np.int8), [0]))))
    return list(zip(edges[0::2].tolist(), edges[1::2].tolist(), strict=True))


def clean_voiced_mask(f0: np.ndarray, settings: Settings | None = None) -> np.ndarray:
    """유성음 마스크. 아주 짧은 유성 구간과, 떨어져 있으면서 평소 높이에서 크게 벗어난 짧은 구간을 뺀다."""
    s = settings or get_settings()
    voiced = np.isfinite(f0) & (f0 > 0)
    if s.PITCH_MIN_VOICED_RUN > 1:
        for start, end in _runs(voiced):
            if end - start < s.PITCH_MIN_VOICED_RUN:
                voiced[start:end] = False
    gap = round(s.PITCH_MAX_INTERP_GAP_SEC / HOP_SEC) if s.PITCH_MAX_INTERP_GAP_SEC > 0 else 0
    short = round(s.PITCH_ISOLATED_MAX_SEC / HOP_SEC)
    runs = _runs(voiced)
    if gap > 0 and short > 0 and len(runs) > 1:
        semi = 12.0 * np.log2(np.where(voiced, f0, 1.0))
        center = float(np.median(semi[voiced]))
        for k, (start, end) in enumerate(runs):
            left = start - runs[k - 1][1] if k > 0 else np.inf
            right = runs[k + 1][0] - end if k + 1 < len(runs) else np.inf
            isolated = left > gap and right > gap
            if isolated and end - start < short:
                if abs(float(np.median(semi[start:end])) - center) > s.PITCH_ISOLATED_OUTLIER_SEMITONES:
                    voiced[start:end] = False
    return voiced


def _keep_short_gaps(voiced: np.ndarray, lo: int, hi: int, max_gap: int) -> np.ndarray:
    """lo~hi 구간에서 남길 프레임: 유성음 + 길이 max_gap 이하인 무성음 공백(보간 대상)."""
    keep = voiced[lo:hi].copy()
    if max_gap <= 0:
        keep[:] = True
        return keep
    for start, end in _runs(~keep):
        if end - start <= max_gap:
            keep[start:end] = True
    return keep


def curve_from_f0(times: np.ndarray, f0_hz: np.ndarray, settings: Settings | None = None) -> PitchCurve:
    """F0(Hz, 무성음 NaN 또는 0 이하) → 정규화된 반음 곡선."""
    s = settings or get_settings()
    times = np.asarray(times, dtype=np.float64)
    f0 = np.asarray(f0_hz, dtype=np.float64)
    voiced = clean_voiced_mask(f0, s)
    voiced_sec = float(voiced.sum() * HOP_SEC)

    if not voiced.any():
        return PitchCurve(reason="no_voiced")
    if voiced_sec < s.PITCH_MIN_VOICED_SEC:
        return PitchCurve(reason="too_short", voiced_sec=voiced_sec)

    semi = np.full(len(f0), np.nan)
    semi[voiced] = 12.0 * np.log2(f0[voiced])
    mean = float(semi[voiced].mean())
    semi -= mean  # 목소리 높이 차이 제거

    idx = np.flatnonzero(voiced)
    if s.PITCH_UNVOICED == "interpolate":
        lo, hi = idx[0], idx[-1] + 1  # 앞뒤 무성음은 보간할 근거가 없으므로 잘라낸다
        max_gap = round(s.PITCH_MAX_INTERP_GAP_SEC / HOP_SEC) if s.PITCH_MAX_INTERP_GAP_SEC > 0 else 0
        keep = _keep_short_gaps(voiced, lo, hi, max_gap)  # 긴 공백(말을 멈춤)은 가짜 곡선으로 잇지 않는다
        t = times[lo:hi][keep]
        v = np.interp(t, times[voiced], semi[voiced])
    else:
        t, v = times[voiced], semi[voiced]
    return PitchCurve(reason=None, times=t, semitones=v, voiced_sec=voiced_sec, mean_hz=float(2 ** (mean / 12)))


def pitch_curve(waveform: np.ndarray, sample_rate: int = SAMPLE_RATE,
                settings: Settings | None = None) -> PitchCurve:
    """파형 → 정규화된 반음 곡선 (또는 사유 코드)."""
    s = settings or get_settings()
    times, f0 = extract_f0(waveform, sample_rate, s)
    if len(f0) == 0:
        return PitchCurve(reason="too_short")
    return curve_from_f0(times, f0, s)
