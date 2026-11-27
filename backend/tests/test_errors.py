import itertools
import json
import os
import shutil

import pytest
import torch

from app.core.config import get_settings
from app.core.constants import ARPABET_PHONEMES, BLANK_INDEX, NUM_PHONEMES, PHONEME_TO_INDEX
from app.models.mock import MockPhonemeModel
from app.schemas.evaluate import EvaluateResponse
from app.services.alignment import PhonemeSegment
from app.services.errors import (
    BACKEND_ROOT,
    ErrorDataError,
    _judge_substitution,
    _phoneme_probs,
    load_confusions,
    load_corrections,
)
from app.services.g2p import sentence_to_phonemes
from app.services.scoring import evaluate_phonemes

CORRECTIONS = json.loads((BACKEND_ROOT / "data" / "corrections.json").read_text(encoding="utf-8"))


def evaluate(text, heard=None, subs=None, frames_per_phoneme=8):
    g2p = sentence_to_phonemes(text)
    heard = g2p.phonemes if heard is None else heard
    mel = torch.zeros(len(heard) * frames_per_phoneme * 2, 80)
    return evaluate_phonemes(MockPhonemeModel(heard, substitutions=subs).predict(mel), g2p)


def flat(res):
    return [p for w in res.words for p in w.phonemes]


def errors_of(res):
    return [(p.expected, p.heard, p.error_type) for p in flat(res) if p.error_type]


def _set(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 요청된 테스트
# ---------------------------------------------------------------------------
def test_think_th_to_s_is_substitution_with_tip():
    res = evaluate("I think so.", subs={"TH": "S"})
    think = next(w for w in res.words if w.word == "think")
    th = think.phonemes[0]
    assert (th.expected, th.heard, th.error_type) == ("TH", "S", "substitution")
    assert th.tip == CORRECTIONS["substitution"]["TH"]["S"]
    assert all(p.error_type is None for p in think.phonemes[1:])
    assert errors_of(res) == [("TH", "S", "substitution")]  # 다른 단어는 정상


@pytest.mark.parametrize("text", ["I think so.", "Walk down the street.", "Thank you very much for the coffee."])
def test_correct_input_has_no_errors(text):
    res = evaluate(text)
    assert res.status == "ok"
    assert all(p.error_type is None and p.tip is None and p.heard == p.expected for p in flat(res))


# ---------------------------------------------------------------------------
# 치환
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text, subs, expected",
    [
        ("I really like it.", {"R": "L"}, ("R", "L")),
        ("Sit down.", {1: "IY"}, ("IH", "IY")),  # 모음 치환
        ("Very good.", {"V": "B"}, ("V", "B")),
        ("Fine.", {"F": "P"}, ("F", "P")),
        ("Thank you.", {"TH": "D"}, ("TH", "D")),
    ],
)
def test_confusion_pairs(text, subs, expected):
    res = evaluate(text, subs=subs)
    assert errors_of(res) == [(*expected, "substitution")]
    p = next(p for p in flat(res) if p.error_type)
    assert p.tip == CORRECTIONS["substitution"][expected[0]][expected[1]]


def test_vowel_substitution_does_not_create_insertion():
    res = evaluate("Sit down.", subs={1: "IY"})
    assert not [p for p in flat(res) if p.error_type == "insertion"]


def test_candidate_outside_list_is_not_judged():
    res = evaluate("I think so.", subs={"TH": "Z"})  # Z 는 TH 의 혼동 후보가 아님
    th = flat(res)[1]
    assert th.score < get_settings().LOW_SCORE_TIP_THRESHOLD  # 점수는 낮지만
    assert th.error_type is None and th.heard == "TH"  # 유형은 판정하지 않는다 (탈락으로도 오판하지 않음)
    assert th.tip == CORRECTIONS["low_score"]["general"]  # 대신 일반 안내 문구


def test_substitution_threshold_from_settings(monkeypatch):
    _set(monkeypatch, SUBSTITUTION_MIN_PROB_DIFF=0.95)  # Mock 차이(약 0.9)보다 크게
    assert errors_of(evaluate("I think so.", subs={"TH": "S"})) == []


