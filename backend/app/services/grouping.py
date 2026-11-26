"""음소 단위 결과를 단어 단위로 묶는다.

정렬·GOP·오류 판별 결과(음소별)를 응답의 words[].phonemes[] 구조로 만들 때 쓴다.
삽입(insertion) 음소는 정답 음소열에 없으므로, 호출하는 쪽에서 붙일 단어 인덱스를 정해 넘긴다.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class WordGroup(Generic[T]):
    index: int
    word: str
    items: list[T] = field(default_factory=list)


def group_by_word(words: Sequence[str], items: Sequence[T], word_index: Sequence[int]) -> list[WordGroup[T]]:
    """
    Args:
        words: 문장의 단어 목록 (G2PResult.words 의 word)
        items: 음소별 결과 (임의 타입)
        word_index: items[i] 가 속한 단어 인덱스 (G2PResult.phoneme_to_word, 삽입 음소는 호출자가 지정)

    Returns:
        단어 순서대로 WordGroup 목록. 음소가 하나도 없는 단어도 빈 items 로 포함한다.
        각 그룹 안의 items 는 입력 순서를 유지한다.
    """
    if len(items) != len(word_index):
        raise ValueError(f"items ({len(items)}) and word_index ({len(word_index)}) length mismatch")

    groups = [WordGroup(index=i, word=w) for i, w in enumerate(words)]
    for item, idx in zip(items, word_index, strict=True):
        if not 0 <= idx < len(groups):
            raise ValueError(f"word index {idx} out of range for {len(groups)} words")
        groups[idx].items.append(item)
    return groups
