"""체크포인트: 학습 상태 전체(resume 용, 최신 N개 유지)와 가중치만(best/final, 내보내기 입력)."""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Any

import torch

logger = logging.getLogger(__name__)

_STEP = re.compile(r"^step_(\d+)\.pt$")


def _atomic_save(obj: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    torch.save(obj, tmp)
    os.replace(tmp, path)  # 저장 도중 세션이 끊겨도 깨진 파일이 최신으로 보이지 않게


def list_checkpoints(ckpt_dir: Path) -> list[tuple[int, Path]]:
    if not ckpt_dir.is_dir():
        return []
    found = [(int(m.group(1)), p) for p in ckpt_dir.iterdir() if (m := _STEP.match(p.name))]
    return sorted(found)


def latest_checkpoint(ckpt_dir: Path) -> Path | None:
    found = list_checkpoints(ckpt_dir)
    return found[-1][1] if found else None


def save_training_state(ckpt_dir: Path, step: int, state: dict[str, Any], keep_last: int = 3) -> Path:
    path = ckpt_dir / f"step_{step:08d}.pt"
    _atomic_save(state, path)
    for _, old in list_checkpoints(ckpt_dir)[:-keep_last]:
        old.unlink(missing_ok=True)
        logger.info("오래된 체크포인트 삭제: %s", old.name)
    logger.info("체크포인트 저장: %s", path)
    return path


def save_weights(path: Path, model: torch.nn.Module, phonemes: tuple[str, ...], train_config: dict,
                 step: int, metrics: dict | None = None) -> None:
    _atomic_save({
        "state_dict": {k: v.detach().cpu() for k, v in model.state_dict().items()},
        "model_config": model.config.to_dict(),
        "phonemes": list(phonemes),
        "train_config": train_config,
        "step": step,
        "metrics": metrics or {},
    }, path)
    logger.info("가중치 저장: %s", path)


def load_any(path: str | Path) -> dict[str, Any]:
    """학습 상태(step_*.pt)와 가중치 파일(model.pt) 둘 다 {'model_state', 'model_config', 'phonemes', ...} 로."""
    obj = torch.load(str(path), map_location="cpu", weights_only=False)
    if "model_state" in obj:
        return obj
    if "state_dict" in obj:
        return {**obj, "model_state": obj["state_dict"]}
    raise ValueError(f"알 수 없는 체크포인트 형식: {path}")
