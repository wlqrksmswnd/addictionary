import pytest

from app.core.config import get_settings
from app.core.constants import ARPABET_PHONEMES
from app.services import g2p as g2p_mod
from app.services.g2p import G2PResourceError, ensure_nltk_data, sentence_to_phonemes, tokenize


def _phonemes(word):
    return sentence_to_phonemes(word).words[0].phonemes


def test_think():
    assert _phonemes("think") == ["TH", "IH", "NG", "K"]


def test_street():
    assert _phonemes("street") == ["S", "T", "R", "IY", "T"]


def test_case_punctuation_and_stress():
    r = sentence_to_phonemes('"THINK," she said -- about the Street!')
    assert [w.word for w in r.words] == ["THINK", "she", "said", "about", "the", "Street"]
    assert r.words[0].normalized == "think"
    assert r.words[0].phonemes == ["TH", "IH", "NG", "K"]
    assert r.words[-1].phonemes == ["S", "T", "R", "IY", "T"]
    assert all(p in ARPABET_PHONEMES for p in r.phonemes)  # 강세 숫자 없음


def test_flat_sequence_and_word_mapping():
    r = sentence_to_phonemes("I think so.")
    assert r.phonemes == ["AY", "TH", "IH", "NG", "K", "S", "OW"]
    assert r.phoneme_to_word == [0, 1, 1, 1, 1, 2, 2]
    assert [w.word for w in r.words] == ["I", "think", "so"]


def test_dictionary_word_is_not_oov():
    assert sentence_to_phonemes("street").words[0].oov is False


def test_oov_uses_prediction():
    w = sentence_to_phonemes("blorptastic").words[0]
    assert w.oov is True
    assert w.phonemes and all(p in ARPABET_PHONEMES for p in w.phonemes)


def test_apostrophe_and_accent():
    r = sentence_to_phonemes("I can’t visit the café.")
    assert [w.word for w in r.words] == ["I", "can't", "visit", "the", "café"]
    assert r.words[1].phonemes == ["K", "AE", "N", "T"]
    assert r.words[4].normalized == "cafe" and r.words[4].oov is False


def test_numbers_are_spelled_out():
    w = sentence_to_phonemes("3").words[0]
    assert w.word == "3" and w.phonemes == ["TH", "R", "IY"]


def test_hyphenated_words_split():
    assert tokenize("well-known") == ["well", "known"]


@pytest.mark.parametrize("text", ["", "   ", "?!...", "--"])
def test_no_words(text):
    r = sentence_to_phonemes(text)
    assert r.words == [] and r.phonemes == [] and r.phoneme_to_word == []


def test_to_dict_structure():
    d = sentence_to_phonemes("think").to_dict()
    assert d["words"] == [
        {"word": "think", "normalized": "think", "phonemes": ["TH", "IH", "NG", "K"], "oov": False}
    ]
    assert d["phoneme_to_word"] == [0, 0, 0, 0]


# ---------------------------------------------------------------------------
# NLTK 데이터 처리 (네트워크는 모킹)
# ---------------------------------------------------------------------------
class _FakeNltk:
    def __init__(self, monkeypatch, missing, download):
        import nltk

        self.missing = list(missing)
        self.calls = []
        monkeypatch.setattr(g2p_mod, "_missing_resources", lambda: list(self.missing))

        def fake_download(pkg, **kw):
            self.calls.append((pkg, kw))
            return download(self, pkg)

        monkeypatch.setattr(nltk, "download", fake_download)


def test_auto_download_when_missing(monkeypatch):
    def ok(state, pkg):
        state.missing.remove(pkg)
        return True

    state = _FakeNltk(monkeypatch, ["cmudict"], ok)
    ensure_nltk_data()
    assert [c[0] for c in state.calls] == ["cmudict"]
    assert state.calls[0][1]["raise_on_error"] is True


def test_download_failure_gives_clear_error(monkeypatch):
    def fail(state, pkg):
        raise OSError("network unreachable")

    _FakeNltk(monkeypatch, ["cmudict", "averaged_perceptron_tagger_eng"], fail)
    with pytest.raises(G2PResourceError) as e:
        ensure_nltk_data()
    msg = str(e.value)
    assert "cmudict" in msg and "network unreachable" in msg
    assert "python -m nltk.downloader" in msg


def test_auto_download_disabled(monkeypatch, tmp_path):
    monkeypatch.setenv("NLTK_AUTO_DOWNLOAD", "false")
    monkeypatch.setenv("NLTK_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    state = _FakeNltk(monkeypatch, ["cmudict"], lambda s, p: True)
    with pytest.raises(G2PResourceError) as e:
        ensure_nltk_data()
    assert f"-d {tmp_path}" in str(e.value)
    assert state.calls == []


def test_nltk_data_dir_added_to_search_path(monkeypatch, tmp_path):
    import nltk

    monkeypatch.setattr(nltk.data, "path", list(nltk.data.path))
    monkeypatch.setenv("NLTK_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    _FakeNltk(monkeypatch, [], lambda s, p: True)
    ensure_nltk_data()
    assert nltk.data.path[0] == str(tmp_path)
