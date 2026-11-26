"""wav2vec2-base + 음소 CTC 출력층(40). feature encoder(CNN) 동결, SpecAugment 는 HF 설정(mask_time/feature)으로.

- 출력 간격: conv stride 곱 320 샘플 = 20ms (규약의 출력 프레임 간격과 같다).
- CTC 손실은 직접 계산한다: 패딩을 뺀 실제 출력 길이로 계산해야 정확하고, base 모델은 attention_mask 없이
  0 패딩으로 넣는 것이 권장 방식이라 HF 내장 손실(attention_mask 로 길이 계산)을 쓰지 않는다.
"""

from __future__ import annotations

import logging
from typing import Any

import torch
import torch.nn.functional as F
from torch import Tensor, nn

from .vocab import BLANK_INDEX, NUM_CLASSES

logger = logging.getLogger(__name__)

# 스모크 테스트용 아주 작은 구조 (conv 커널·stride 는 기본값 그대로 → 20ms 출력 간격 유지)
TINY = dict(hidden_size=32, num_hidden_layers=2, num_attention_heads=2, intermediate_size=64,
            conv_dim=(32,) * 7, num_conv_pos_embeddings=16, num_conv_pos_embedding_groups=2)

_HF_KEYS = ("mask_time_prob", "mask_time_length", "mask_time_min_masks", "mask_feature_prob", "mask_feature_length",
            "mask_feature_min_masks", "layerdrop", "hidden_dropout", "activation_dropout", "attention_dropout",
            "feat_proj_dropout", "final_dropout")


def _hf_kwargs(cfg: dict[str, Any]) -> dict[str, Any]:
    kw = {k: cfg[k] for k in _HF_KEYS if cfg.get(k) is not None}
    kw.update(vocab_size=NUM_CLASSES, pad_token_id=BLANK_INDEX, apply_spec_augment=cfg.get("spec_augment", True),
              ctc_zero_infinity=True)
    return kw


def build_model(cfg: dict[str, Any]) -> nn.Module:
    from transformers import Wav2Vec2Config, Wav2Vec2ForCTC

    kw = _hf_kwargs(cfg)
    if cfg.get("tiny"):
        model = Wav2Vec2ForCTC(Wav2Vec2Config(**TINY, **kw))
    elif cfg.get("config_dict"):  # 내보내기/평가: 저장된 구조로 다시 만들고 가중치를 따로 넣는다
        model = Wav2Vec2ForCTC(Wav2Vec2Config.from_dict({**cfg["config_dict"], **kw}))
    else:
        model = Wav2Vec2ForCTC.from_pretrained(cfg.get("pretrained", "facebook/wav2vec2-base"), **kw)
    model.freeze_feature_encoder()  # CNN 동결 (고정 규약)
    if cfg.get("gradient_checkpointing"):
        model.gradient_checkpointing_enable()
    return model


def output_lengths(model: nn.Module, wav_lens: Tensor) -> Tensor:
    n = wav_lens
    for k, s in zip(model.config.conv_kernel, model.config.conv_stride, strict=True):
        n = torch.div(n - k, s, rounding_mode="floor") + 1
    return n.clamp_min(0)


def conv_geometry(config) -> tuple[int, int]:
    """(receptive_field, total_stride): 출력 t 프레임에 필요한 최소 샘플 수 = (t-1)*stride + receptive."""
    r, stride = 1, 1
    for k, s in reversed(list(zip(config.conv_kernel, config.conv_stride, strict=True))):
        r = (r - 1) * s + k
    for s in config.conv_stride:
        stride *= s
    return r, stride


def set_base_trainable(model: nn.Module, trainable: bool) -> None:
    """transformer 본체 학습 여부 (처음 N 스텝은 출력층만 학습하는 옵션용). CNN 은 항상 동결."""
    for name, p in model.wav2vec2.named_parameters():
        if not name.startswith("feature_extractor."):
            p.requires_grad = trainable


def ctc_step(model: nn.Module, batch: dict[str, Tensor], device: torch.device,
             amp: bool) -> tuple[Tensor, Tensor, Tensor]:
    """→ (loss, log_probs [B, T', 40] float32, out_lens)."""
    wav = batch["wav"].to(device, non_blocking=True)
    with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=amp):
        logits = model(wav).logits
    log_probs = logits.float().log_softmax(dim=-1)
    out_lens = output_lengths(model, batch["wav_lens"].to(device)).clamp_max(log_probs.shape[1])
    loss = F.ctc_loss(log_probs.transpose(0, 1), batch["labels"].to(device), out_lens,
                      batch["label_lens"].to(device), blank=BLANK_INDEX, reduction="mean", zero_infinity=True)
    return loss, log_probs, out_lens


class LogProbCore(nn.Module):
    """[1, N'] 정규화된 파형 → [1, T', 40] log_softmax. (trace 대상)"""

    def __init__(self, model: nn.Module) -> None:
        super().__init__()
        self.model = model

    def forward(self, wav: Tensor) -> Tensor:
        return self.model(wav).logits.float().log_softmax(dim=-1)


class ContractWrapper(nn.Module):
    """백엔드 출력 규약에 맞춘 추론 모듈: 원본 파형 [1, N] (또는 [N]) → [1, T // 2, 40] log_softmax.

    T 는 백엔드 멜 프레임 수: center=True 면 1 + N // 160, False 면 1 + (N - 400) // 160.
    wav2vec2 의 자연 출력 길이는 T//2 와 0~1 프레임 다르므로, 파형 끝을 0 으로 채우거나(대개 80 샘플 이하)
    잘라 출력 길이를 정확히 T//2 로 맞춘다. 정규화(평균 0·분산 1)는 학습과 같은 식으로 안에서 한다.
    """

    def __init__(self, core: nn.Module, receptive: int, stride: int, hop: int = 160, win: int = 400,
                 center: bool = True) -> None:
        super().__init__()
        self.core = core
        self.receptive = receptive
        self.stride = stride
        self.hop = hop
        self.win = win
        self.center = center

    def forward(self, waveform: Tensor) -> Tensor:
        x = waveform.float()
        if x.dim() == 1:
            x = x.unsqueeze(0)
        n = x.size(1)
        t = 1 + n // self.hop if self.center else 1 + (n - self.win) // self.hop
        target = max(t // 2, 1)
        x = (x - x.mean()) / torch.sqrt(x.var(unbiased=False) + 1e-7)
        need = (target - 1) * self.stride + self.receptive
        if need > n:
            x = F.pad(x, (0, need - n))
        else:
            x = x[:, :need]
        return self.core(x)