def _blank_heavy_window():
    """blank 가 우세한 구간: 원래 확률로는 S-TH 차이 0.12, blank 를 빼고 정규화하면 0.6."""
    probs = torch.full((4, NUM_PHONEMES), 0.02 / 37)
    probs[:, BLANK_INDEX] = 0.8
    probs[:, PHONEME_TO_INDEX["S"]] = 0.15
    probs[:, PHONEME_TO_INDEX["TH"]] = 0.03
    seg = PhonemeSegment(index=0, phoneme_id=PHONEME_TO_INDEX["TH"], start_frame=0, end_frame=4,
                         mean_log_prob=0.0, span_start=0, span_end=4)
    return probs.log(), seg


def test_candidates_compared_without_blank():
    lp, seg = _blank_heavy_window()
    heard, best, cand, expected = _judge_substitution(_phoneme_probs(lp, True), seg, ("S", "D", "T"), 0.2)
    assert heard == "S" and best == "S"
    assert cand - expected == pytest.approx(0.6, abs=1e-6)


def test_candidates_compared_with_blank_when_disabled():
    lp, seg = _blank_heavy_window()
    heard, _, cand, expected = _judge_substitution(_phoneme_probs(lp, False), seg, ("S",), 0.2)
    assert heard is None
    assert cand - expected == pytest.approx(0.12, abs=1e-6)


# ---------------------------------------------------------------------------
# 탈락 / 삽입
# ---------------------------------------------------------------------------
def _ctc_like(target_prob: float, blank_prob: float):
    """실제 CTC 모델처럼 정답 음소가 1프레임만 나오는 구간: [D][DH][AH] 각 1프레임.

    가운데 DH 프레임: blank 가 대부분이고 정답 확률은 target_prob, 나머지는 고르게.
    """
    ids = [PHONEME_TO_INDEX[p] for p in ("D", "DH", "AH")]
    probs = torch.full((3, NUM_PHONEMES), 1e-4)
    for t, pid in enumerate(ids):
        probs[t, BLANK_INDEX] = 0.3
        probs[t, pid] = 0.6
    rest = 1.0 - blank_prob - target_prob
    probs[1] = rest / (NUM_PHONEMES - 2)
    probs[1, BLANK_INDEX], probs[1, ids[1]] = blank_prob, target_prob
    probs = probs / probs.sum(1, keepdim=True)
    segs = [PhonemeSegment(index=i, phoneme_id=pid, start_frame=i, end_frame=i + 1, mean_log_prob=0.0,
                           span_start=i, span_end=i + 1) for i, pid in enumerate(ids)]
    return probs.log(), segs


def _deletion(lp, segs, exclude_blank=True):
    from app.services.errors import _is_deletion

    raw = lp.to(torch.float64).exp()
    return _is_deletion(raw, _phoneme_probs(lp, exclude_blank), segs, 1, False, get_settings())


def test_ctc_spike_with_blank_is_not_deletion():
    """사용자 녹음 _ok 의 the 의 DH: 원래 확률 0.16 (blank 0.80), blank 를 빼면 정답이 대부분 → 탈락 아님."""
    lp, segs = _ctc_like(target_prob=0.16, blank_prob=0.80)
    assert float(lp[1].exp()[PHONEME_TO_INDEX["DH"]]) < get_settings().DELETION_MAX_PROB  # 원래 확률은 기준 미만
    assert float(_phoneme_probs(lp, True)[1, PHONEME_TO_INDEX["DH"]]) > 0.75
    assert _deletion(lp, segs) is False
    assert _deletion(lp, segs, exclude_blank=False) is True  # 예전 방식(blank 포함)이면 탈락으로 오판


def test_missing_sound_is_still_deletion_without_blank():
    """정말 소리가 없으면(blank 만 있고 정답 확률이 다른 음소와 비슷하게 낮음) blank 를 빼도 탈락."""
    lp, segs = _ctc_like(target_prob=0.0005, blank_prob=0.97)
    assert float(_phoneme_probs(lp, True)[1, PHONEME_TO_INDEX["DH"]]) < 0.05
    assert _deletion(lp, segs) is True


def test_word_final_deletion_with_tip():
    res = evaluate("Sit down.", heard=["S", "IH", "D", "AW", "N"])  # sit 의 T 를 빠뜨림
    assert errors_of(res) == [("T", None, "deletion")]
    t = next(p for p in flat(res) if p.error_type)
    assert t.tip == CORRECTIONS["deletion"]["word_final"]["T"]
    assert t.gop is not None


