"""오디오 읽기. torchaudio.load 는 버전에 따라 torchcodec 이 필요해 soundfile 로 읽는다."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf
import torch

SAMPLE_RATE = 16_000


def audio_duration(path: str | Path) -> float:
    return float(sf.info(str(path)).duration)


def load_audio(path: str | Path, sample_rate: int = SAMPLE_RATE) -> torch.Tensor:
    """→ [N] float32, 모노, sample_rate Hz."""
    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    wav = torch.from_numpy(np.ascontiguousarray(data.mean(axis=1)))
    if sr != sample_rate:
        import torchaudio.functional as AF

        wav = AF.resample(wav, sr, sample_rate)
    return wav


def normalize(wav: torch.Tensor, eps: float = 1e-7) -> torch.Tensor:
    """발화 단위 평균 0·분산 1 (wav2vec2 feature extractor 의 do_normalize 와 같은 식). 내보낸 모델도 똑같이 한다."""
    return (wav - wav.mean()) / torch.sqrt(wav.var(unbiased=False) + eps)
