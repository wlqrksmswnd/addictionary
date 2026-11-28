"""학습 팀 체크포인트 어댑터 (MODEL_BACKEND=custom). 입출력 규약은 docs/model_contract.md.

지원하는 체크포인트
1. TorchScript (`torch.jit.save`) — 모델 코드 없이 로드. CUSTOM_MODEL_CLASS 를 비워 둔다. (권장)
2. state_dict (`torch.save`) — CUSTOM_MODEL_CLASS="패키지.모듈:클래스", CUSTOM_MODEL_KWARGS 로 모델을 만든 뒤
   가중치를 넣는다. 파일이 dict 이면 "state_dict" 또는 "model" 키 안의 가중치도 찾는다.

입력 종류 (CUSTOM_MODEL_INPUT, 기본 auto)
- mel      : 정규화된 로그 멜 [1, T, 80] → predict(mel). 기존 규약 (model_contract.md 2절)
- waveform : 16kHz 모노 float32 원본 파형 [1, N] → predict_waveform. 학습 팀 wav2vec2 내보내기(export.py)가 이 형식.
             백엔드는 정규화하지 않고 VAD 로 자른 파형을 그대로 넣는다 (평균 0·분산 1 정규화는 모델 안에서 한다).
- auto     : 체크포인트 옆 export_info.json 의 "input_type"(mel|waveform) → 없으면 "input" 설명 문자열의 첫 단어로
             판별. export_info.json 이 없으면 mel.
export_info.json 이 있으면 classes(음소 순서)·mel_center(출력 프레임 수 공식)·sample_rate 가 백엔드와 같은지,
vocab.json 이 있으면 음소 순서가 규약과 같은지 검사한다 (다르면 로드 실패 → 서버 시작 시 미리 로드 단계에서 드러남).

로드할 때 더미 입력으로 한 번 돌려 출력 규약(shape, 클래스 수, T // 2 프레임, 로그확률)을 미리 검사한다
→ 요청이 오기 전에 실패. CPU/GPU 는 MODEL_DEVICE(auto 면 자동), eval 모드, 추론은 torch.inference_mode.
"""

from __future__ import annotations

import importlib
import json
import logging
import time
from pathlib import Path
from typing import Any, Literal

import numpy as np
import torch
from torch import Tensor, nn

from app.core.config import Settings, get_settings
from app.core.constants import N_MELS, PHONEMES, SAMPLE_RATE, model_output_length
from app.models.base import PhonemeModel
from app.models.validation import (
    ModelContractError,
    ModelLoadError,
    check_log_probs,
    check_mel_input,
    pick_device,
)
from app.services.features import mel_num_frames

logger = logging.getLogger(__name__)

BACKEND_ROOT = Path(__file__).resolve().parents[2]
_SELF_TEST_FRAMES = 200  # 2초 분량 멜
# 파형 모델 자체 시험 길이: 31840 = 멜 200프레임(center=True), 31999 = 멜 프레임 수가 홀수인 경계 (T // 2 내림 확인)
_SELF_TEST_SAMPLES = (31_840, 31_999)
InputType = Literal["mel", "waveform"]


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


# ---------------------------------------------------------------------------
# export_info.json (학습 팀 export.py 산출물) — 입력 종류 판별과 설정 일치 검사
# ---------------------------------------------------------------------------
def read_export_info(checkpoint: Path, s: Settings) -> tuple[dict[str, Any] | None, Path]:
    """export_info.json 을 읽는다. 없으면 (None, 찾아본 경로). 깨진 파일이면 ModelLoadError."""
    if s.CUSTOM_EXPORT_INFO_PATH:
        path = _resolve(s.CUSTOM_EXPORT_INFO_PATH)
        if not path.is_file():
            raise ModelLoadError(f"CUSTOM_EXPORT_INFO_PATH 파일이 없습니다: {path}")
    else:
        path = checkpoint.parent / "export_info.json"
        if not path.is_file():
            return None, path
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ModelLoadError(f"export_info.json 을 읽을 수 없습니다: {path} ({e})") from e
    if not isinstance(info, dict):
        raise ModelLoadError(f"export_info.json 은 JSON 객체여야 합니다: {path}")
    return info, path


def input_type_from_info(info: dict[str, Any]) -> InputType | None:
    """"input_type" 키가 있으면 그 값, 없으면 "input" 설명 문자열의 첫 단어(waveform… / mel…)로 판별."""
    declared = info.get("input_type")
    if declared is not None:
        if declared not in ("mel", "waveform"):
            raise ModelLoadError(f"export_info.json 의 input_type 은 'mel' 또는 'waveform' 이어야 합니다: {declared!r}")
        return declared
    words = str(info.get("input", "")).split()
    first = words[0].lower() if words else ""
    if first.startswith("waveform"):
        return "waveform"
    if first.startswith(("mel", "log_mel", "logmel")):
        return "mel"
    return None


