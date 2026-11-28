"""G2P: 영어 문장 → 단어별 ARPAbet 음소열 (강세 숫자 제거).

단어 조회 순서는 g2p_en 과 같다: 동형이의어(품사로 선택) → CMUdict 첫 발음 → g2p_en 신경망 예측(oov=True).
토큰화는 직접 해서 원래 단어(대소문자 유지)와 음소의 대응을 보존한다.

NLTK 데이터(cmudict, 품사 태거)가 없으면 자동 다운로드하고, 실패하면 G2PResourceError 를 던진다.
g2p_en 은 import 시점에 NLTK 데이터를 조용히 내려받으려 하므로, 반드시 ensure_nltk_data() 뒤에 import 한다.
"""

from __future__ import annotations

import re
import threading
import unicodedata
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from app.core.config import Settings, get_settings
from app.core.constants import ARPABET_PHONEMES

if TYPE_CHECKING:
    from g2p_en import G2p

# (nltk.data.find 경로, nltk.download 패키지 이름)
NLTK_RESOURCES: tuple[tuple[str, str], ...] = (
    ("corpora/cmudict.zip", "cmudict"),
    # g2p_en 이 import 시점에 존재를 확인한다 (없으면 조용히 다운로드 시도)
    ("taggers/averaged_perceptron_tagger.zip", "averaged_perceptron_tagger"),
    # NLTK 3.9+ 의 pos_tag 가 실제로 사용하는 태거
    ("taggers/averaged_perceptron_tagger_eng/", "averaged_perceptron_tagger_eng"),
)

_VALID = frozenset(ARPABET_PHONEMES)
_SPLIT = re.compile(r"[\s\-‐-―/]+")  # 공백, 하이픈/대시, 슬래시
_EDGE = re.compile(r"^[\W_]+|[\W_]+$")  # 앞뒤 구두점 (악센트 문자는 글자로 취급)
_HAS_ALNUM = re.compile(r"[A-Za-z0-9]")  # 악센트 제거 후 판정
_QUOTES = str.maketrans({"‘": "'", "’": "'", "ʼ": "'", "`": "'"})


class G2PResourceError(RuntimeError):
    """NLTK 데이터를 찾지도 내려받지도 못함."""


@dataclass(frozen=True)
class WordPhonemes:
    word: str  # 구두점 제거, 원래 대소문자·악센트 유지 (응답의 words[].word)
    normalized: str  # 소문자 + 악센트 제거, 사전 조회 키
    phonemes: list[str]
    oov: bool  # CMUdict 에 없어 g2p_en 예측을 사용함


@dataclass(frozen=True)
class G2PResult:
    words: list[WordPhonemes]
    phonemes: list[str] = field(default_factory=list)  # 문장 전체 음소열
    phoneme_to_word: list[int] = field(default_factory=list)  # phonemes[i] 가 속한 words 인덱스

    @classmethod
    def from_words(cls, words: list[WordPhonemes]) -> G2PResult:
        phonemes = [p for w in words for p in w.phonemes]
        mapping = [i for i, w in enumerate(words) for _ in w.phonemes]
        return cls(words=words, phonemes=phonemes, phoneme_to_word=mapping)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# NLTK 데이터
# ---------------------------------------------------------------------------
def _missing_resources() -> list[str]:
    import nltk

    missing = []
    for path, pkg in NLTK_RESOURCES:
        try:
            nltk.data.find(path)
        except LookupError:
            missing.append(pkg)
    return missing