def test_deletion_scope_word_final_only(monkeypatch):
    _set(monkeypatch, DELETION_SCOPE="word_final_consonant")
    # street 의 R 은 단어 중간 → 판정 안 함
    res = evaluate("Street.", heard=["S", "T", "IY", "T"])
    assert not [p for p in flat(res) if p.error_type == "deletion"]


def test_deletion_mid_word_has_no_tip_without_entry():
    res = evaluate("Street.", heard=["S", "T", "IY", "T"])  # R 탈락 (단어 중간)
    r = next(p for p in flat(res) if p.error_type == "deletion")
    assert r.expected == "R" and r.tip is None  # corrections.deletion.other 에 R 이 없음


def test_word_final_vowel_insertion():
    g2p = sentence_to_phonemes("Sit down.")
    res = evaluate("Sit down.", heard=[*g2p.phonemes, "AH"])  # down 뒤에 '으'
    down = res.words[1]
    ins = down.phonemes[-1]
    assert (ins.expected, ins.heard, ins.error_type, ins.gop) == (None, "AH", "insertion", None)
    assert ins.tip == CORRECTIONS["insertion"]["AH"]
    # 정답 음소는 모두 100점이지만 삽입 감점으로 100점이 되지 않는다
    assert down.score == 100.0 - get_settings().INSERTION_PENALTY
    assert down.error_prob > 0


def test_insertion_between_words_attaches_to_previous_word():
    res = evaluate("Sit down.", heard=["S", "IH", "T", "UH", "D", "AW", "N"])
    sit = res.words[0]
    assert [p.error_type for p in sit.phonemes] == [None, None, None, "insertion"]
    assert sit.phonemes[-1].heard == "UH"
    times = [(p.start_sec, p.end_sec) for p in flat(res)]
    assert all(a[1] <= b[0] for a, b in itertools.pairwise(times))  # 삽입과 겹치지 않음


def test_insertion_min_length_from_settings(monkeypatch):
    _set(monkeypatch, INSERTION_MIN_SEC=1.0)
    g2p = sentence_to_phonemes("Sit down.")
    assert errors_of(evaluate("Sit down.", heard=[*g2p.phonemes, "AH"])) == []


def test_result_fits_response_schema():
    res = evaluate("Sit down.", heard=["S", "IY", "D", "AW", "N", "AH"])  # 치환 + 탈락 + 삽입
    assert {e[2] for e in errors_of(res)} == {"substitution", "deletion", "insertion"}
    EvaluateResponse.model_validate({
        "status": "ok", "retry_reason": None,
        "sentence": {"text": "Sit down.", "score": 70, "score_source": "formula"},
        "words": [w.model_dump() for w in res.words], "intonation": None,
        "meta": {"model_backend": "mock", "latency_ms": 1.0},
    })


# ---------------------------------------------------------------------------
# corrections.json 수정만으로 문구 변경
# ---------------------------------------------------------------------------
@pytest.fixture
def editable_corrections(tmp_path, monkeypatch):
    path = tmp_path / "corrections.json"
    shutil.copy(BACKEND_ROOT / "data" / "corrections.json", path)
    _set(monkeypatch, CORRECTIONS_PATH=str(path))
    return path


def _edit(path, fn):
    data = json.loads(path.read_text(encoding="utf-8"))
    fn(data)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))  # 수정 시각이 확실히 바뀌게


def test_editing_corrections_changes_tip_without_restart(editable_corrections):
    def th():
        return next(p for p in flat(evaluate("I think so.", subs={"TH": "S"})) if p.error_type)
    assert th().tip == CORRECTIONS["substitution"]["TH"]["S"]

    _edit(editable_corrections, lambda d: d["substitution"]["TH"].__setitem__("S", "새 문구"))
    assert th().tip == "새 문구"


def test_missing_entry_gives_null_tip(editable_corrections):
    _edit(editable_corrections, lambda d: d["substitution"]["TH"].pop("S"))
    th = next(p for p in flat(evaluate("I think so.", subs={"TH": "S"})) if p.error_type)
    assert th.error_type == "substitution" and th.tip is None


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda d: d["substitution"]["TH"].__setitem__("SS", "x"), "SS"),  # 오타 음소
        (lambda d: d["deletion"].__setitem__("final", {}), "word_final"),  # 잘못된 구역
        (lambda d: d["insertion"].__setitem__("AH", ""), "문구"),  # 빈 문구
        (lambda d: d.__setitem__("substituion", {}), "substituion"),  # 최상위 오타
    ],
)
def test_invalid_corrections_give_clear_error(editable_corrections, mutate, message):
    _edit(editable_corrections, mutate)
    with pytest.raises(ErrorDataError, match=message):
        load_corrections()


