"""AI Hub 어댑터: IPA→ARPAbet 변환, 제외 규칙, 화자 단위 분할."""

from __future__ import annotations

import json

import pytest
from aihub_fake import label, make_dataset, multi_label, write_label, write_wav

from phoneme_training.data.aihub import (AihubAdapter, ConversionStats, parse_label, scan, split_speakers)
from phoneme_training.data.ipa import IpaConverter
from phoneme_training.data.mixing import SplitLeakError, build_train_sources
from phoneme_training.vocab import Vocab


@pytest.fixture(scope="module")
def conv() -> IpaConverter:
    return IpaConverter()


def c(conv: IpaConverter, s: str) -> list[str]:
    r = conv.convert(s.split())
    assert not r.unmapped, r.unmapped
    return r.phonemes


def test_table_values_are_contract_phonemes(conv):
    allowed = Vocab.from_contract().arpabet
    assert set(conv.map.values()) <= allowed
    assert set(conv.pairs.values()) <= allowed and set(conv.lone_vowels.values()) <= allowed


def test_diphthongs(conv):
    assert c(conv, "a ɪ") == ["AY"]
    assert c(conv, "a ʊ") == ["AW"]
    assert c(conv, "e ɪ") == ["EY"]
    assert c(conv, "o ʊ") == ["OW"]
    assert c(conv, "ɔ ɪ") == ["OY"]
    assert c(conv, "b a ɪ t") == ["B", "AY", "T"]
    assert c(conv, "a *** ɪ") == ["AY"]  # '***' 를 먼저 빼고 합친다


def test_lone_vowels(conv):
    r = conv.convert("a t e n o".split())
    assert r.phonemes == ["AA", "T", "EH", "N", "OW"]
    assert dict(r.lone) == {"a": 1, "e": 1, "o": 1}
    assert c(conv, "ɔ") == ["AO"]  # ɔ 는 단독이면 AO (ɔ ɪ 일 때만 OY)


def test_er_merge_option():
    on, off = IpaConverter(merge_er=True), IpaConverter(merge_er=False)
    assert on.convert("t i tʃ ə r".split()).phonemes == ["T", "IY", "CH", "ER"]  # 끝
    assert on.convert("ʌ n d ə r ð ə".split()).phonemes == ["AH", "N", "D", "ER", "DH", "AH"]  # 다음이 자음
    r = on.convert("ð ə r e ɪ n".split())  # 'the rain': r 이 다음 음절 첫소리 → 합치지 않음
    assert r.phonemes == ["DH", "AH", "R", "EY", "N"] and r.er_blocked == 1 and r.er_merged == 0
    assert off.convert("t i tʃ ə r".split()).phonemes == ["T", "IY", "CH", "AH", "R"]
    assert off.er_candidates("t i tʃ ə r".split()) == 1


def test_ignore_marks_and_unmapped(conv):
    assert c(conv, "ˈæ p iː") == ["AE", "P", "IY"]
    assert conv.convert("k ʔ".split()).unmapped == ["ʔ"]


def test_parse_and_exclusions(tmp_path, conv):
    d = tmp_path / "labels"
    cases = {
        "good": label("good", "R1", "I think", "a ɪ θ ɪ ŋ k", "a ɪ s ɪ ŋ k", "C C S C C C"),
        "null": label("null", "R1", "I think", "a ɪ θ ɪ ŋ k", None, "C C S C C C"),
        "nospk": label("nospk", None, "hi", "h a ɪ", "h a ɪ", "C C C"),
        "tagO": label("tagO", "R1", "hi", "h a ɪ", "h a ɪ", "C O C"),
        "junk": label("junk", "R1", "hi", "h a ɪ c", "h a ɪ k", "C C C S"),
        "len": label("len", "R1", "hi", "h a ɪ", "h a", "C C C"),
        "unmapped": label("unmapped", "R1", "hi", "h a ɪ", "h a ʔ", "C C S"),
        "empty": label("empty", "R1", "hi", "h a ɪ", "*** *** ***", "D D D"),
    }
    for name, js in cases.items():
        write_label(d, js, name)
    (d / "broken.json").write_text("{not json", encoding="utf-8")
    stats = ConversionStats()
    recs = {p.stem: parse_label(p, conv, stats) for p in sorted(d.glob("*.json"))}
    good = recs.pop("good")
    assert all(v is None for v in recs.values())
    assert dict(stats.excluded) == {"null_field": 2, "tag_O": 1, "junk_standard": 1, "length_mismatch": 1,
                                    "unmapped_actual": 1, "empty_actual": 1, "bad_json": 1}
    assert stats.junk_standard == {"c": 1} and stats.unmapped_actual == {"ʔ": 1}
    # 정답은 실제 발음(phonemeText), 표준 발음·tagging 은 따로 보관
    assert good.phonemes == ["AY", "S", "IH", "NG", "K"]
    assert good.canonical == ["AY", "TH", "IH", "NG", "K"]
    assert good.tagging == ["C", "C", "S", "C", "C", "C"] and good.rating["articulationScore"] == 3.5


