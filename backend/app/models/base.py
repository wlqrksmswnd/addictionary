"""모델 인터페이스.

서비스 계층은 이 추상 클래스로만 모델에 접근한다. 구현체(mock/public/custom)는
app/models/factory.py 에서 설정값 MODEL_BACKEND 로 교체한다.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from torch import Tensor


class PhonemeModel(ABC):
    """프레임별 음소 로그확률을 출력하는 음소 인식 모델."""

    @abstractmethod
    def predict(self, mel: Tensor) -> Tensor:
        """
        Args:
            mel: 로그 멜 스펙트로그램, shape [T, 80], float32, 발화 단위 정규화 완료.

        Returns:
            로그확률, shape [T // 2, 40], float32. 각 행은 log-softmax (exp 합 = 1).
            열 인덱스는 app.core.constants.PHONEMES 순서 (0 = blank).
        """


class ScoreCalibrator(ABC):
    """GOP 등 특징값을 받아 문장/단어 점수를 내는 점수 보정기.

    보정 모델이 준비되기 전까지는 수식 기반 구현체가 같은 인터페이스로 대신한다.
    """

    @abstractmethod
    def predict(self, features: dict[str, Any]) -> dict[str, Any]:
        """
        Args:
            features: 문장/단어/음소 단위 특징값 (GOP, 오류 수 등).

        Returns:
            문장/단어 점수 dict.
        """
