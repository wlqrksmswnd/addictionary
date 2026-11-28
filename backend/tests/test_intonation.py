import numpy as np
import pytest
from pydantic import ValidationError

from app.core.config import get_settings
from app.schemas.evaluate import IntonationResult, PitchPoint
from app.services.intonation import (
    compare_curves,
    compare_dtw_methods,
    counts_toward_total,
    distance_to_score,
    dtw_band,
    dtw_fast,
)
from app.services.pitch import PitchCurve, pitch_curve
from tests.pitch_utils import falling, rise_fall, rising, voice

SAME = 95.0  # 같은 억양이면 이 이상
DIFFERENT = 60.0  # 다른 억양이면 이 이하


@pytest.fixture(autouse=True)
def _synthetic_score_range(monkeypatch):
    """이 파일의 점수 컷(SAME 95, DIFFERENT 60 등)은 합성 신호 기준으로 잡은 값(BEST 0.2 / WORST 1.0)이다.
    곡선 비교(pitch → DTW)가 같은 억양과 다른 억양을 구분하는지 보는 테스트라 그 기준을 고정한다.
    실제 음성용 기본값(0.5 / 2.0)은 test_pitch.py · test_intonation_real_defaults 에서 따로 확인한다."""
    monkeypatch.setenv("INTONATION_DIST_BEST", "0.2")
    monkeypatch.setenv("INTONATION_DIST_WORST", "1.0")
    get_settings.cache_clear()