# ---------------------------------------------------------------------------
# contents 에 문장이 여러 개인 라벨: 모든 문장을 이어 붙이고, 하나라도 걸리면 파일 전체 제외
# ---------------------------------------------------------------------------
THINK = ("I think", "a ɪ θ ɪ ŋ k", "a ɪ s ɪ ŋ k", "C C S C C C")
SAY_NO = ("say no", "s e ɪ n o ʊ", "s e *** n o ***", "C C D C C D")
TEACHER = ("the teacher", "ð ə t i tʃ ə r", "d ə t i tʃ ə r", "S C C C C C C")


def _parse_one(tmp_path, conv, d: dict):
    stats = ConversionStats()
    rec = parse_label(write_label(tmp_path / "labels", d), conv, stats)
    return rec, stats


def test_multi_sentence_contents_are_joined_in_order(tmp_path, conv):
    rec, stats = _parse_one(tmp_path, conv, multi_label("m2", "R1", [THINK, SAY_NO, TEACHER]))
    assert rec is not None and not stats.excluded
    parts = [THINK, SAY_NO, TEACHER]
    # (a) 음소가 문장 순서대로 이어 붙는다 (첫 문장만 쓰던 버그: contents[0] 만 정답)
    assert rec.phonemes == [p for _, _, act, _ in parts for p in conv.convert(act.split()).phonemes]
    assert rec.canonical == [p for _, std, _, _ in parts for p in conv.convert(std.split()).phonemes]
    assert rec.phonemes[:5] == ["AY", "S", "IH", "NG", "K"] and rec.phonemes[-4:] == ["T", "IY", "CH", "ER"]
    assert rec.sentence == "I think say no the teacher"
    assert rec.tagging == " ".join(t for *_, t in parts).split()
    assert len(rec.standard) == len(rec.actual) == len(rec.tagging) == 6 + 6 + 7


def test_multi_sentence_one_tag_o_excludes_whole_file(tmp_path, conv):
    # (b) 두 번째 문장에만 O 태그
    rec, stats = _parse_one(tmp_path, conv, multi_label(
        "m_tagO", "R1", [THINK, ("hi", "h a ɪ", "h a ɪ", "C O C")]))
    assert rec is None and dict(stats.excluded) == {"tag_O": 1}


def test_multi_sentence_length_checked_per_sentence(tmp_path, conv):
    # (c) 문장별 토큰 수가 다르면 제외. 이어 붙이면 6/6/6 으로 우연히 맞는 경우도 걸러야 한다
    bad1 = ("hi", "h a ɪ", "h a", "C C C")           # 3 / 2 / 3
    bad2 = ("hi", "h a ɪ", "h a ɪ ə", "C C C")       # 3 / 4 / 3  → 합치면 6 / 6 / 6
    rec, stats = _parse_one(tmp_path, conv, multi_label("m_len", "R1", [bad1, bad2]))
    assert rec is None and dict(stats.excluded) == {"length_mismatch": 1}
    rec, stats = _parse_one(tmp_path, conv, multi_label("m_len2", "R1", [THINK, bad1]))
    assert rec is None and dict(stats.excluded) == {"length_mismatch": 1}


