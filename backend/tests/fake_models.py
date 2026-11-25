"""custom 어댑터 테스트용 작은 PyTorch 모델들 (규약 준수 / 위반)."""

from __future__ import annotations

import torch
from torch import nn

from app.core.constants import N_MELS, NUM_PHONEMES


class TinyPhonemeNet(nn.Module):
    """규약 준수: [1, T, 80] → [1, T//2, 40] log_softmax (kernel 2, stride 2 로 프레임 절반)."""

    def __init__(self, hidden: int = 16, num_classes: int = NUM_PHONEMES, subsample: int = 2,
                 log_softmax: bool = True) -> None:
        super().__init__()
        self.conv = nn.Conv1d(N_MELS, hidden, kernel_size=subsample, stride=subsample)
        self.out = nn.Linear(hidden, num_classes)
        self.log_softmax = log_softmax

    def forward(self, mel: torch.Tensor) -> torch.Tensor:
        x = self.conv(mel.transpose(1, 2)).transpose(1, 2).relu()
        logits = self.out(x)
        return logits.log_softmax(dim=-1) if self.log_softmax else logits


def save_state_dict(path, **kwargs) -> TinyPhonemeNet:
    torch.manual_seed(0)
    model = TinyPhonemeNet(**kwargs)
    torch.save(model.state_dict(), path)
    return model


def save_torchscript(path, **kwargs) -> None:
    torch.manual_seed(0)
    torch.jit.script(TinyPhonemeNet(**kwargs)).save(str(path))
