"""IPA 토큰열 → ARPAbet 39. 변환표는 configs/ipa_to_arpabet.json (코드에 두지 않음).

처리 순서 (토큰 = 공백으로 나뉜 기호 하나)
1. ignore_chars(강세·장음 표시 등) 제거, 빈 토큰과 blank_token('***') 제거
2. merge_pairs: 인접한 두 기호를 이중모음으로 (a ɪ→AY, a ʊ→AW, e ɪ→EY, o ʊ→OW, ɔ ɪ→OY)
3. er_merge (옵션): ə/ɜ + r/ɹ 이고 그 다음 토큰이 모음이 아니면(음절 끝 r) ER 한 개로
4. lone_vowels: 홀로 남은 a/e/o → 설정값 (기본 a→AA, e→EH, o→OW)
5. map: 나머지 단일 기호. 없는 기호는 unmapped 로 돌려준다 (호출한 쪽이 문장을 제외)
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from ..vocab import REPO_ROOT

DEFAULT_TABLE = REPO_ROOT / "training" / "configs" / "ipa_to_arpabet.json"
ARPABET_VOWELS = frozenset({"AA", "AE", "AH", "AO", "AW", "AY", "EH", "ER", "EY", "IH", "IY", "OW", "OY", "UH", "UW"})


@dataclass
class ConvertResult:
    phonemes: list[str]
    unmapped: list[str] = field(default_factory=list)
    er_merged: int = 0
    er_blocked: int = 0  # ə r 이지만 다음이 모음이라 합치지 않은 수
    lone: Counter = field(default_factory=Counter)


class IpaConverter:
    def __init__(self, table_path: str | Path | None = None, merge_er: bool = True) -> None:
        t = json.loads(Path(table_path or DEFAULT_TABLE).read_text(encoding="utf-8"))
        self.blank = t["blank_token"]
        self.ignore = "".join(t.get("ignore_chars", []))
        self.junk = frozenset(t.get("junk_symbols", []))
        self.pairs = {tuple(k.split()): v for k, v in t["merge_pairs"].items()}
        er = t.get("er_merge", {})
        self.er_first = frozenset(er.get("first", []))
        self.er_r = frozenset(er.get("r", []))
        self.lone_vowels = {k: v for k, v in t.get("lone_vowels", {}).items() if not k.startswith("_")}
        self.map = dict(t["map"])
        self.merge_er = merge_er
        for name, val in [*self.map.items(), *self.pairs.items(), *self.lone_vowels.items()]:
            if val not in ARPABET_VOWELS and not val.isupper():
                raise ValueError(f"변환표 값이 ARPAbet 이 아닙니다: {name} -> {val}")

    def clean(self, token: str) -> str:
        return token.translate({ord(c): None for c in self.ignore}).strip()

    def tokens(self, seq: list[str]) -> list[str]:
        """빈칸('***')과 무시 문자를 뺀 토큰열."""
        out = []
        for tok in seq:
            if tok == self.blank:
                continue
            c = self.clean(tok)
            if c and c != self.blank:
                out.append(c)
        return out

    def is_junk(self, token: str) -> bool:
        return self.clean(token) in self.junk

    def _single(self, tok: str) -> str | None:
        return self.lone_vowels.get(tok) or self.map.get(tok)

    def _is_vowel(self, tok: str) -> bool:
        return self._single(tok) in ARPABET_VOWELS

    def convert(self, seq: list[str]) -> ConvertResult:
        toks = self.tokens(seq)
        res = ConvertResult([])
        i = 0
        while i < len(toks):
            a = toks[i]
            b = toks[i + 1] if i + 1 < len(toks) else None
            if b is not None and (a, b) in self.pairs:
                res.phonemes.append(self.pairs[(a, b)])
                i += 2
                continue
            if b is not None and a in self.er_first and b in self.er_r:
                nxt = toks[i + 2] if i + 2 < len(toks) else None
                if nxt is not None and self._is_vowel(nxt):
                    res.er_blocked += 1
                elif self.merge_er:
                    res.phonemes.append("ER")
                    res.er_merged += 1
                    i += 2
                    continue
            if a in self.lone_vowels:
                res.lone[a] += 1
            p = self._single(a)
            if p is None:
                res.unmapped.append(a)
            else:
                res.phonemes.append(p)
            i += 1
        return res

    def er_candidates(self, seq: list[str]) -> int:
        """merge_er 설정과 무관하게 '합칠 수 있는' ə r 자리 수 (옵션을 끈 경우 영향 건수 보고용)."""
        toks = self.tokens(seq)
        n = 0
        for i in range(len(toks) - 1):
            if toks[i] in self.er_first and toks[i + 1] in self.er_r:
                nxt = toks[i + 2] if i + 2 < len(toks) else None
                if nxt is None or not self._is_vowel(nxt):
                    n += 1
        return n
