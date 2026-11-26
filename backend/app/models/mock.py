"""테스트·개발용 가짜 음소 인식 모델.

정답 음소열을 받아, 출력 프레임을 음소 개수만큼 균등하게 나누고
각 구간에서 해당 음소의 확률이 높은 로그확률 행렬을 만든다.
`substitutions` 로 일부 음소를 다른 음소로 바꿔 '발음 오류' 상황을 흉내낼 수 있다.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from itertools import pairwise

import torch
from torch import Tensor

from app.core.constants import (
    BLANK_INDEX,
    N_MELS,
    NUM_PHONEMES,
    PHONEME_TO_INDEX,
    model_output_length,
)
from app.models.base import PhonemeModel

# 키: 정답 음소열에서의 위치(int) 또는 음소 이름(str, 해당 음소 전부)
# 값: 대신 '들린' 음소 이름
Substitutions = Mapping[int | str, str]


class MockPhonemeModel(PhonemeModel):
    """
    Args:
        phonemes: 정답 음소열 (예: ["HH", "AH", "L", "OW"]). None 이면 모든 프레임이 blank.
        substitutions: 오류 주입. 위치 키가 음소 이름 키보다 우선한다.
            - {2: "R"}      → 3번째 음소를 R 로 들린 것처럼
            - {"R": "L"}    → 모든 R 을 L 로 (한국인 R/L 혼동 흉내)
        target_prob: 각 구간에서 (들린) 음소에 줄 확률. 나머지 클래스는 (1 - p) / 39 씩.

    구간 분할: 출력 프레임 T' 를 N 개 음소에 균등 분배한다
    (경계 = round(i * T' / N)). T' < N 이면 일부 음소는 0프레임이 된다.
    """

    def __init__(
        self,
        phonemes: Sequence[str] | None = None,
        substitutions: Substitutions | None = None,
        target_prob: float = 0.9,
    ) -> None:
        if not 1.0 / NUM_PHONEMES < target_prob < 1.0:
            raise ValueError(
                f"target_prob must be in (1/{NUM_PHONEMES}, 1), got {target_prob}"
            )
        self.phonemes: list[str] = list(phonemes) if phonemes else []
        self.substitutions: dict[int | str, str] = dict(substitutions or {})
        self.target_prob = target_prob

        for p in self.phonemes:
            _check_phoneme(p)
        for key, heard in self.substitutions.items():
            _check_phoneme(heard)
            if isinstance(key, str):
                _check_phoneme(key)
            elif not 0 <= key < len(self.phonemes):
                raise ValueError(
                    f"substitution position {key} out of range for "
                    f"{len(self.phonemes)} phonemes"
                )

    @property
    def heard_phonemes(self) -> list[str]:
        """오류 주입을 적용한 뒤 실제로 '들린' 음소열."""
        heard = []
        for i, p in enumerate(self.phonemes):
            if i in self.substitutions:
                heard.append(self.substitutions[i])
            elif p in self.substitutions:
                heard.append(self.substitutions[p])
            else:
                heard.append(p)
        return heard

    def segment_bounds(self, num_output_frames: int) -> list[tuple[int, int]]:
        """음소별 [start, end) 출력 프레임 구간."""
        n = len(self.phonemes)
        edges = [round(i * num_output_frames / n) for i in range(n + 1)]
        return list(pairwise(edges))

    def predict(self, mel: Tensor) -> Tensor:
        if mel.dim() != 2 or mel.shape[1] != N_MELS:
            raise ValueError(f"mel must have shape [T, {N_MELS}], got {tuple(mel.shape)}")

        t_out = model_output_length(mel.shape[0])
        low = math.log((1.0 - self.target_prob) / (NUM_PHONEMES - 1))
        high = math.log(self.target_prob)

        log_probs = torch.full((t_out, NUM_PHONEMES), low, dtype=torch.float32)
        if not self.phonemes:
            log_probs[:, BLANK_INDEX] = high
            return log_probs

        for (start, end), heard in zip(self.segment_bounds(t_out), self.heard_phonemes, strict=True):
            log_probs[start:end, PHONEME_TO_INDEX[heard]] = high
        return log_probs


def _check_phoneme(p: str) -> None:
    if p not in PHONEME_TO_INDEX or PHONEME_TO_INDEX[p] == BLANK_INDEX:
        raise ValueError(f"unknown ARPAbet phoneme: {p!r}")