def test_invalid_confusions_give_clear_error(tmp_path, monkeypatch):
    path = tmp_path / "confusions.json"
    path.write_text(json.dumps({"TH": ["S", "XX"]}), encoding="utf-8")
    _set(monkeypatch, CONFUSIONS_PATH=str(path))
    with pytest.raises(ErrorDataError, match="XX"):
        load_confusions()


# ---------------------------------------------------------------------------
# 배포되는 데이터 파일
# ---------------------------------------------------------------------------
def test_shipped_confusions_cover_requested_pairs():
    c = load_confusions()
    for expected, cands in {
        "TH": {"S", "D", "T"}, "S": {"TH"}, "D": {"TH"}, "T": {"TH"},
        "R": {"L"}, "L": {"R"}, "F": {"P"}, "P": {"F"}, "V": {"B"}, "B": {"V"},
        "IH": {"IY"}, "IY": {"IH"}, "AE": {"EH"}, "EH": {"AE"}, "UH": {"UW"}, "UW": {"UH"},
        "Z": {"JH"}, "JH": {"Z"},
    }.items():
        assert cands <= set(c[expected]), expected
    assert all(p in ARPABET_PHONEMES for cands in c.values() for p in cands)


def test_shipped_corrections_have_minimum_items():
    c = load_corrections()
    for expected, heard in [("TH", "S"), ("TH", "D"), ("R", "L"), ("L", "R"), ("F", "P"),
                            ("V", "B"), ("IH", "IY"), ("AE", "EH")]:
        assert c.substitution[expected][heard], (expected, heard)
    assert set("DTKP") <= set(c.deletion_word_final)
    assert c.insertion["AH"]
    assert "검토 필요" in CORRECTIONS["_상태"]


def test_every_tip_pair_is_a_listed_confusion():
    """문구가 있어도 confusions.json 후보에 없으면 쓰이지 않는다 → 짝이 맞는지 확인."""
    c, conf = load_corrections(), load_confusions()
    unused = [(e, h) for e, hs in c.substitution.items() for h in hs if h not in conf.get(e, ())]
    assert unused == []


# ---------------------------------------------------------------------------
# 삽입 감점
# ---------------------------------------------------------------------------
def test_insertion_penalty_from_settings(monkeypatch):
    _set(monkeypatch, INSERTION_PENALTY=25)
    g2p = sentence_to_phonemes("Sit down.")
    down = evaluate("Sit down.", heard=[*g2p.phonemes, "AH"]).words[1]
    assert (down.score, down.error_prob) == (75.0, 0.25)


def test_insertion_penalty_applies_per_insertion(monkeypatch):
    _set(monkeypatch, INSERTION_PENALTY=30)
    # street 안에 삽입 2개 (S_AH_T, 끝 T 뒤 AH)
    word = evaluate("Street.", heard=["S", "AH", "T", "R", "IY", "T", "AH"]).words[0]
    assert sum(p.error_type == "insertion" for p in word.phonemes) == 2
    assert word.score == 40.0


def test_insertion_penalty_never_below_zero(monkeypatch):
    _set(monkeypatch, INSERTION_PENALTY=100)
    word = evaluate("Street.", heard=["S", "AH", "T", "R", "IY", "T", "AH"]).words[0]
    assert (word.score, word.error_prob) == (0.0, 1.0)


