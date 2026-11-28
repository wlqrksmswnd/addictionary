"""MockPhonemeModel 로 정렬 → GOP → 재녹음 판정 → words[] 조립까지 확인."""

import itertools

import pytest
import torch

from app.core.config import get_settings
from app.core.constants import NUM_PHONEMES
from app.models.mock import MockPhonemeModel
from app.schemas.evaluate import EvaluateResponse
from app.services.g2p import sentence_to_phonemes
from app.services.scoring import evaluate_phonemes
from app.services.validity import min_align_confidence

SENTENCES = ["I think so.", "Walk down the street.", "Thank you very much."]
# 틀린 음소는 '낮은 점수 안내 기준'(LOW_SCORE_TIP_THRESHOLD 50) 미만이어야 한다. Mock 의 틀린 음소 GOP 는 약 -5.86 →
# 기본 GOP_SCORE_FLOOR -10 에서 약 41점 (FLOOR -5 였을 때는 0점)
HIGH, LOW = 90.0, 50.0


def mel_for(g2p, frames_per_phoneme=8):
    """음소당 출력 8프레임(0.16초) 분량의 멜 (값은 Mock 에서 쓰이지 않음)."""
    return torch.zeros(len(g2p.phonemes) * frames_per_phoneme * 2, 80)


def flat(words):
    return [p for w in words for p in w.phonemes]


def assert_ordered(phonemes):
    for p in phonemes:
        assert p.start_sec < p.end_sec
    for a, b in itertools.pairwise(phonemes):
        assert a.end_sec <= b.start_sec


@pytest.mark.parametrize("text", SENTENCES)
def test_correct_pronunciation(text):
    g2p = sentence_to_phonemes(text)
    lp = MockPhonemeModel(g2p.phonemes).predict(mel_for(g2p))
    res = evaluate_phonemes(lp, g2p)

    assert res.status == "ok" and res.retry_reason is None
    assert [w.word for w in res.words] == [w.word for w in g2p.words]
    phonemes = flat(res.words)
    assert [p.expected for p in phonemes] == g2p.phonemes  # 순서대로
    assert all(p.score >= HIGH for p in phonemes)
    assert all(w.score >= HIGH for w in res.words)
    assert all(p.error_type is None and p.tip is None and p.heard == p.expected for p in phonemes)
    assert_ordered(phonemes)


@pytest.mark.parametrize("text", SENTENCES)
def test_substituted_phoneme_only_is_low(text):
    g2p = sentence_to_phonemes(text)
    for pos in range(len(g2p.phonemes)):
        heard = "Z" if g2p.phonemes[pos] != "Z" else "S"
        lp = MockPhonemeModel(g2p.phonemes, substitutions={pos: heard}).predict(mel_for(g2p))
        res = evaluate_phonemes(lp, g2p)

        assert res.status == "ok", (pos, res.retry_reason)
        scores = [p.score for p in flat(res.words)]
        assert scores[pos] <= LOW, (pos, scores)
        assert all(s >= HIGH for i, s in enumerate(scores) if i != pos), (pos, scores)
        assert_ordered(flat(res.words))


def test_korean_r_l_confusion_lowers_only_r():
    g2p = sentence_to_phonemes("really")  # R IY L IY
    lp = MockPhonemeModel(g2p.phonemes, substitutions={"R": "L"}).predict(mel_for(g2p))
    scores = [p.score for p in flat(evaluate_phonemes(lp, g2p).words)]
    assert scores[0] <= LOW and min(scores[1:]) >= HIGH


@pytest.mark.parametrize("text", SENTENCES)
def test_completely_different_matrix_is_retry(text):
    g2p = sentence_to_phonemes(text)
    other = sentence_to_phonemes("Blue whales eat krill daily.")
    lp = MockPhonemeModel(other.phonemes).predict(mel_for(g2p))
    res = evaluate_phonemes(lp, g2p)
    assert res.status == "retry" and res.retry_reason == "text_mismatch"
    assert res.words is None
    assert res.validity.confidence < min_align_confidence(get_settings())