@pytest.mark.parametrize("contents", [
    [THINK, ("say no", "s e ɪ n o ʊ", None, "C C D C C D")],  # 한 문장만 필드 없음
    [THINK, ("say no", "s e ɪ n o ʊ", "s e *** n o ***", "  ")],  # 빈 문자열
    [],  # 문장 없음
])
def test_multi_sentence_null_field_excludes_whole_file(tmp_path, conv, contents):
    rec, stats = _parse_one(tmp_path, conv, multi_label("m_null", "R1", contents))
    assert rec is None and dict(stats.excluded) == {"null_field": 1}


def test_multi_sentence_later_junk_excludes_whole_file(tmp_path, conv):
    rec, stats = _parse_one(tmp_path, conv, multi_label(
        "m_junk", "R1", [THINK, ("hi", "h a ɪ c", "h a ɪ k", "C C C S")]))
    assert rec is None and dict(stats.excluded) == {"junk_standard": 1}


def test_speaker_split_ratio_and_determinism():
    spk = [f"R{i:03d}" for i in range(50)]
    a = split_speakers(spk, seed=0, valid_fraction=0.1, test_fraction=0.1)
    assert sum(v == "train" for v in a.values()) == 40
    assert sum(v == "valid" for v in a.values()) == 5 and sum(v == "test" for v in a.values()) == 5
    assert a == split_speakers(list(reversed(spk)), 0, 0.1, 0.1)  # 입력 순서와 무관
    assert a != split_speakers(spk, 1, 0.1, 0.1)


def test_adapter_speaker_disjoint_and_split_file(tmp_path):
    labels, audio = make_dataset(tmp_path / "aihub", n_speakers=10, per_speaker=3)
    # 음성이 없는 라벨 → audio_missing
    write_label(labels, label("noaudio", "R000", "cat", "k æ t", "k æ t", "C C C"))
    cache = tmp_path / "cache"
    kw = dict(label_root=str(labels), audio_root=str(audio), cache_dir=str(cache), split_seed=3)
    sets = {sp: AihubAdapter(sp, **kw).load() for sp in ("train", "valid", "test")}
    spk = {sp: {s.meta["speaker"] for s in v} for sp, v in sets.items()}
    assert len(spk["train"]) == 8 and len(spk["valid"]) == 1 and len(spk["test"]) == 1
    assert not (spk["train"] & spk["valid"]) and not (spk["train"] & spk["test"]) and not (spk["valid"] & spk["test"])
    assert sum(len(v) for v in sets.values()) == 30
    saved = json.loads((cache / "aihub_speaker_split.json").read_text(encoding="utf-8"))
    assert set(saved["train"]) == spk["train"] and saved["seed"] == 3
    report = json.loads((cache / "aihub_conversion_report.json").read_text(encoding="utf-8"))
    assert report["excluded"] == {"audio_missing": 1} and report["kept"] == 30
    assert report["er_merge"]["merged_actual"] > 0
    s = next(x for x in sets["train"] + sets["valid"] + sets["test"] if x.meta["sentence"] == "I think")
    assert s.phonemes == ("AY", "S", "IH", "NG", "K") and s.meta["canonical"][1] == "TH"
    # 저장된 분할과 다른 시드 → 거부 (검증 화자가 몰래 바뀌지 않게)
    with pytest.raises(ValueError):
        AihubAdapter("train", **{**kw, "split_seed": 4}, rebuild_cache=True).load()
    # valid/test 는 학습 소스가 될 수 없다
    for sp in ("valid", "test"):
        with pytest.raises(SplitLeakError):
            build_train_sources([{"adapter": "aihub", "args": {"split": sp, **kw}}], {})


def test_scan_counts_speakers_of_excluded(tmp_path, conv):
    d = tmp_path / "l"
    write_label(d, label("a", "R1", "hi", "h a ɪ", "h a ɪ", "C C C"))
    write_label(d, label("b", "R2", "hi", "h a ɪ", "h a ɪ", "C O C"))  # 제외되지만 화자는 분할 대상
    write_wav(tmp_path / "w", "a")
    recs, speakers, stats = scan(d, conv)
    assert [r.file_nm for r in recs] == ["a"] and speakers == ["R1", "R2"]
