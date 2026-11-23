import pytest

from app.services.g2p import sentence_to_phonemes
from app.services.grouping import group_by_word


def test_groups_g2p_output():
    r = sentence_to_phonemes("I think so")
    groups = group_by_word([w.word for w in r.words], r.phonemes, r.phoneme_to_word)
    assert [(g.word, g.items) for g in groups] == [
        ("I", ["AY"]), ("think", ["TH", "IH", "NG", "K"]), ("so", ["S", "OW"]),
    ]


def test_arbitrary_items_and_insertion():
    items = [{"p": "S"}, {"p": "T"}, {"p": "AH", "ins": True}, {"p": "R"}]
    groups = group_by_word(["street", "run"], items, [0, 0, 0, 1])
    assert [len(g.items) for g in groups] == [3, 1]
    assert groups[0].items[2]["ins"] is True


def test_word_without_items_is_kept():
    groups = group_by_word(["a", "b", "c"], ["x"], [2])
    assert [g.items for g in groups] == [[], [], ["x"]]
    assert [g.index for g in groups] == [0, 1, 2]


def test_length_mismatch():
    with pytest.raises(ValueError):
        group_by_word(["a"], ["x", "y"], [0])


def test_index_out_of_range():
    with pytest.raises(ValueError):
        group_by_word(["a"], ["x"], [1])
