"""학습 팀 체크포인트 어댑터 (MODEL_BACKEND=custom). 입출력 규약은 docs/model_contract.md.

지원하는 체크포인트
1. TorchScript (`torch.jit.save`) — 모델 코드 없이 로드. CUSTOM_MODEL_CLASS 를 비워 둔다. (권장)
2. state_dict (`torch.save`) — CUSTOM_MODEL_CLASS="패키지.모듈:클래스", CUSTOM_MODEL_KWARGS 로 모델을 만든 뒤
   가중치를 넣는다. 파일이 dict 이면 "state_dict" 또는 "model" 키 안의 가중치도 찾는다.

로드할 때 더미 입력으로 한 번 돌려 출력 규약(shape, 클래스 수, 로그확률)을 미리 검사한다 → 요청이 오기 전에 실패.
CPU/GPU 는 MODEL_DEVICE(auto 면 자동), eval 모드, 추론은 torch.inference_mode.
"""

from __future__ import annotations

import importlib
import logging
from pathlib import Path
from typing import Any

import torch
from torch import Tensor, nn

from app.core.config import Settings, get_settings
from app.core.constants import N_MELS
from app.models.base import PhonemeModel
from app.models.validation import ModelLoadError, check_log_probs, check_mel_input, pick_device

logger = logging.getLogger(__name__)

BACKEND_ROOT = Path(__file__).resolve().parents[2]
_SELF_TEST_FRAMES = 200  # 2초 분량 멜


def _resolve(path: str) -> Path:
    p = Path(path)
    return p if p.is_absolute() else BACKEND_ROOT / p


def _import_class(spec: str) -> type[nn.Module]:
    module_name, sep, class_name = spec.partition(":")
    if not sep or not module_name or not class_name:
        raise ModelLoadError(f"CUSTOM_MODEL_CLASS 형식은 '패키지.모듈:클래스' 입니다. 받은 값: {spec!r}")
    try:
        module = importlib.import_module(module_name)
    except ImportError as e:
        raise ModelLoadError(f"모델 클래스 모듈을 불러올 수 없습니다: {module_name} ({e}). "
                             "모델 코드를 backend/ 아래에 두거나 PYTHONPATH 를 확인하세요.") from e
    cls = getattr(module, class_name, None)
    if cls is None:
        raise ModelLoadError(f"{module_name} 에 {class_name} 클래스가 없습니다.")
    return cls


def _extract_state_dict(obj: Any) -> dict[str, Tensor]:
    if isinstance(obj, dict):
        for key in ("state_dict", "model", "model_state_dict"):
            if key in obj and isinstance(obj[key], dict):
                obj = obj[key]
                break
        if all(isinstance(v, Tensor) for v in obj.values()):
            # DataParallel 로 저장하면 붙는 "module." 접두어 제거
            return {k.removeprefix("module."): v for k, v in obj.items()}
    raise ModelLoadError("체크포인트에서 가중치(state_dict)를 찾지 못했습니다. "
                         "torch.save(model.state_dict()) 또는 {'state_dict': ...} 형식이어야 합니다.")


class CustomPhonemeModel(PhonemeModel):
    def __init__(self, settings: Settings | None = None) -> None:
        s = settings or get_settings()
        if not s.MODEL_CHECKPOINT_PATH:
            raise ModelLoadError(
                "MODEL_BACKEND=custom 이지만 MODEL_CHECKPOINT_PATH 가 비어 있습니다. "
                "학습 팀에게 받은 체크포인트 파일 경로를 .env 에 넣어 주세요 (예: MODEL_CHECKPOINT_PATH=checkpoints/model.pt). "
                "체크포인트가 아직 없으면 MODEL_BACKEND=mock 으로 두세요.")
        path = _resolve(s.MODEL_CHECKPOINT_PATH)
        if not path.is_file():
            raise ModelLoadError(
                f"체크포인트 파일이 없습니다: {path} "
                f"(MODEL_CHECKPOINT_PATH={s.MODEL_CHECKPOINT_PATH!r}, 상대 경로는 backend/ 기준). "
                "파일 위치를 확인하거나, 아직 없으면 MODEL_BACKEND=mock 으로 두세요.")

        self.device = pick_device(s.MODEL_DEVICE)
        self.path = path
        self.model = self._load(path, s).to(self.device).eval()
        self._self_test()
        logger.info("custom 모델 로드 완료: %s (device=%s)", path.name, self.device)

    def _load(self, path: Path, s: Settings) -> nn.Module:
        if not s.CUSTOM_MODEL_CLASS:
            try:
                return torch.jit.load(str(path), map_location="cpu")
            except Exception as e:  # noqa: BLE001
                raise ModelLoadError(
                    f"TorchScript 로 불러올 수 없습니다: {path.name} ({type(e).__name__}). "
                    "state_dict 체크포인트라면 CUSTOM_MODEL_CLASS(예: models.net:PhonemeNet)를 지정하세요.") from e

        cls = _import_class(s.CUSTOM_MODEL_CLASS)
        try:
            model = cls(**s.CUSTOM_MODEL_KWARGS)
        except TypeError as e:
            raise ModelLoadError(f"{s.CUSTOM_MODEL_CLASS} 생성 실패 ({e}). CUSTOM_MODEL_KWARGS 를 확인하세요.") from e
        try:
            raw = torch.load(str(path), map_location="cpu", weights_only=True)
        except Exception as e:  # noqa: BLE001
            raise ModelLoadError(f"체크포인트를 읽을 수 없습니다: {path.name} ({type(e).__name__}: {e})") from e
        state = _extract_state_dict(raw)
        try:
            result = model.load_state_dict(state, strict=False)
        except RuntimeError as e:  # 가중치 크기 불일치 (strict=False 여도 발생)
            detail = " ".join(line.strip() for line in str(e).strip().splitlines()[1:3])
            raise ModelLoadError(
                f"체크포인트 가중치 크기가 {s.CUSTOM_MODEL_CLASS} 와 맞지 않습니다: {detail} "
                "CUSTOM_MODEL_KWARGS(모델 크기 등)가 학습 때와 같은지 확인하세요.") from e
        if result.missing_keys or result.unexpected_keys:
            raise ModelLoadError(
                f"체크포인트 가중치가 {s.CUSTOM_MODEL_CLASS} 구조와 맞지 않습니다. "
                f"없는 키 {len(result.missing_keys)}개 {result.missing_keys[:5]}, "
                f"남는 키 {len(result.unexpected_keys)}개 {result.unexpected_keys[:5]}. "
                "CUSTOM_MODEL_KWARGS(모델 크기 등)가 학습 때와 같은지 확인하세요.")
        return model

    def _self_test(self) -> None:
        """더미 입력으로 출력 규약을 미리 검사 (요청이 오기 전에 실패하도록)."""
        try:
            self.predict(torch.zeros(_SELF_TEST_FRAMES, N_MELS))
        except ModelLoadError:
            raise
        except Exception as e:  # noqa: BLE001
            raise ModelLoadError(f"체크포인트 로드 후 시험 추론 실패: {e}") from e

    def predict(self, mel: Tensor) -> Tensor:
        check_mel_input(mel)
        with torch.inference_mode():
            out = self.model(mel.to(self.device, torch.float32).unsqueeze(0))  # [1, T, 80]
        if isinstance(out, (tuple, list)):  # (log_probs, lengths) 처럼 여러 값을 내는 모델
            out = out[0]
        return check_log_probs(out, num_input_frames=mel.shape[0], source="custom 모델")
