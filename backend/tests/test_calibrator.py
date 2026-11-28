import pytest

from app.core.config import get_settings
from app.models.base import ScoreCalibrator
from app.models.calibrator_formula import FormulaCalibrator
from app.models.factory import get_calibrator


def _set(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    get_settings.cache_clear()


def test_weighted_mean_and_min():
    out = FormulaCalibrator().predict({"phoneme_scores": [100, 100, 100, 40]})
    s = get_settings()
    w = s.SENTENCE_SCORE_W_MEAN + s.SENTENCE_SCORE_W_MIN
    expected = (s.SENTENCE_SCORE_W_MEAN * 85 + s.SENTENCE_SCORE_W_MIN * 40) / w  # 기본 0.9 x 85 + 0.1 x 40 = 80.5
    assert out["sentence_score"] == pytest.approx(round(expected, 1))
    assert out["pronunciation_score"] == out["sentence_score"]
    assert out["score_source"] == "formula"


def test_weights_from_settings_are_normalized(monkeypatch):
    _set(monkeypatch, SENTENCE_SCORE_W_MEAN=2, SENTENCE_SCORE_W_MIN=2)
    assert FormulaCalibrator().predict({"phoneme_scores": [100, 0]})["sentence_score"] == 25.0


def test_zero_weights_rejected(monkeypatch):
    _set(monkeypatch, SENTENCE_SCORE_W_MEAN=0, SENTENCE_SCORE_W_MIN=0)
    with pytest.raises(ValueError):
        FormulaCalibrator()


def test_intonation_only_when_counted(monkeypatch):
    _set(monkeypatch, INTONATION_WEIGHT=0.2)
    base = {"phoneme_scores": [80, 80]}
    c = FormulaCalibrator()
    assert c.predict({**base, "intonation_score": 30, "intonation_counts_toward_total": False})["sentence_score"] == 80
    assert c.predict({**base, "intonation_score": 30, "intonation_counts_toward_total": True})["sentence_score"] == 70
    assert c.predict({**base, "intonation_score": None, "intonation_counts_toward_total": True})["sentence_score"] == 80


def test_empty_scores_rejected():
    with pytest.raises(ValueError):
        FormulaCalibrator().predict({"phoneme_scores": []})


def test_factory(monkeypatch):
    assert isinstance(get_calibrator(), FormulaCalibrator)
    assert isinstance(get_calibrator(), ScoreCalibrator)
    with pytest.raises(NotImplementedError):
        get_calibrator("model")
    with pytest.raises(ValueError):
        get_calibrator("nope")


def test_insertion_penalty_is_average_word_penalty(monkeypatch):
    _set(monkeypatch, INSERTION_PENALTY=10)
    c = FormulaCalibrator()
    perfect = {"phoneme_scores": [100] * 6}
    assert c.predict({**perfect, "insertion_count": 2, "word_count": 2})["sentence_score"] == 90.0  # 모든 단어에 삽입
    assert c.predict({**perfect, "insertion_count": 1, "word_count": 4})["sentence_score"] == 97.5
    assert c.predict({**perfect, "insertion_count": 0, "word_count": 4})["sentence_score"] == 100.0


def test_any_insertion_prevents_100(monkeypatch):
    _set(monkeypatch, INSERTION_PENALTY=1)
    out = FormulaCalibrator().predict({"phoneme_scores": [100] * 50, "insertion_count": 1, "word_count": 1000})
    assert out["sentence_score"] == 99.9  # 감점 0.001 이라 반올림하면 100 이지만 막는다


def test_insertion_penalty_never_below_zero(monkeypatch):
    _set(monkeypatch, INSERTION_PENALTY=100)
    out = FormulaCalibrator().predict({"phoneme_scores": [10], "insertion_count": 3, "word_count": 1})
    assert out["sentence_score"] == 0.0
