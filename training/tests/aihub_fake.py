"""가짜 AI Hub 라벨/음성 생성 (실제 형식: utf-8-sig JSON, itemScript.contents[] (문장 여러 개 가능), recorder.recorderId, fileNm)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import soundfile as sf


def label(file_nm: str, speaker: str | None, sentence: str | None, std: str | None, act: str | None,
          tag: str | None, art: float = 3.5, pro: float = 3.0) -> dict:
    return {
        "fileNm": file_nm,
        "recorder": {"recorderId": speaker},
        "itemScript": {
            "contents": [{"sentence": sentence, "transAnsw": std, "phonemeText": act, "tagging": tag}],
            "rating": {"articulationScore": art, "prosodyScore": pro},
        },
    }


def multi_label(file_nm: str, speaker: str | None, sentences: list[tuple], art: float = 3.5, pro: float = 3.0) -> dict:
    """contents 에 문장이 여러 개인 라벨. sentences = [(sentence, transAnsw, phonemeText, tagging), ...]"""
    d = label(file_nm, speaker, None, None, None, None, art, pro)
    d["itemScript"]["contents"] = [{"sentence": s, "transAnsw": std, "phonemeText": act, "tagging": tag}
                                   for s, std, act, tag in sentences]
    return d


def write_label(root: Path, d: dict, name: str | None = None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    p = root / f"{name or d['fileNm']}.json"
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8-sig")  # BOM 포함
    return p


def write_wav(root: Path, file_nm: str, sec: float = 1.3, seed: int = 0) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    t = np.arange(int(sec * 16000)) / 16000
    wav = 0.3 * np.sin(2 * np.pi * rng.uniform(150, 400) * t) + 0.02 * rng.standard_normal(t.size)
    p = root / f"{file_nm}.wav"
    sf.write(str(p), wav.astype(np.float32), 16000)
    return p


# 정상 문장 몇 가지: (문장, 표준 IPA, 실제 IPA, tagging)
GOOD = [
    ("I think", "a ɪ θ ɪ ŋ k", "a ɪ s ɪ ŋ k", "C C S C C C"),
    ("the teacher", "ð ə t i tʃ ə r", "d ə t i tʃ ə r", "S C C C C C C"),
    ("say no", "s e ɪ n o ʊ", "s e *** n o ***", "C C D C C D"),
    ("cat", "k æ t ***", "k æ t ə", "C C C I"),
]


def make_dataset(root: Path, n_speakers: int = 10, per_speaker: int = 3) -> tuple[Path, Path]:
    labels, audio = root / "VL", root / "VS"
    k = 0
    for s in range(n_speakers):
        for u in range(per_speaker):
            sent, std, act, tag = GOOD[(s + u) % len(GOOD)]
            nm = f"spk{s:02d}_{u}"
            write_label(labels / f"sub{s % 2}", label(nm, f"R{s:03d}", sent, std, act, tag))
            write_wav(audio / f"sub{s % 3}", nm, seed=k)
            k += 1
    return labels, audio
