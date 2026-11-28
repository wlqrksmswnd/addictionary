import numpy as np
import pytest

from app.core.config import get_settings
from app.services.pitch import curve_from_f0, extract_f0, pitch_curve
from tests.pitch_utils import SR, rise_fall, voice


def _set(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# curve_from_f0 (pyin 없이 빠르게)
# ---------------------------------------------------------------------------
def test_semitones_relative_to_voiced_mean():
    times = np.arange(100) * 0.01
    f0 = np.full(100, 200.0)
    f0[50:] = 400.0  # 한 옥타브 위
    c = curve_from_f0(times, f0)
    assert c.ok
    assert np.allclose(c.semitones[:50], -6) and np.allclose(c.semitones[50:], 6)
    assert c.semitones.mean() == pytest.approx(0)
    assert c.mean_hz == pytest.approx(np.sqrt(200 * 400))


def test_same_shape_different_voice_height_gives_same_curve():
    times = np.arange(80) * 0.01
    shape = 3 * np.sin(np.linspace(0, np.pi, 80))
    low = curve_from_f0(times, 120 * 2 ** (shape / 12))
    high = curve_from_f0(times, 240 * 2 ** (shape / 12))
    assert np.allclose(low.semitones, high.semitones)


def test_interpolate_fills_gaps_and_trims_edges():
    times = np.arange(100) * 0.01
    f0 = np.linspace(100, 200, 100)
    f0[:10] = np.nan  # 앞 무성음
    f0[40:60] = np.nan  # 중간 무성음
    f0[90:] = 0  # 뒤 무성음 (0 도 무성음으로 취급)
    c = curve_from_f0(times, f0)
    assert c.times[0] == pytest.approx(0.10) and c.times[-1] == pytest.approx(0.89)
    assert len(c) == 80 and np.isfinite(c.semitones).all()
    assert np.all(np.diff(c.semitones) > 0)  # 선형 보간으로 단조 증가 유지


# ---------------------------------------------------------------------------
# 가짜 유성음 제거 / 긴 공백 (실제 녹음에서 억양 점수가 0 이 된 원인)
# ---------------------------------------------------------------------------
def _recording_like_f0():
    """사용자 녹음 재현: 앞 12프레임은 잡음이 탐색 하한(65Hz)에 붙은 가짜 유성음,
    약 1초 쉬고 실제 발화(내려가는 억양)."""
    times = np.arange(300) * 0.01
    f0 = np.full(300, np.nan)
    f0[30:42] = 65.0  # 가짜 유성음 (PITCH_FMIN 에 고정)
    f0[135:300] = np.linspace(140, 105, 165)  # 실제 발화
    return times, f0


def test_isolated_low_noise_is_not_voiced():
    times, f0 = _recording_like_f0()
    c = curve_from_f0(times, f0)
    assert c.times[0] == pytest.approx(1.35)  # 실제 발화부터 시작 (가짜 구간과 1초 공백이 없음)
    assert np.all(np.diff(c.semitones) < 0)  # 가짜 상승 없이 내려가는 억양 그대로


def test_low_voice_attached_to_speech_is_kept():
    """낮은 남성 목소리가 문장 끝에서 탐색 하한(65Hz)까지 내려가도 발화에 붙어 있으면 지우지 않는다."""
    times = np.arange(150) * 0.01
    f0 = np.full(150, np.nan)
    f0[10:120] = np.linspace(120, 66, 110)
    f0[120:140] = 65.0  # 하한에 붙은 실제 문장 끝 하강
    c = curve_from_f0(times, f0)
    assert c.times[-1] == pytest.approx(1.39) and len(c) == 130


def test_isolated_short_word_near_usual_pitch_is_kept():
    """쉼 뒤의 짧은 단어(평소 높이 근처)는 떨어져 있어도 지우지 않는다."""
    times = np.arange(200) * 0.01
    f0 = np.full(200, np.nan)
    f0[0:15] = 115.0  # 짧은 단어 (0.15초)
    f0[80:200] = 110.0
    c = curve_from_f0(times, f0)
    assert c.times[0] == pytest.approx(0.0)


def test_isolation_off_keeps_old_behavior(monkeypatch):
    _set(monkeypatch, PITCH_ISOLATED_MAX_SEC=0, PITCH_MAX_INTERP_GAP_SEC=0)
    times, f0 = _recording_like_f0()
    c = curve_from_f0(times, f0)
    assert c.times[0] == pytest.approx(0.30)  # 예전: 가짜 유성음부터 시작해
    assert c.semitones[11] < c.semitones[60] - 5  # 1초 공백을 이어 붙인 가짜 상승 곡선


def test_short_voiced_run_is_removed():
    times = np.arange(100) * 0.01
    f0 = np.full(100, np.nan)
    f0[5:8] = 300.0  # 3프레임짜리 튀는 값 (PITCH_MIN_VOICED_RUN 5 미만)
    f0[20:80] = 150.0
    c = curve_from_f0(times, f0)
    assert c.times[0] == pytest.approx(0.20) and np.allclose(c.semitones, 0)


def test_long_gap_is_cut_short_gap_is_interpolated():
    times = np.arange(200) * 0.01
    f0 = np.full(200, np.nan)
    f0[0:50] = 120.0
    f0[60:100] = 140.0  # 0.1초 쉼 → 보간
    f0[150:200] = 160.0  # 0.5초 쉼 (> 0.3초) → 잘라냄
    c = curve_from_f0(times, f0)
    assert len(c) == 50 + 10 + 40 + 50
    assert np.diff(c.times).max() == pytest.approx(0.51)  # 긴 공백 자리에서 시각이 건너뜀
    assert np.isfinite(c.semitones).all()


def test_drop_removes_unvoiced(monkeypatch):
    _set(monkeypatch, PITCH_UNVOICED="drop")
    times = np.arange(100) * 0.01
    f0 = np.full(100, 150.0)
    f0[40:60] = np.nan
    c = curve_from_f0(times, f0)
    assert len(c) == 80 and np.isfinite(c.semitones).all()
    assert c.times[40] == pytest.approx(0.60)  # 시각은 원래 값 유지


def test_all_unvoiced_is_no_voiced():
    c = curve_from_f0(np.arange(50) * 0.01, np.full(50, np.nan))
    assert c.reason == "no_voiced" and len(c) == 0


def test_too_few_voiced_frames_is_too_short(monkeypatch):
    f0 = np.full(100, np.nan)
    f0[10:30] = 150.0  # 0.2초
    assert curve_from_f0(np.arange(100) * 0.01, f0).reason == "too_short"
    _set(monkeypatch, PITCH_MIN_VOICED_SEC=0.1)
    assert curve_from_f0(np.arange(100) * 0.01, f0).ok


# ---------------------------------------------------------------------------
# pyin (실제 추출)
# ---------------------------------------------------------------------------
def test_extract_f0_follows_contour_every_10ms():
    x = voice(rise_fall, 2.0, base_hz=150)
    times, f0 = extract_f0(x)
    assert np.allclose(np.diff(times), 0.01)
    true = 150 * 2 ** (rise_fall(np.clip(times / 2.0, 0, 1)) / 12)
    ok = np.isfinite(f0)
    assert ok.mean() > 0.9
    err = 12 * np.abs(np.log2(f0[ok] / true[ok]))
    assert np.median(err) < 0.2  # 반음 0.2 이내


def test_pitch_curve_from_waveform_has_no_nan_and_zero_mean():
    c = pitch_curve(voice(rise_fall, 2.0, gaps=[(0.4, 0.5)]))
    assert c.ok and np.isfinite(c.semitones).all()
    assert abs(c.semitones.mean()) < 0.5


def test_silence_is_no_voiced():
    assert pitch_curve(np.zeros(SR * 2, dtype=np.float32)).reason == "no_voiced"


def test_short_voice_is_too_short():
    assert pitch_curve(voice(rise_fall, 0.2)).reason == "too_short"


def test_waveform_shorter_than_frame_is_too_short():
    assert pitch_curve(np.zeros(500, dtype=np.float32)).reason == "too_short"


def test_rejects_bad_input():
    with pytest.raises(ValueError):
        extract_f0(np.zeros(SR, dtype=np.float32), sample_rate=8000)
    with pytest.raises(ValueError):
        extract_f0(np.zeros((2, SR), dtype=np.float32))
