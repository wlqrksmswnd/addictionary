"""로그 멜 스펙트로그램 + 발화 단위 평균/분산 정규화.

고정 규약(CLAUDE.md): 16kHz, 윈도우 400(25ms), 홉 160(10ms), 80 mel bins.
규약에 없는 세부값(n_fft, center, f_min/f_max, eps)은 Settings 의 MEL_* 를 따른다.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import torch
import torchaudio
from torch import Tensor

from app.core.config import Settings, get_settings
from app.core.constants import HOP_LENGTH, N_MELS, SAMPLE_RATE, WIN_LENGTH


@lru_cache(maxsize=4)
def _mel_transform(n_fft: int, center: bool, f_min: float, f_max: float | None) -> torchaudio.transforms.MelSpectrogram:
    return torchaudio.transforms.MelSpectrogram(
        sample_rate=SAMPLE_RATE,
        n_fft=n_fft,
        win_length=WIN_LENGTH,
        hop_length=HOP_LENGTH,
        n_mels=N_MELS,
        f_min=f_min,
        f_max=f_max,
        center=center,
        power=2.0,
        window_fn=torch.hann_window,
    )


def min_samples(settings: Settings | None = None) -> int:
    """멜을 계산할 수 있는 최소 샘플 수."""
    s = settings or get_settings()
    return s.MEL_N_FFT // 2 + 1 if s.MEL_CENTER else WIN_LENGTH


def mel_num_frames(num_samples: int, settings: Settings | None = None) -> int:
    """파형 샘플 수 → log_mel 프레임 수 T (center=True: 1 + N // 160, False: 1 + (N - 400) // 160)."""
    s = settings or get_settings()
    if s.MEL_CENTER:
        return 1 + num_samples // HOP_LENGTH
    return max(0, 1 + (num_samples - WIN_LENGTH) // HOP_LENGTH)


def log_mel(waveform: Tensor | np.ndarray, sample_rate: int = SAMPLE_RATE,
            settings: Settings | None = None) -> Tensor:
    """
    Args:
        waveform: 1차원 float 파형 (16kHz 모노). [N] 또는 [1, N]
    Returns:
        정규화된 로그 멜, shape [T, 80], float32
    """
    s = settings or get_settings()
    if sample_rate != SAMPLE_RATE:
        raise ValueError(f"sample_rate must be {SAMPLE_RATE}, got {sample_rate}")

    x = torch.as_tensor(waveform, dtype=torch.float32)
    if x.dim() == 2 and x.shape[0] == 1:
        x = x[0]
    if x.dim() != 1:
        raise ValueError(f"waveform must be 1-D (mono), got shape {tuple(x.shape)}")
    if x.numel() < min_samples(s):
        raise ValueError(f"waveform too short for mel: {x.numel()} samples < {min_samples(s)}")

    mel = _mel_transform(s.MEL_N_FFT, s.MEL_CENTER, s.MEL_F_MIN, s.MEL_F_MAX)(x)  # [80, T]
    logmel = torch.log(mel + s.MEL_LOG_EPS).T.contiguous()  # [T, 80]
    return normalize_utterance(logmel, s.MEL_NORM_EPS)


def normalize_utterance(feats: Tensor, eps: float) -> Tensor:
    """발화 단위 CMVN: mel bin 별로 시간축 평균 0, 표준편차 1."""
    mean = feats.mean(dim=0, keepdim=True)
    std = feats.std(dim=0, unbiased=False, keepdim=True)
    return ((feats - mean) / (std + eps)).to(torch.float32)
