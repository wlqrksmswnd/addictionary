"""Mock 모델로 정렬·GOP 결과를 표로 출력한다.

실행: python -m scripts.demo_alignment
retry 인 경우 응답에는 words 가 없지만, 정렬까지 진행됐다면 진단용으로 음소별 구간과 GOP 를 함께 출력한다.
"""

from __future__ import annotations

import torch

from app.models.mock import MockPhonemeModel
from app.services.g2p import sentence_to_phonemes
from app.services.gop import compute_gops
from app.services.scoring import build_words, evaluate_phonemes

FRAMES_PER_PHONEME = 8  # 출력 프레임 기준 (0.16초)

# (설명, 목표 문장, Mock 이 '들은' 문장, 오류 주입)
SAMPLES = [
    ("정상 발음", "I think so.", None, None),
    ("TH → S (think → sink)", "I think so.", None, {"TH": "S"}),
    ("R → L (really → lilly)", "I really like it.", None, {"R": "L"}),
    ("V → B, F → P", "Thank you very much for the coffee.", None, {"V": "B", "F": "P"}),
    ("다른 문장을 읽음", "Walk down the street.", "Blue whales eat krill daily.", None),
]


def main() -> None:
    for title, text, heard_text, subs in SAMPLES:
        g2p = sentence_to_phonemes(text)
        heard = sentence_to_phonemes(heard_text).phonemes if heard_text else g2p.phonemes
        mel = torch.zeros(len(g2p.phonemes) * FRAMES_PER_PHONEME * 2, 80)
        log_probs = MockPhonemeModel(heard, substitutions=subs).predict(mel)
        res = evaluate_phonemes(log_probs, g2p)
        v = res.validity

        print(f"\n=== {title}: \"{text}\"")
        conf = f"{v.confidence:.3f}" if v.confidence is not None else "-"
        print(f"status={res.status} retry_reason={res.retry_reason} "
              f"confidence={conf} sec/phoneme={v.sec_per_phoneme:.3f}")
        words = res.words
        if words is None and res.alignment is not None:
            print("(진단용 — retry 라서 응답에는 포함되지 않음)")
            words = build_words(g2p, res.alignment, compute_gops(log_probs, res.alignment))
        if not words:
            continue
        print(f"{'word':<14}{'phoneme':<9}{'start':>7}{'end':>7}{'gop':>9}{'score':>7}")
        for w in words:
            for i, p in enumerate(w.phonemes):
                label = f"{w.word} ({w.score:.0f})" if i == 0 else ""
                print(f"{label:<14}{p.expected:<9}{p.start_sec:>7.2f}{p.end_sec:>7.2f}{p.gop:>9.3f}{p.score:>7.1f}")


if __name__ == "__main__":
    main()
