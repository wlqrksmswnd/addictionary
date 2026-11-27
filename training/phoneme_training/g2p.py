"""문장 → ARPAbet 39 음소열 (강세 숫자 제거). CMUdict 우선, 사전에 없는 단어만 g2p_en 신경망 예측.

백엔드(app/services/g2p.py)도 g2p_en 을 쓰므로 정답 음소 표기가 같은 기준이 된다.
단어 단위로 메모이즈해 LibriSpeech 전체(약 3만 문장)도 수 분 안에 끝난다.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from pathlib import Path

logger = logging.getLogger(__name__)

_STRESS = re.compile(r"\d")
_WORD = re.compile(r"[a-z']+")


def strip_stress(phone: str) -> str:
    return _STRESS.sub("", phone).upper()


class Phonemizer:
    """
    Args:
        allowed: 허용 음소 집합 (Vocab.arpabet). 그 밖의 기호는 버린다.
        use_cmudict: CMUdict(nltk, g2p_en 이 쓰는 것) 조회 여부.
        oov: 사전에 없는 단어 처리 — "g2p_en"(신경망 예측) | "skip"(단어 버림) | "error".
        extra_lexicon: {단어: "AH0 B ..."} JSON 경로. CMUdict 보다 먼저 본다 (고유명사 보정·테스트용).
    """

    def __init__(self, allowed: frozenset[str], use_cmudict: bool = True, oov: str = "g2p_en",
                 extra_lexicon: str | Path | None = None) -> None:
        if oov not in ("g2p_en", "skip", "error"):
            raise ValueError(f"g2p.oov 는 g2p_en|skip|error 중 하나: {oov!r}")
        self.allowed = allowed
        self.oov = oov
        self.lexicon: dict[str, list[str]] = {}
        if extra_lexicon:
            raw = json.loads(Path(extra_lexicon).read_text(encoding="utf-8"))
            self.lexicon = {k.lower(): v.split() if isinstance(v, str) else list(v) for k, v in raw.items()}
        self._cmu: dict[str, list[list[str]]] | None = None
        self._g2p = None
        self.use_cmudict = use_cmudict
        self._memo: dict[str, list[str]] = {}
        self.stats = {"words": 0, "oov_predicted": 0, "oov_skipped": 0, "dropped_symbols": 0}

    def _load_g2p(self):
        if self._g2p is None:
            try:
                from g2p_en import G2p  # 첫 import 때 nltk 데이터를 내려받는다
            except ImportError as e:
                raise ImportError("g2p_en 이 필요합니다: pip install g2p_en") from e
            self._g2p = G2p()
        return self._g2p

    def _cmudict(self) -> dict[str, list[list[str]]]:
        if self._cmu is None:
            self._cmu = self._load_g2p().cmu if self.use_cmudict else {}
        return self._cmu

    def _lookup(self, word: str) -> list[str] | None:
        if word in self.lexicon:
            return self.lexicon[word]
        if self.use_cmudict:
            prons = self._cmudict().get(word)
            if prons:
                return prons[0]  # 첫 번째 발음 (백엔드 g2p_en 과 같은 선택)
        return None

    def word(self, word: str) -> list[str]:
        if word in self._memo:
            return self._memo[word]
        self.stats["words"] += 1
        raw = self._lookup(word)
        if raw is None:
            if self.oov == "error":
                raise KeyError(f"발음 사전에 없는 단어: {word!r}")
            if self.oov == "skip":
                self.stats["oov_skipped"] += 1
                raw = []
            else:
                self.stats["oov_predicted"] += 1
                raw = self._load_g2p().predict(word)
        phones = []
        for p in raw:
            q = strip_stress(p)
            if q in self.allowed:
                phones.append(q)
            else:
                self.stats["dropped_symbols"] += 1
        self._memo[word] = phones
        return phones

    def sentence(self, text: str) -> list[str]:
        out: list[str] = []
        for w in _WORD.findall(text.lower()):
            w = w.strip("'")
            if w:
                out.extend(self.word(w))
        return out


def build_phonemizer(cfg: dict | None, allowed: frozenset[str]) -> Callable[[str], list[str]] | Phonemizer:
    cfg = cfg or {}
    return Phonemizer(allowed, use_cmudict=cfg.get("use_cmudict", True), oov=cfg.get("oov", "g2p_en"),
                      extra_lexicon=cfg.get("extra_lexicon"))