def _set(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    get_settings.cache_clear()


@pytest.fixture(scope="module")
def curves():
    """pyin 은 느리므로 모듈 단위로 한 번만 추출."""
    return {
        "ref": pitch_curve(voice(rise_fall, 2.0)),
        "same": pitch_curve(voice(rise_fall, 2.0)),
        "slow": pitch_curve(voice(rise_fall, 3.0)),  # 1.5배 느리게
        "fast": pitch_curve(voice(rise_fall, 1.4)),  # 0.7배
        "high_voice": pitch_curve(voice(rise_fall, 2.0, base_hz=225)),  # 7반음 높은 목소리
        "pause": pitch_curve(voice(rise_fall, 2.0, gaps=[(0.45, 0.55)])),  # 중간에 쉼
        "rising": pitch_curve(voice(rising, 2.0)),  # 끝을 올림 (의문문 억양)
        "falling": pitch_curve(voice(falling, 2.0)),  # 계속 내림
        "flat": pitch_curve(voice(lambda u: 0 * u, 2.0)),  # 단조로움
    }


def score(curves, name, reference="native"):
    return compare_curves(curves[name], curves["ref"], reference).result.score


# ---------------------------------------------------------------------------
# 요청된 테스트
# ---------------------------------------------------------------------------
def test_same_voice_scores_very_high(curves):
    assert score(curves, "same") >= 99.0


@pytest.mark.parametrize("name", ["slow", "fast", "high_voice", "pause"])
def test_same_intonation_with_different_speed_or_voice_stays_high(curves, name):
    assert score(curves, name) >= SAME


@pytest.mark.parametrize("name", ["rising", "falling", "flat"])
def test_different_intonation_scores_low(curves, name):
    s = score(curves, name)
    assert s <= DIFFERENT
    assert s <= min(score(curves, n) for n in ["slow", "fast", "high_voice", "pause"]) - 35


@pytest.mark.parametrize("name", ["rising", "flat"])
def test_clearly_different_intonation_scores_very_low(curves, name):
    assert score(curves, name) <= 20


def test_too_short_or_unvoiced_returns_reason_not_error():
    ok = pitch_curve(voice(rise_fall, 2.0))
    silent = pitch_curve(np.zeros(32000, dtype=np.float32))
    short = pitch_curve(voice(rise_fall, 0.2))

    out = compare_curves(silent, ok, "native")
    assert (out.result, out.reason, out.source) == (None, "no_voiced", "user")
    out = compare_curves(ok, short, "native")
    assert (out.result, out.reason, out.source) == (None, "too_short", "ref")
    assert not out.ok


# ---------------------------------------------------------------------------
# 응답 형태
# ---------------------------------------------------------------------------
def test_curves_aligned_same_length_and_downsampled(curves):
    r = compare_curves(curves["slow"], curves["ref"], "native").result
    assert len(r.user_curve) == len(r.ref_curve) <= get_settings().INTONATION_CURVE_MAX_POINTS
    for pts in (r.user_curve, r.ref_curve):
        ts = [p.t for p in pts]
        assert ts == sorted(ts)  # DTW 경로를 따르므로 시각이 되돌아가지 않음
    assert r.user_curve[-1].t > r.ref_curve[-1].t  # 느린 쪽이 더 길다


def test_short_curves_are_not_upsampled():
    c = PitchCurve(reason=None, times=np.arange(30) * 0.01, semitones=np.sin(np.arange(30) / 5))
    r = compare_curves(c, c, "native").result
    assert len(r.user_curve) == 30


def test_max_points_from_settings(monkeypatch, curves):
    _set(monkeypatch, INTONATION_CURVE_MAX_POINTS=20)
    r = compare_curves(curves["same"], curves["ref"], "native").result
    assert len(r.user_curve) == len(r.ref_curve) <= 20


@pytest.mark.parametrize("reference, counts", [("native", True), ("tts", False)])
def test_reference_type_sets_counts_toward_total(curves, reference, counts):
    r = compare_curves(curves["same"], curves["ref"], reference).result
    assert r.reference == reference and r.counts_toward_total is counts
    assert counts_toward_total(reference) is counts


def test_invalid_reference():
    with pytest.raises(ValueError):
        counts_toward_total("human")


def test_schema_requires_equal_curve_lengths():
    p = PitchPoint(t=0.0, semitone=0.0)
    with pytest.raises(ValidationError):
        IntonationResult(score=50, reference="native", counts_toward_total=True, distance=1.0,
                         user_curve=[p, p], ref_curve=[p])


# ---------------------------------------------------------------------------
# DTW
# ---------------------------------------------------------------------------
def _brute_dtw(x, y):
    n, m = len(x), len(y)
    c = np.full((n + 1, m + 1), np.inf)
    c[0, 0] = 0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            c[i, j] = abs(x[i - 1] - y[j - 1]) + min(c[i - 1, j - 1], c[i - 1, j], c[i, j - 1])
    return c[n, m]


def test_exact_dtw_matches_brute_force():
    rng = np.random.default_rng(0)
    for _ in range(5):
        x, y = rng.normal(size=17), rng.normal(size=23)
        res = dtw_band(x, y, None)
        assert res.distance == pytest.approx(_brute_dtw(x, y))
        assert res.path[0] == (0, 0) and res.path[-1] == (16, 22)
        assert sum(abs(x[i] - y[j]) for i, j in res.path) == pytest.approx(res.distance)


def test_band_and_fastdtw_bounds():
    rng = np.random.default_rng(1)
    x, y = np.cumsum(rng.normal(size=120)), np.cumsum(rng.normal(size=150))
    exact = dtw_band(x, y, None).distance
    assert dtw_band(x, y, 30).distance >= exact - 1e-9  # band 는 경로를 제한하므로 같거나 큼
    assert dtw_band(x, y, 1000).distance == pytest.approx(exact)  # band 가 충분히 넓으면 정확한 DTW
    assert dtw_fast(x, y, 10).distance >= exact - 1e-9  # FastDTW 는 근사 → 같거나 큼


def test_band_too_narrow_raises():
    with pytest.raises(ValueError):
        dtw_band(np.zeros(5), np.zeros(100), 1)


def test_band_limits_pathological_warping(curves):
    """제약 없는 DTW 는 '계속 내림'을 '올라갔다 내려옴'의 뒷부분에 맞춰 거리가 작아진다. band 는 이를 막는다."""
    u, r = curves["falling"].semitones, curves["ref"].semitones
    assert dtw_band(u, r, 30).normalized > dtw_fast(u, r, 10).normalized * 1.2
    same = dtw_band(curves["slow"].semitones, r, 30).normalized
    assert same == pytest.approx(dtw_fast(curves["slow"].semitones, r, 10).normalized, abs=0.01)  # 속도 차이는 그대로


def test_dtw_method_band_from_settings(monkeypatch, curves):
    _set(monkeypatch, INTONATION_DTW_METHOD="band")
    assert score(curves, "slow") >= SAME
    assert score(curves, "falling") < 40  # band 는 과도한 시간 늘이기를 막아 더 낮게 평가


def test_compare_dtw_methods_reports_time_and_distance(curves):
    out = compare_dtw_methods(curves["slow"].semitones, curves["ref"].semitones, exact=True)
    assert set(out) == {"fastdtw", "band", "exact"}
    assert all(sec >= 0 for _, sec in out.values())
    exact = out["exact"][0].distance
    assert out["fastdtw"][0].distance >= exact - 1e-9 and out["band"][0].distance >= exact - 1e-9


# ---------------------------------------------------------------------------
# 점수 환산
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("d, expected", [(0.0, 100), (0.2, 100), (0.6, 50), (1.0, 0), (3.0, 0)])
def test_distance_to_score(d, expected):
    assert distance_to_score(d, best=0.2, worst=1.0) == pytest.approx(expected)


def test_distance_to_score_rejects_bad_range():
    with pytest.raises(ValueError):
        distance_to_score(0.5, best=1.0, worst=0.5)


def test_score_range_from_settings(monkeypatch, curves):
    _set(monkeypatch, INTONATION_DIST_BEST=0.0, INTONATION_DIST_WORST=10.0)
    out = compare_curves(curves["falling"], curves["ref"], "native")
    assert out.result.score == pytest.approx((10 - out.dtw.normalized) / 10 * 100, abs=0.05)


# ---------------------------------------------------------------------------
# 실제 음성용 기본 점수 환산 (BEST 0.5 / WORST 2.0) — 위의 합성 신호 기준 고정을 풀고 확인
# ---------------------------------------------------------------------------
def test_intonation_real_defaults(monkeypatch):
    monkeypatch.delenv("INTONATION_DIST_BEST", raising=False)
    monkeypatch.delenv("INTONATION_DIST_WORST", raising=False)
    get_settings.cache_clear()
    s = get_settings()
    assert (s.INTONATION_DIST_BEST, s.INTONATION_DIST_WORST) == (0.5, 2.0)
    # 측정값 (2026-11-28, TTS 기준과의 거리): 영어 합성 0.63 / 사용자 녹음 1.10 / 평평하게 읽은 녹음 1.45
    scores = [distance_to_score(d, s.INTONATION_DIST_BEST, s.INTONATION_DIST_WORST) for d in (0.631, 1.099, 1.452)]
    assert scores == pytest.approx([91.3, 60.1, 36.5], abs=0.1)
