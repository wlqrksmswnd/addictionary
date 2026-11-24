"""Mock 모델로 정렬·GOP·오류 판별 결과를 표로 출력한다.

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
    ("어말 T 탈락 + 모음 삽입 (sit → si, down → downu)", "Sit down.", "S IH D AW N AH", None),
    ("다른 문장을 읽음", "Walk down the street.", "Blue whales eat krill daily.", None),
]


def main() -> None:
    for title, text, heard_text, subs in SAMPLES:
        g2p = sentence_to_phonemes(text)
        if heard_text is None:
            heard = g2p.phonemes
        elif heard_text.isupper():  # 음소열을 직접 지정
            heard = heard_text.split()
        else:
            heard = sentence_to_phonemes(heard_text).phonemes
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
        print(f"{'word':<14}{'exp':<5}{'heard':<6}{'start':>6}{'end':>6}{'gop':>8}{'score':>7}  error / tip")
        for w in words:
            for i, p in enumerate(w.phonemes):
                label = f"{w.word} ({w.score:.0f})" if i == 0 else ""
                gop = f"{p.gop:8.3f}" if p.gop is not None else f"{'-':>8}"
                err = f"  {p.error_type}: {p.tip or '(문구 없음)'}" if p.error_type else ""
                print(f"{label:<14}{p.expected or '-':<5}{p.heard or '-':<6}"
                      f"{p.start_sec:6.2f}{p.end_sec:6.2f}{gop}{p.score:7.1f}{err}")


if __name__ == "__main__":
    main()
