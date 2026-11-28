"""학습 체크포인트 → 백엔드용 TorchScript (phoneme_model.pt) + vocab.json + export_info.json, 그리고 규약 검사.

실행 (training/ 에서):
    python -m phoneme_training.export \
        --checkpoint /content/drive/MyDrive/pronunciation_model/stage1_librispeech/final/model.pt

입력은 **원본 파형** [1, N] (16kHz 모노 float32, VAD 로 자른 뒤) — 백엔드 멜 [1, T, 80] 이 아니다.
출력은 [1, T // 2, 40] log_softmax, T = 백엔드 멜 프레임 수 (center=True: 1 + N // 160).
→ 백엔드 custom 어댑터는 지금 멜만 넣으므로, 파형 입력 경로가 생겨야 이 파일을 쓸 수 있다 (README '백엔드 연동' 참고).
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

import torch

from .checkpoint import load_any
from .model import ContractWrapper, LogProbCore, build_model, conv_geometry
from .vocab import Vocab

logger = logging.getLogger("phoneme_training")


def load_eval_model(checkpoint: str | Path) -> tuple[torch.nn.Module, dict[str, Any]]:
    ck = load_any(checkpoint)
    model = build_model({"config_dict": ck["model_config"], "spec_augment": False})
    model.load_state_dict(ck["model_state"])
    return model.eval().cpu(), ck


def export(checkpoint: str | Path, out_dir: str | Path, mel_center: bool = True, contract: str | None = None,
           trace_seconds: float = 2.0) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    vocab = Vocab.from_contract(contract)
    model, ck = load_eval_model(checkpoint)
    if tuple(ck["phonemes"]) != vocab.phonemes:
        raise ValueError("체크포인트 음소 순서가 규약 문서와 다릅니다 — 내보내기 중단.")
    receptive, stride = conv_geometry(model.config)
    core = LogProbCore(model).eval()
    example = torch.randn(1, int(trace_seconds * 16_000))
    with torch.no_grad():
        traced = torch.jit.trace(core, example, check_trace=False, strict=False)
    wrapper = ContractWrapper(traced, receptive, stride, center=mel_center).eval()
    scripted = torch.jit.script(wrapper)
    path = out / "phoneme_model.pt"
    scripted.save(str(path))
    vocab.save(out / "vocab.json")
    import transformers

    info = {
        "file": path.name,
        "format": "torchscript",
        "input": "waveform float32 [1, N] (또는 [N]), 16kHz 모노, 범위 -1~1, VAD 후. 정규화는 모델 안에서",
        "output": "log_softmax float32 [1, T // 2, 40], T = 백엔드 멜 프레임 수",
        "mel_center": mel_center,
        "frame_formula": "T = 1 + N // 160" if mel_center else "T = 1 + (N - 400) // 160",
        "classes": list(vocab.phonemes),
        "conv_receptive_field": receptive, "conv_stride": stride,
        "source_checkpoint": str(checkpoint), "step": ck.get("step"), "metrics": ck.get("metrics", {}),
        "torch": torch.__version__, "transformers": transformers.__version__,
    }
    (out / "export_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    logger.info("내보냄: %s", path)
    return path


def main(argv: list[str] | None = None) -> dict[str, Any]:
    from .evaluate import setup_logging
    from .verify_export import verify

    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", required=True, help="final/model.pt, best/model.pt 또는 checkpoints/step_*.pt")
    ap.add_argument("--out", default=None, help="출력 폴더 (기본: 체크포인트 폴더/export)")
    ap.add_argument("--mel-center", default="true", choices=["true", "false"],
                    help="백엔드 MEL_CENTER 와 같게 (기본 true)")
    ap.add_argument("--contract", default=None, help="model_contract.md 경로 (기본: ../backend/docs)")
    ap.add_argument("--skip-verify", action="store_true")
    args = ap.parse_args(argv)
    setup_logging()
    out = Path(args.out) if args.out else Path(args.checkpoint).parent / "export"
    center = args.mel_center == "true"
    path = export(args.checkpoint, out, mel_center=center, contract=args.contract)
    if args.skip_verify:
        return {"path": str(path)}
    report = verify(path, reference_checkpoint=args.checkpoint, mel_center=center, contract=args.contract)
    if not report["ok"]:
        raise SystemExit("규약 검사 실패 — verify_report.json 을 확인하세요.")
    return {"path": str(path), "verify": report}


if __name__ == "__main__":
    main()
