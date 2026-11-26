"""음소 순서표: backend/docs/model_contract.md 3절의 표를 그대로 읽어 쓴다 (0 = blank, 40 클래스).

표를 코드에 복사하지 않는 이유: 규약 문서가 바뀌면 학습 코드가 자동으로 따라가고, 어긋나면 바로 실패하게 하려고.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONTRACT = REPO_ROOT / "backend" / "docs" / "model_contract.md"
NUM_CLASSES = 40
BLANK_INDEX = 0
BLANK_TOKEN = "<blank>"

_SECTION = re.compile(r"^## 3\..*?(?=^## |\Z)", re.S | re.M)
_CELL_PAIR = re.compile(r"\|\s*(\d+)\s*\|\s*\*{0,2}([A-Za-z]+)\*{0,2}\s*(?=\|)")
_ARPABET = re.compile(r"^[A-Z]{1,2}$")


def parse_contract(text: str) -> tuple[str, ...]:
    """규약 문서 텍스트에서 (인덱스 → 음소) 표를 읽어 인덱스 순서의 튜플을 돌려준다."""
    m = _SECTION.search(text)
    if not m:
        raise ValueError("model_contract.md 에서 '## 3.' (음소 집합) 절을 찾지 못했습니다.")
    table: dict[int, str] = {}
    for line in m.group(0).splitlines():
        if not line.lstrip().startswith("|"):
            continue
        for idx, name in _CELL_PAIR.findall(line):
            i = int(idx)
            if i in table:
                raise ValueError(f"음소 표에 인덱스 {i} 가 두 번 나옵니다.")
            table[i] = name
    if sorted(table) != list(range(NUM_CLASSES)):
        raise ValueError(f"음소 표 인덱스가 0~{NUM_CLASSES - 1} 이 아닙니다: {sorted(table)}")
    if table[BLANK_INDEX].lower() != "blank":
        raise ValueError(f"0번은 blank 여야 합니다. 표의 0번: {table[BLANK_INDEX]!r}")
    phones = [BLANK_TOKEN]
    for i in range(1, NUM_CLASSES):
        p = table[i]
        if not _ARPABET.match(p):
            raise ValueError(f"인덱스 {i} 의 음소 {p!r} 가 강세 없는 ARPAbet 형식이 아닙니다.")
        phones.append(p)
    if len(set(phones)) != NUM_CLASSES:
        raise ValueError("음소 표에 중복된 음소가 있습니다.")
    return tuple(phones)


class Vocab:
    def __init__(self, phonemes: Sequence[str]) -> None:
        if len(phonemes) != NUM_CLASSES or phonemes[BLANK_INDEX] != BLANK_TOKEN:
            raise ValueError(f"음소 목록은 {NUM_CLASSES}개, 0번은 {BLANK_TOKEN} 이어야 합니다.")
        self.phonemes = tuple(phonemes)
        self.index = {p: i for i, p in enumerate(self.phonemes)}
        self.arpabet = frozenset(self.phonemes[1:])

    @classmethod
    def from_contract(cls, path: str | Path | None = None) -> Vocab:
        p = Path(path) if path else DEFAULT_CONTRACT
        if not p.is_file():
            raise FileNotFoundError(
                f"규약 문서가 없습니다: {p}. 저장소 전체(backend/ 포함)를 받았는지, paths.contract 설정을 확인하세요.")
        return cls(parse_contract(p.read_text(encoding="utf-8")))

    def __len__(self) -> int:
        return len(self.phonemes)

    def encode(self, phones: Iterable[str]) -> list[int]:
        out = []
        for p in phones:
            if p not in self.index or p == BLANK_TOKEN:
                raise KeyError(f"음소 집합에 없는 음소: {p!r}")
            out.append(self.index[p])
        return out

    def decode(self, ids: Iterable[int]) -> list[str]:
        return [self.phonemes[i] for i in ids]

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(list(self.phonemes), ensure_ascii=False, indent=1), encoding="utf-8")