def test_random_matrix_is_retry():
    torch.manual_seed(0)
    g2p = sentence_to_phonemes("I think so.")
    lp = torch.randn(120, NUM_PHONEMES).mul(3).log_softmax(-1)
    assert evaluate_phonemes(lp, g2p).retry_reason == "text_mismatch"


def test_too_short_for_sentence():
    g2p = sentence_to_phonemes("Thank you very much.")
    lp = MockPhonemeModel(g2p.phonemes).predict(mel_for(g2p))
    res = evaluate_phonemes(lp, g2p, speech_sec=0.1)
    assert res.retry_reason == "too_short" and res.alignment is None


def test_too_slow_for_sentence():
    g2p = sentence_to_phonemes("I think so.")
    lp = MockPhonemeModel(g2p.phonemes).predict(mel_for(g2p))
    assert evaluate_phonemes(lp, g2p, speech_sec=10.0).retry_reason == "too_slow"


def test_infeasible_alignment_maps_to_too_short(monkeypatch):
    monkeypatch.setenv("MIN_SEC_PER_PHONEME", "0")
    get_settings.cache_clear()
    g2p = sentence_to_phonemes("Thank you very much.")
    lp = MockPhonemeModel(g2p.phonemes).predict(torch.zeros(10, 80))  # 5프레임 < 음소 수
    assert evaluate_phonemes(lp, g2p).retry_reason == "too_short"


def test_time_offset_and_seconds():
    g2p = sentence_to_phonemes("I think so.")  # 7 음소 x 8프레임 x 0.02초
    lp = MockPhonemeModel(g2p.phonemes).predict(mel_for(g2p))
    phonemes = flat(evaluate_phonemes(lp, g2p, time_offset_sec=0.4).words)
    assert (phonemes[0].start_sec, phonemes[0].end_sec) == (0.4, 0.56)
    assert phonemes[-1].end_sec == pytest.approx(0.4 + 7 * 0.16)


def test_word_score_min(monkeypatch):
    monkeypatch.setenv("WORD_SCORE_AGG", "min")
    get_settings.cache_clear()
    g2p = sentence_to_phonemes("think")
    lp = MockPhonemeModel(g2p.phonemes, substitutions={0: "S"}).predict(mel_for(g2p))
    word = evaluate_phonemes(lp, g2p).words[0]
    assert word.score == min(p.score for p in word.phonemes) < LOW
    assert word.error_prob == pytest.approx(round(1 - word.score / 100, 3))


def test_fits_response_schema():
    g2p = sentence_to_phonemes("Walk down the street.")
    lp = MockPhonemeModel(g2p.phonemes, substitutions={"S": "SH"}).predict(mel_for(g2p))
    res = evaluate_phonemes(lp, g2p)
    EvaluateResponse.model_validate({
        "status": res.status, "retry_reason": res.retry_reason,
        "sentence": {"text": "Walk down the street.", "score": 80, "score_source": "formula"},
        "words": [w.model_dump() for w in res.words],
        "intonation": None,
        "meta": {"model_backend": "mock", "latency_ms": 1.0},
    })


def test_empty_sentence_rejected():
    with pytest.raises(ValueError):
        evaluate_phonemes(torch.zeros(10, NUM_PHONEMES), sentence_to_phonemes("?!"))


def test_long_sentence_over_64_phonemes_is_scored():
    """정답 음소 64개 이상인 긴 문장도 정렬·점수까지 끝난다 (예전에는 정렬 되짚기 int8 넘침으로 OverflowError)."""
    text = ("He tells us that at this festive season of the year, with Christmas and roast beef looming before us, "
            "similes drawn from eating and its results occur most readily to the mind.")
    g2p = sentence_to_phonemes(text)
    assert len(g2p.phonemes) >= 64
    res = evaluate_phonemes(MockPhonemeModel(g2p.phonemes).predict(mel_for(g2p)), g2p)
    assert res.status == "ok"
    assert len([p for w in res.words for p in w.phonemes if p.expected]) == len(g2p.phonemes)