@pytest.mark.parametrize("value", ["0", "0.5", "101"])
def test_insertion_penalty_must_keep_score_below_100(monkeypatch, value):
    from pydantic import ValidationError

    from app.core.config import Settings

    monkeypatch.setenv("INSERTION_PENALTY", value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_word_without_insertion_keeps_full_score():
    res = evaluate("Bus stop.", heard=["B", "AH", "S", "AH", "S", "T", "AA", "P"])
    assert res.words[1].score == 100.0 and res.words[1].error_prob == 0.0


# ---------------------------------------------------------------------------
# 낮은 점수 일반 안내
# ---------------------------------------------------------------------------
def test_low_score_tip_only_for_untyped_low_phonemes():
    res = evaluate("I think so.", subs={"TH": "Z"})
    tips = [(p.expected, p.error_type, p.tip) for p in flat(res)]
    assert tips[1] == ("TH", None, CORRECTIONS["low_score"]["general"])
    assert all(t is None for e, _, t in tips if e != "TH")  # 점수 높은 음소는 tip 없음


def test_low_score_tip_does_not_override_typed_errors():
    th = flat(evaluate("I think so.", subs={"TH": "S"}))[1]
    assert th.error_type == "substitution"
    assert th.tip == CORRECTIONS["substitution"]["TH"]["S"]


def test_low_score_threshold_from_settings(monkeypatch):
    _set(monkeypatch, LOW_SCORE_TIP_THRESHOLD=0)  # 0점 미만은 없으므로 안내 없음
    assert flat(evaluate("I think so.", subs={"TH": "Z"}))[1].tip is None


def test_low_score_tip_per_phoneme_and_editable(editable_corrections):
    _edit(editable_corrections, lambda d: d["low_score"]["by_phoneme"].__setitem__("TH", "TH 전용 안내"))
    assert flat(evaluate("I think so.", subs={"TH": "Z"}))[1].tip == "TH 전용 안내"

    _edit(editable_corrections, lambda d: d["low_score"].update(general="새 일반 안내", by_phoneme={}))
    assert flat(evaluate("I think so.", subs={"TH": "Z"}))[1].tip == "새 일반 안내"


def test_low_score_section_missing_gives_null_tip(editable_corrections):
    _edit(editable_corrections, lambda d: d.pop("low_score"))
    assert flat(evaluate("I think so.", subs={"TH": "Z"}))[1].tip is None


def test_low_score_section_rejects_unknown_key(editable_corrections):
    _edit(editable_corrections, lambda d: d["low_score"].__setitem__("genral", "x"))
    with pytest.raises(ErrorDataError, match="genral"):
        load_corrections()


# ---------------------------------------------------------------------------
# 삽입 경계
# ---------------------------------------------------------------------------
def _insertions(res):
    return [(w.word, i, p.heard) for w in res.words for i, p in enumerate(w.phonemes)
            if p.error_type == "insertion"]


@pytest.mark.parametrize("vowel", ["AH", "UH", "IH"])
def test_boundary_a_vowel_inside_consonant_cluster(vowel):
    """(a) street 의 S 와 T 사이 모음 (s-uh-treet): 단어 안 S 바로 뒤 삽입."""
    res = evaluate("Street.", heard=["S", vowel, "T", "R", "IY", "T"])
    assert _insertions(res) == [("Street", 1, vowel)]
    assert [p.expected for p in res.words[0].phonemes] == ["S", None, "T", "R", "IY", "T"]


def test_boundary_b_vowel_after_word_final_consonant_joins_previous_word():
    """(b) bus 끝 S 뒤 모음 (bus-eu stop): 다음 단어가 아니라 앞 단어 bus 의 끝에 붙는다."""
    res = evaluate("Bus stop.", heard=["B", "AH", "S", "AH", "S", "T", "AA", "P"])
    assert _insertions(res) == [("Bus", 3, "AH")]
    assert all(p.error_type is None for p in res.words[1].phonemes)


def test_boundary_b_vowel_at_sentence_end_joins_last_word():
    res = evaluate("Bus stop.", heard=["B", "AH", "S", "AH", "S", "T", "AA", "P", "AH"])
    assert ("stop", 4, "AH") in _insertions(res)


@pytest.mark.parametrize("text, heard, first_word", [
    ("Street.", ["AH", "S", "T", "R", "IY", "T"], "Street"),
    ("I think.", ["AH", "AY", "TH", "IH", "NG", "K"], "I"),  # 첫 단어가 모음으로 시작해도
])
def test_boundary_c_vowel_before_first_word(text, heard, first_word):
    """(c) 문장 맨 앞 모음: 앞 단어가 없으므로 첫 단어의 맨 앞에 붙인다."""
    res = evaluate(text, heard=heard)
    assert _insertions(res) == [(first_word, 0, "AH")]
    first = res.words[0].phonemes
    assert first[0].start_sec == 0.0 and first[0].end_sec <= first[1].start_sec