def ensure_nltk_data(settings: Settings | None = None) -> None:
    import nltk

    s = settings or get_settings()
    if s.NLTK_DATA_DIR and s.NLTK_DATA_DIR not in nltk.data.path:
        nltk.data.path.insert(0, s.NLTK_DATA_DIR)

    missing = _missing_resources()
    if not missing:
        return

    errors: list[str] = []
    if s.NLTK_AUTO_DOWNLOAD:
        for pkg in missing:
            try:
                if not nltk.download(pkg, download_dir=s.NLTK_DATA_DIR, quiet=True, raise_on_error=True):
                    errors.append(f"{pkg}: download returned False")
            except Exception as e:  # noqa: BLE001 — nltk.download 는 네트워크·파일 오류를 여러 종류로 던진다
                errors.append(f"{pkg}: {e}")
        missing = _missing_resources()
    if missing:
        target = f"-d {s.NLTK_DATA_DIR} " if s.NLTK_DATA_DIR else ""
        detail = f" (다운로드 오류: {'; '.join(errors)})" if errors else ""
        raise G2PResourceError(
            f"G2P 에 필요한 NLTK 데이터가 없습니다: {', '.join(missing)}{detail}. "
            f"네트워크가 되는 곳에서 `python -m nltk.downloader {target}{' '.join(missing)}` 를 실행하거나 "
            "NLTK_DATA_DIR 로 데이터 위치를 지정하세요."
        )


_g2p_lock = threading.Lock()


@lru_cache
def get_g2p() -> G2p:
    """g2p_en.G2p 싱글턴 (CMUdict 로딩에 약 1초)."""
    with _g2p_lock:
        ensure_nltk_data()
        from g2p_en import G2p

        return G2p()


# ---------------------------------------------------------------------------
# 변환
# ---------------------------------------------------------------------------
def strip_stress(phonemes: list[str]) -> list[str]:
    out = [p.rstrip("012") for p in phonemes if p.strip()]
    bad = [p for p in out if p not in _VALID]
    if bad:
        raise ValueError(f"non-ARPAbet phonemes from G2P: {bad}")
    return out


def normalize_word(word: str) -> str:
    """사전 조회 키: 소문자, 악센트 제거 (café → cafe)."""
    decomposed = unicodedata.normalize("NFKD", word.lower())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")


def tokenize(text: str) -> list[str]:
    """문장 → 단어 목록 (앞뒤 구두점 제거, 대소문자·악센트 유지). 하이픈 단어는 나눈다."""
    text = unicodedata.normalize("NFC", text.translate(_QUOTES))
    words = (_EDGE.sub("", chunk) for chunk in _SPLIT.split(text))
    return [w for w in words if _HAS_ALNUM.search(normalize_word(w))]


def _lookup(g2p: G2p, key: str, pos: str | None) -> tuple[list[str], bool]:
    """(강세 포함 음소열, oov). g2p_en.G2p.__call__ 의 단어 처리 규칙과 동일."""
    if pos is not None and key in g2p.homograph2features:
        pron1, pron2, pos1 = g2p.homograph2features[key]
        return (pron1 if pos.startswith(pos1) else pron2), False
    if key in g2p.cmu:
        return g2p.cmu[key][0], False
    return g2p.predict(key), True


def _word_phonemes(g2p: G2p, word: str, pos: str | None) -> WordPhonemes:
    key = normalize_word(word)
    if any(c.isdigit() for c in key):
        # 숫자는 영어 단어로 풀어서 발음 ("3" → three, "21st" → twenty-first)
        from g2p_en.expand import normalize_numbers

        parts = [normalize_word(p) for p in tokenize(normalize_numbers(key))]
        prons = [_lookup(g2p, p, None) for p in parts if not any(c.isdigit() for c in p)]
        phonemes = [ph for pron, _ in prons for ph in pron]
        oov = any(o for _, o in prons)
    else:
        phonemes, oov = _lookup(g2p, key, pos)
    return WordPhonemes(word=word, normalized=key, phonemes=strip_stress(list(phonemes)), oov=oov)


def sentence_to_phonemes(text: str, g2p: G2p | None = None) -> G2PResult:
    """문장 → 단어별 음소열 + 전체 음소열 + 음소→단어 인덱스."""
    words = tokenize(text)
    if not words:
        return G2PResult.from_words([])

    g2p = g2p or get_g2p()
    from nltk import pos_tag  # 동형이의어 선택용 (g2p_en 과 동일하게 소문자로 태깅)

    tags = [t for _, t in pos_tag([normalize_word(w) for w in words])]
    return G2PResult.from_words([_word_phonemes(g2p, w, t) for w, t in zip(words, tags, strict=True)])