def resolve_input_type(setting: str, info: dict[str, Any] | None, info_path: Path) -> InputType:
    """설정(CUSTOM_MODEL_INPUT)과 export_info.json 으로 입력 종류를 정한다. 둘이 다르면 에러 (조용히 고르지 않는다)."""
    from_info = input_type_from_info(info) if info is not None else None
    if setting == "mel" or setting == "waveform":
        if from_info is not None and from_info != setting:
            raise ModelLoadError(
                f"CUSTOM_MODEL_INPUT={setting} 이지만 {info_path.name} 에는 입력이 {from_info} 로 적혀 있습니다. "
                "둘 중 맞는 쪽으로 맞춰 주세요 (보통 CUSTOM_MODEL_INPUT=auto).")
        return setting
    if info is None:
        return "mel"  # export_info.json 이 없으면 기존 규약 (멜 입력)
    if from_info is None:
        raise ModelLoadError(
            f"{info_path} 에서 입력 종류(mel/waveform)를 알 수 없습니다. export_info.json 에 "
            "'input_type': 'waveform' (또는 'mel') 을 넣거나 .env 에 CUSTOM_MODEL_INPUT 을 지정하세요.")
    return from_info


def _check_phoneme_order(classes: Any, source: str) -> None:
    """음소 순서(0 = blank, 1~39 = ARPAbet)가 규약(app.core.constants.PHONEMES)과 같은지. 다르면 ModelLoadError."""
    if not isinstance(classes, list) or not all(isinstance(c, str) for c in classes):
        raise ModelLoadError(f"{source} 의 음소 목록은 문자열 리스트여야 합니다.")
    if tuple(classes) != PHONEMES:
        first_diff = next((i for i, (a, b) in enumerate(zip(classes, PHONEMES, strict=False)) if a != b),
                          min(len(classes), len(PHONEMES)))
        got = classes[first_diff] if first_diff < len(classes) else "(없음)"
        want = PHONEMES[first_diff] if first_diff < len(PHONEMES) else "(없음)"
        raise ModelLoadError(
            f"{source} 의 음소 순서가 백엔드 규약과 다릅니다 (개수 {len(classes)}/{len(PHONEMES)}, "
            f"인덱스 {first_diff}: {got!r} ≠ 규약 {want!r}). 이대로 쓰면 음소가 엉뚱하게 채점되므로 로드하지 않습니다. "
            "docs/model_contract.md 3절 순서로 학습·내보내기 했는지 확인하세요.")


def check_vocab_file(checkpoint: Path) -> bool:
    """체크포인트 옆 vocab.json 이 있으면 음소 순서를 검사한다. 있으면 True."""
    path = checkpoint.parent / "vocab.json"
    if not path.is_file():
        return False
    try:
        vocab = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ModelLoadError(f"vocab.json 을 읽을 수 없습니다: {path} ({e})") from e
    _check_phoneme_order(vocab, path.name)
    return True


def check_export_info(info: dict[str, Any], info_path: Path, s: Settings) -> None:
    """export_info.json 에 적힌 값이 백엔드 규약·설정과 같은지 검사한다 (적혀 있는 항목만)."""
    classes = info.get("classes")
    if classes is not None:
        _check_phoneme_order(classes, f"{info_path.name} (classes)")
    center = info.get("mel_center")
    if center is not None and bool(center) != s.MEL_CENTER:
        raise ModelLoadError(
            f"{info_path.name} 의 mel_center={center} 인데 백엔드 MEL_CENTER={s.MEL_CENTER} 입니다. "
            "출력 프레임 수(T // 2) 공식이 달라 정렬이 어긋납니다. 내보낼 때 --mel-center 를 백엔드와 같게 하거나 "
            ".env 의 MEL_CENTER 를 바꾸세요.")
    sr = info.get("sample_rate")
    if sr is not None and int(sr) != SAMPLE_RATE:
        raise ModelLoadError(f"{info_path.name} 의 sample_rate={sr} 입니다. 백엔드는 {SAMPLE_RATE}Hz 고정입니다.")


