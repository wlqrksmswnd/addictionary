"""모델 입출력 규약 검사. 규약을 어기면 무엇이 틀렸고 어떻게 고치는지 알려주는 에러를 낸다 (docs/model_contract.md)."""

from __future__ import annotations

import torch
from torch import Tensor

from app.core.constants import N_MELS, NUM_PHONEMES, model_output_length


class ModelLoadError(RuntimeError):
    """모델을 불러올 수 없음 (체크포인트 없음, 클래스 import 실패, 가중치 불일치 등)."""


class ModelContractError(RuntimeError):
    """모델 입출력이 규약과 다름 (shape, 음소 집합 크기, 로그확률 아님 등)."""


CONTRACT_DOC = "docs/model_contract.md"


def check_mel_input(mel: Tensor) -> None:
    if mel.dim() != 2 or mel.shape[1] != N_MELS:
        raise ModelContractError(f"입력 멜 shape 은 [T, {N_MELS}] 이어야 합니다. 받은 shape: {tuple(mel.shape)}")


def check_log_probs(out: Tensor, num_input_frames: int | None = None, expected_frames: int | None = None,
                    source: str = "모델") -> Tensor:
    """출력을 [T', 40] 로 정리하고 규약을 검사한다.

    - 배치 차원 1개([1, T', 40])는 허용하고 벗겨 낸다.
    - 클래스 수는 40 (0 = blank, 1~39 = ARPAbet 순서).
    - 프레임 수는 T' = T // 2 (입력 멜 10ms 프레임 2개당 출력 1개 = 20ms).
    - 각 프레임이 로그확률(log_softmax)이어야 한다: logsumexp ≈ 0.
    """
    if out.dim() == 3 and out.shape[0] == 1:
        out = out[0]
    if out.dim() != 2:
        raise ModelContractError(
            f"{source} 출력 shape 은 [T', {NUM_PHONEMES}] (또는 [1, T', {NUM_PHONEMES}]) 이어야 합니다. "
            f"받은 shape: {tuple(out.shape)}. ({CONTRACT_DOC} '출력')")
    if out.shape[1] != NUM_PHONEMES:
        raise ModelContractError(
            f"{source} 출력 클래스 수가 {out.shape[1]} 입니다. {NUM_PHONEMES} 이어야 합니다 "
            f"(0 = blank, 1~39 = ARPAbet 39개, 순서 고정). ({CONTRACT_DOC} '음소 집합')")
    if expected_frames is None and num_input_frames is not None:
        expected_frames = model_output_length(num_input_frames)
    if expected_frames is not None and out.shape[0] != expected_frames:
        raise ModelContractError(
            f"{source} 출력 프레임 수가 {out.shape[0]} 입니다. 입력 멜 {num_input_frames} 프레임이면 "
            f"{expected_frames} (= T // 2, 20ms 간격) 이어야 합니다. ({CONTRACT_DOC} '프레임 간격')")
    out = out.detach().to("cpu", torch.float32)
    if not torch.isfinite(out).all():
        raise ModelContractError(f"{source} 출력에 NaN 또는 Inf 가 있습니다.")
    if out.shape[0] and (out.logsumexp(dim=1) - 0).abs().max() > 1e-3:
        raise ModelContractError(
            f"{source} 출력이 로그확률이 아닙니다 (프레임별 logsumexp 가 0 이 아님). "
            f"모델 끝에 log_softmax(dim=-1) 를 적용해 주세요. ({CONTRACT_DOC} '출력')")
    return out


def pick_device(setting: str) -> torch.device:
    if setting == "cuda" and not torch.cuda.is_available():
        raise ModelLoadError(
            "MODEL_DEVICE=cuda 이지만 CUDA(GPU)를 사용할 수 없습니다. MODEL_DEVICE=auto 또는 cpu 로 바꾸세요.")
    if setting == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(setting)
