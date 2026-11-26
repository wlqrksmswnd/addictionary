"""공개 음소 인식 모델 어댑터 (MODEL_BACKEND=public). **파이프라인 동작 확인용 — 최종 제출용이 아니다.**

Hugging Face 의 wav2vec2 계열 CTC 음소 모델(기본: espeak IPA 출력)을 불러와 우리 규약 [T', 40] 로그확률로 바꾼다.
- 음소 표기 → ARPAbet: data/phoneme_map_public.json (merge / split / blank 규칙은 파일 안내 참고)
  모델 토큰 확률을 매핑 행렬 [V, 40] 로 합산 → 프레임별 40개 클래스 확률 → log
- 프레임 간격: 모델 출력 간격(합성곱 stride 곱 / 16000)이 20ms 와 다르거나, 프레임 수가 멜 기준 T//2 와 다르면
  확률을 시간축으로 선형 보간해 T//2 개(20ms)에 맞춘다.
- 이 모델은 멜이 아니라 **원본 파형**을 입력으로 받는다. 고정 인터페이스 predict(mel) 대신 predict_waveform 을 쓰며,
  requires_waveform = True 로 파이프라인에 알린다 (custom·mock 은 멜 규약 그대로).
- transformers 가 필요하다: pip install -e ".[public]"
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path

import numpy as np
import torch
from torch import Tensor

from app.core.config import Settings, get_settings
from app.core.constants import (
    ARPABET_PHONEMES,
    BLANK_INDEX,
    MODEL_FRAME_SEC,
    NUM_PHONEMES,
    PHONEME_TO_INDEX,
    SAMPLE_RATE,
)
from app.models.base import PhonemeModel
from app.models.validation import ModelContractError, ModelLoadError, check_log_probs, pick_device

logger = logging.getLogger(__name__)
BACKEND_ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# 음소 매핑
# ---------------------------------------------------------------------------
def load_phoneme_map(path: str | Path) -> dict:
    p = Path(path)
    p = p if p.is_absolute() else BACKEND_ROOT / p
    data = json.loads(p.read_text(encoding="utf-8"))
    mapping = {k: v for k, v in data.get("map", {}).items() if not k.startswith("_")}
    for token, target in mapping.items():
        targets = [target] if isinstance(target, str) else target
        bad = [t for t in targets if t not in ARPABET_PHONEMES]
        if not targets or bad:
            raise ModelLoadError(f"{p.name}: '{token}' 의 매핑 대상이 ARPAbet 이 아닙니다: {target!r}")
    covered = {t for v in mapping.values() for t in ([v] if isinstance(v, str) else v)}
    missing = sorted(set(ARPABET_PHONEMES) - covered)
    if missing:
        raise ModelLoadError(f"{p.name}: 어떤 토큰도 매핑되지 않은 ARPAbet 음소가 있습니다: {missing}")
    return {"map": mapping, "blank": set(data.get("blank", []))}


def build_mapping_matrix(vocab: dict[str, int], phoneme_map: dict) -> tuple[Tensor, dict[str, list[str]]]:
    """[V, 40] 행렬. 행 합 = 1 (토큰 확률을 40 클래스로 나눠 담는다). 매핑 없는 토큰 → blank."""
    m = torch.zeros(len(vocab), NUM_PHONEMES)
    report: dict[str, list[str]] = {"mapped": [], "split": [], "blank": [], "excluded": []}
    for token, idx in vocab.items():
        target = phoneme_map["map"].get(token)
        if token in phoneme_map["blank"]:
            m[idx, BLANK_INDEX] = 1.0
            report["blank"].append(token)
        elif target is None:
            m[idx, BLANK_INDEX] = 1.0  # 영어 음소가 아닌 소리
            report["excluded"].append(token)
        else:
            targets = [target] if isinstance(target, str) else target
            for t in targets:
                m[idx, PHONEME_TO_INDEX[t]] += 1.0 / len(targets)
            report["split" if len(targets) > 1 else "mapped"].append(token)
    return m, report


def resample_probs(probs: Tensor, num_frames: int) -> Tensor:
    """[N, C] 확률을 시간축 선형 보간으로 [num_frames, C] 로 바꾸고 프레임별로 다시 정규화."""
    n = probs.shape[0]
    if n == num_frames:
        return probs
    if n == 0 or num_frames <= 0:
        raise ModelContractError(f"리샘플링 불가: 모델 프레임 {n} → 목표 {num_frames}")
    src = torch.linspace(0, n - 1, num_frames) if num_frames > 1 else torch.zeros(1)
    lo = src.floor().long().clamp(max=n - 1)
    hi = (lo + 1).clamp(max=n - 1)
    w = (src - lo).unsqueeze(1)
    out = probs[lo] * (1 - w) + probs[hi] * w
    return out / out.sum(dim=1, keepdim=True).clamp_min(1e-12)


# ---------------------------------------------------------------------------
# 모델
# ---------------------------------------------------------------------------
def load_from_hub(name: str):
    """Hugging Face 에서 (vocab, feature extractor, CTC 모델) 을 불러온다. 테스트에서는 이 함수를 바꿔 끼운다.

    토크나이저(Wav2Vec2PhonemeCTCTokenizer)는 phonemizer·espeak 가 필요해 쓰지 않고 vocab.json 만 읽는다.
    """
    try:
        from huggingface_hub import hf_hub_download
        from transformers import Wav2Vec2FeatureExtractor, Wav2Vec2ForCTC
    except ImportError as e:
        raise ModelLoadError(
            "MODEL_BACKEND=public 에는 transformers 가 필요합니다: pip install -e \".[public]\"") from e
    vocab = json.loads(Path(hf_hub_download(name, "vocab.json")).read_text(encoding="utf-8"))
    return vocab, Wav2Vec2FeatureExtractor.from_pretrained(name), Wav2Vec2ForCTC.from_pretrained(name)


class PublicPhonemeModel(PhonemeModel):
    requires_waveform = True

    def __init__(self, settings: Settings | None = None) -> None:
        s = settings or get_settings()
        self.name = s.PUBLIC_MODEL_NAME
        self.device = pick_device(s.MODEL_DEVICE)
        try:
            vocab, self.extractor, model = load_from_hub(self.name)
            self.model = model.to(self.device).eval()
        except ModelLoadError:
            raise
        except Exception as e:
            raise ModelLoadError(
                f"공개 모델을 불러올 수 없습니다: {self.name} ({type(e).__name__}: {str(e)[:200]}). "
                "인터넷 연결(Hugging Face)과 PUBLIC_MODEL_NAME 을 확인하세요.") from e

        if self.model.config.vocab_size != len(vocab):
            raise ModelLoadError(
                f"모델 출력 크기({self.model.config.vocab_size})와 vocab.json({len(vocab)})이 다릅니다.")
        self.mapping, self.map_report = build_mapping_matrix(vocab, load_phoneme_map(s.PUBLIC_PHONEME_MAP_PATH))
        self.mapping = self.mapping.to(self.device)
        stride = math.prod(self.model.config.conv_stride)
        self.frame_sec = stride / SAMPLE_RATE
        logger.info("public 모델 로드 완료: %s (device=%s, 출력 간격 %.0fms, 토큰 %d개 중 매핑 %d · 나눔 %d · 제외 %d)",
                    self.name, self.device, self.frame_sec * 1000, len(vocab), len(self.map_report["mapped"]),
                    len(self.map_report["split"]), len(self.map_report["excluded"]))

    def predict(self, mel: Tensor) -> Tensor:
        raise ModelContractError("public 모델은 멜이 아니라 원본 파형을 입력으로 받습니다. predict_waveform 을 쓰세요.")

    def predict_waveform(self, waveform: np.ndarray, num_frames: int) -> Tensor:
        """16kHz 모노 파형 → [num_frames, 40] 로그확률 (num_frames = 멜 프레임 T // 2)."""
        inputs = self.extractor(np.asarray(waveform, dtype=np.float32), sampling_rate=SAMPLE_RATE, return_tensors="pt")
        with torch.inference_mode():
            logits = self.model(inputs.input_values.to(self.device)).logits[0]  # [N, V]
            probs = logits.float().softmax(dim=-1) @ self.mapping  # [N, 40]
        probs = probs.cpu()
        if abs(self.frame_sec - MODEL_FRAME_SEC) > 1e-9 or probs.shape[0] != num_frames:
            probs = resample_probs(probs, num_frames)
        return check_log_probs(probs.clamp_min(1e-12).log(), expected_frames=num_frames, source="public 모델")
