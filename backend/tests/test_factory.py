import pytest

from app.models.factory import get_phoneme_model
from app.models.mock import MockPhonemeModel


def test_default_backend_is_mock(monkeypatch):
    monkeypatch.delenv("MODEL_BACKEND", raising=False)
    assert isinstance(get_phoneme_model(), MockPhonemeModel)


def test_backend_from_env(monkeypatch):
    monkeypatch.setenv("MODEL_BACKEND", "custom")
    with pytest.raises(NotImplementedError):
        get_phoneme_model()


def test_kwargs_passed_to_mock():
    model = get_phoneme_model("mock", phonemes=["HH", "AY"])
    assert isinstance(model, MockPhonemeModel)
    assert model.phonemes == ["HH", "AY"]


def test_mock_target_prob_from_settings(monkeypatch):
    monkeypatch.setenv("MOCK_TARGET_PROB", "0.7")
    assert get_phoneme_model("mock").target_prob == 0.7


@pytest.mark.parametrize("backend", ["public", "custom"])
def test_not_implemented_backends(backend):
    with pytest.raises(NotImplementedError):
        get_phoneme_model(backend)


def test_unknown_backend():
    with pytest.raises(ValueError):
        get_phoneme_model("nope")