class CustomPhonemeModel(PhonemeModel):
    def __init__(self, settings: Settings | None = None) -> None:
        s = settings or get_settings()
        if not s.MODEL_CHECKPOINT_PATH:
            raise ModelLoadError(
                "MODEL_BACKEND=custom 이지만 MODEL_CHECKPOINT_PATH 가 비어 있습니다. "
                "학습 팀에게 받은 체크포인트 파일 경로를 .env 에 넣어 주세요 "
                "(예: MODEL_CHECKPOINT_PATH=checkpoints/model.pt). "
                "체크포인트가 아직 없으면 MODEL_BACKEND=mock 으로 두세요.")
        path = _resolve(s.MODEL_CHECKPOINT_PATH)
        if not path.is_file():
            raise ModelLoadError(
                f"체크포인트 파일이 없습니다: {path} "
                f"(MODEL_CHECKPOINT_PATH={s.MODEL_CHECKPOINT_PATH!r}, 상대 경로는 backend/ 기준). "
                "파일 위치를 확인하거나, 아직 없으면 MODEL_BACKEND=mock 으로 두세요.")

        info, info_path = read_export_info(path, s)
        self.input_type: InputType = resolve_input_type(s.CUSTOM_MODEL_INPUT, info, info_path)
        if info is not None:
            check_export_info(info, info_path, s)
        # 음소 순서가 다르면 서버 시작(모델 미리 로드) 단계에서 바로 실패시킨다 → 첫 요청 전에 로그로 알림
        self.vocab_checked = check_vocab_file(path)
        self.settings = s
        self.device = pick_device(s.MODEL_DEVICE)
        self.path = path
        t0 = time.perf_counter()
        self.model = self._load(path, s).to(self.device).eval()
        self.load_sec = time.perf_counter() - t0
        t0 = time.perf_counter()
        self._self_test()
        self.self_test_sec = time.perf_counter() - t0
        logger.info("custom 모델 로드 완료: %s (입력=%s, device=%s, 로드 %.2fs, 자체 시험 %.2fs)",
                    path.name, self.input_type, self.device, self.load_sec, self.self_test_sec)

    @property
    def requires_waveform(self) -> bool:
        """True 면 파이프라인이 predict(mel) 대신 predict_waveform 을 부른다 (public 어댑터와 같은 방식)."""
        return self.input_type == "waveform"

    def _load(self, path: Path, s: Settings) -> nn.Module:
        if not s.CUSTOM_MODEL_CLASS:
            try:
                return torch.jit.load(str(path), map_location="cpu")
            except Exception as e:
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
        except Exception as e:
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
            if self.input_type == "waveform":
                for n in _SELF_TEST_SAMPLES:
                    frames = model_output_length(mel_num_frames(n, self.settings))
                    self.predict_waveform(np.zeros(n, dtype=np.float32), num_frames=frames)
            else:
                self.predict(torch.zeros(_SELF_TEST_FRAMES, N_MELS))
        except ModelLoadError:
            raise
        except ModelContractError as e:
            raise ModelLoadError(f"체크포인트 출력이 규약과 다릅니다 (입력={self.input_type}): {e}") from e
        except Exception as e:
            lines = str(e).strip().splitlines()
            hint = ""
            if self.input_type == "mel":
                hint = (" 파형 입력 모델(wav2vec2 등)이면 export_info.json 을 체크포인트 옆에 두거나 "
                        "CUSTOM_MODEL_INPUT=waveform 으로 지정하세요.")
            raise ModelLoadError(
                f"체크포인트 로드 후 시험 추론 실패 (입력={self.input_type}): {type(e).__name__}: "
                f"{lines[-1] if lines else ''}.{hint}") from e

    def predict_waveform(self, waveform: np.ndarray | Tensor, num_frames: int) -> Tensor:
        """16kHz 모노 파형 [N] → [num_frames, 40] 로그확률 (num_frames = 멜 프레임 수 T // 2).

        정규화하지 않고 그대로 넣는다 (내보낸 모델이 안에서 평균 0·분산 1 로 정규화한다).
        """
        if self.input_type != "waveform":
            raise ModelContractError("이 custom 모델은 멜 입력 모델입니다. predict(mel) 을 쓰세요.")
        x = torch.as_tensor(waveform, dtype=torch.float32)
        if x.dim() == 2 and x.shape[0] == 1:
            x = x[0]
        if x.dim() != 1:
            raise ModelContractError(f"입력 파형은 1차원 [N] (16kHz 모노) 이어야 합니다. 받은 shape: {tuple(x.shape)}")
        with torch.inference_mode():
            out = self.model(x.to(self.device).unsqueeze(0))  # [1, N]
        if isinstance(out, (tuple, list)):
            out = out[0]
        return check_log_probs(out, num_input_frames=mel_num_frames(x.numel(), self.settings),
                               expected_frames=num_frames, source="custom 모델(파형 입력)")

    def predict(self, mel: Tensor) -> Tensor:
        if self.input_type == "waveform":
            raise ModelContractError("이 custom 모델은 원본 파형을 입력으로 받습니다. predict_waveform 을 쓰세요.")
        check_mel_input(mel)
        with torch.inference_mode():
            out = self.model(mel.to(self.device, torch.float32).unsqueeze(0))  # [1, T, 80]
        if isinstance(out, (tuple, list)):  # (log_probs, lengths) 처럼 여러 값을 내는 모델
            out = out[0]
        return check_log_probs(out, num_input_frames=mel.shape[0], source="custom 모델")
