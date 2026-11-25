"""수식 점수 보정기 (학습된 보정 모델이 준비되기 전까지 사용).

ScoreCalibrator 인터페이스를 따른다. 학습된 보정 모델도 같은 인터페이스로 구현하고 출력의 score_source 를
'calibration_model' 로 내면, 파이프라인은 코드 수정 없이 그 값을 응답에 그대로 쓴다.

문장 점수:
  발음 = (W_MEAN x 음소 점수 평균 + W_MIN x 음소 점수 최솟값) / (W_MEAN + W_MIN)
         - INSERTION_PENALTY x 삽입 수 / 단어 수        (단어별 삽입 감점의 평균)
  억양을 총점에 반영할 때(counts_toward_total) = (1 - INTONATION_WEIGHT) x 발음 + INTONATION_WEIGHT x 억양
  삽입이 하나라도 있으면 문장 점수는 100 이 되지 않는다 (반올림해도 최대 99.9).
"""

from __future__ import annotations

from typing import Any

from app.core.config import Settings, get_settings
from app.models.base import ScoreCalibrator


class FormulaCalibrator(ScoreCalibrator):
    score_source = "formula"

    def __init__(self, settings: Settings | None = None) -> None:
        s = settings or get_settings()
        total = s.SENTENCE_SCORE_W_MEAN + s.SENTENCE_SCORE_W_MIN
        if total <= 0:
            raise ValueError("SENTENCE_SCORE_W_MEAN + SENTENCE_SCORE_W_MIN must be > 0")
        self.w_mean = s.SENTENCE_SCORE_W_MEAN / total
        self.w_min = s.SENTENCE_SCORE_W_MIN / total
        self.w_intonation = s.INTONATION_WEIGHT
        self.insertion_penalty = s.INSERTION_PENALTY

    def predict(self, features: dict[str, Any]) -> dict[str, Any]:
        """
        features:
            phoneme_scores: list[float]   정답 음소들의 0~100 점수 (삽입 제외), 비어 있으면 안 됨
            word_scores: list[float]      (선택) 그대로 돌려준다
            intonation_score: float|None  (선택)
            intonation_counts_toward_total: bool (선택, 기본 False)
            insertion_count: int (선택, 기본 0)  삽입 음소 수
            word_count: int (선택, 기본 1)       단어 수
        returns:
            sentence_score, pronunciation_score, word_scores, score_source
        """
        scores = [float(x) for x in features.get("phoneme_scores") or []]
        if not scores:
            raise ValueError("phoneme_scores must not be empty")
        pron = self.w_mean * (sum(scores) / len(scores)) + self.w_min * min(scores)
        insertions = int(features.get("insertion_count") or 0)
        if insertions:
            pron -= self.insertion_penalty * insertions / max(1, int(features.get("word_count") or 1))

        sentence = pron
        intonation = features.get("intonation_score")
        if intonation is not None and features.get("intonation_counts_toward_total", False):
            sentence = (1 - self.w_intonation) * pron + self.w_intonation * float(intonation)

        top = 99.9 if insertions else 100.0  # 삽입이 있으면 100 불가 (감점이 작아 반올림으로 100 이 되는 경우 포함)
        clip = lambda v: max(0.0, min(top, v))  # noqa: E731
        return {
            "sentence_score": round(clip(sentence), 1),
            "pronunciation_score": round(clip(pron), 1),
            "word_scores": features.get("word_scores"),
            "score_source": self.score_source,
        }
