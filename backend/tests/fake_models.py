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


# ---------------------------------------------------------------------------
# 파형 입력 모델 (학습 팀 export.py 의 ContractWrapper 와 같은 입출력)
# ---------------------------------------------------------------------------
class TinyWaveformNet(nn.Module):
    """원본 파형 [1, N] (또는 [N]) → [1, T // 2, 40] log_softmax, T = 멜 프레임 수 (center=True: 1 + N // 160).

    정규화(평균 0·분산 1)는 안에서 한다. frame_offset / num_classes / log_softmax 로 규약 위반 모델도 만든다.
    """

    def __init__(self, num_classes: int = NUM_PHONEMES, frame_offset: int = 0, log_softmax: bool = True,
                 center: bool = True) -> None:
        super().__init__()
        self.proj = nn.Linear(320, num_classes)
        self.frame_offset = frame_offset
        self.use_log_softmax = log_softmax
        self.center = center

    def forward(self, waveform: torch.Tensor) -> torch.Tensor:
        x = waveform.float()
        if x.dim() == 1:
            x = x.unsqueeze(0)
        n = x.size(1)
        t = 1 + n // 160 if self.center else 1 + (n - 400) // 160
        frames = max(t // 2 + self.frame_offset, 1)
        x = (x - x.mean()) / torch.sqrt(x.var(unbiased=False) + 1e-7)
        need = frames * 320
        if need > n:
            x = torch.nn.functional.pad(x, [0, need - n])
        x = x[:, :need].reshape(1, frames, 320)
        logits = self.proj(x)
        return logits.log_softmax(dim=-1) if self.use_log_softmax else logits


def save_waveform_export(folder, info: dict | None = None, write_info: bool = True, **kwargs):
    """학습 팀 export.py 산출물과 같은 모양으로 저장: phoneme_model.pt (TorchScript) + export_info.json + vocab.json."""
    import json
    from pathlib import Path

    from app.core.constants import PHONEMES

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(0)
    path = folder / "phoneme_model.pt"
    torch.jit.script(TinyWaveformNet(**kwargs).eval()).save(str(path))
    if write_info:
        base = {"file": path.name, "format": "torchscript",
                "input": "waveform float32 [1, N] (또는 [N]), 16kHz 모노, 범위 -1~1, VAD 후. 정규화는 모델 안에서",
                "output": "log_softmax float32 [1, T // 2, 40], T = 백엔드 멜 프레임 수",
                "mel_center": True, "frame_formula": "T = 1 + N // 160", "classes": list(PHONEMES)}
        base.update(info or {})
        (folder / "export_info.json").write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    (folder / "vocab.json").write_text(json.dumps(list(PHONEMES)), encoding="utf-8")
    return path
