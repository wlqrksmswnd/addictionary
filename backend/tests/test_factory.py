import pytest

from app.models.factory import get_phoneme_model
from app.models.mock import MockPhonemeModel


def test_default_backend_is_mock(monkeypatch):
    monkeypatch.delenv("MODEL_BACKEND", raising=False)
    assert isinstance(get_phoneme_model(), MockPhonemeModel)


def test_backend_from_env(monkeypatch):
    from app.models.validation import ModelLoadError

    monkeypatch.setenv("MODEL_BACKEND", "custom")  # 체크포인트 경로 없음
    with pytest.raises(ModelLoadError, match="MODEL_CHECKPOINT_PATH"):
        get_phoneme_model()


def test_kwargs_passed_to_mock():
    model = get_phoneme_model("mock", phonemes=["HH", "AY"])
    assert isinstance(model, MockPhonemeModel)
    assert model.phonemes == ["HH", "AY"]


def test_mock_target_prob_from_settings(monkeypatch):
    monkeypatch.setenv("MOCK_TARGET_PROB", "0.7")
    assert get_phoneme_model("mock").target_prob == 0.7


@pytest.mark.parametrize("backend", ["public", "custom"])
def test_real_backends_fail_with_clear_error_when_unavailable(backend):
    from app.models.validation import ModelLoadError

    with pytest.raises(ModelLoadError) as e:  # 테스트 환경: 체크포인트 없음 / 공개 모델 비활성
        get_phoneme_model(backend)
    assert len(str(e.value)) > 20


def test_real_backends_reject_mock_kwargs():
    with pytest.raises(TypeError):
        get_phoneme_model("custom", phonemes=["S"])


def test_unknown_backend():
    with pytest.raises(ValueError):
        get_phoneme_model("nope")
