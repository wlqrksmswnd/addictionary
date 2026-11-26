"""내보낸 TorchScript 가 백엔드 출력 규약(backend scripts/check_model.py · app/models/validation.py)과 맞는지 검사.

검사 항목 (여러 길이의 입력으로):
- 출력 shape [1, T', 40] 또는 [T', 40], 클래스 수 40
- T' == T // 2 (T = 백엔드 멜 프레임 수; torchaudio 가 있으면 실제 MelSpectrogram 프레임 수와도 대조)
- log_softmax: 프레임별 logsumexp ≈ 0 (백엔드 허용 오차 1e-3)
- NaN/Inf 없음 (0 입력 = 백엔드 로드 직후 자체 시험과 같은 조건 포함)
- vocab.json 순서 == 규약 문서 표
- (선택) 원본 체크포인트의 eager 출력과 일치 → trace 가 길이에 따라 깨지지 않았는지
- (선택) 백엔드 코드를 import 할 수 있으면 백엔드의 check_log_probs 로도 검사

실행:
    python -m phoneme_training.verify_export --model .../export/phoneme_model.pt [--checkpoint .../final/model.pt]
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

import torch

from .vocab import NUM_CLASSES, REPO_ROOT, Vocab

logger = logging.getLogger("phoneme_training")

HOP, WIN = 160, 400
# 0.25초(짧은 단어) ~ 10초, 경계값 포함. 31840 샘플 = 멜 200프레임(백엔드 자체 시험 길이)
TEST_LENGTHS = (4_000, 16_000, 31_840, 31_999, 48_123, 80_000, 160_077)


def mel_frames(n: int, center: bool) -> int:
    return 1 + n // HOP if center else 1 + (n - WIN) // HOP


def _torchaudio_frames(n: int, center: bool) -> int | None:
    try:
        import torchaudio
    except ImportError:
        return None
    mel = torchaudio.transforms.MelSpectrogram(sample_rate=16000, n_fft=400, win_length=400, hop_length=160,
                                               n_mels=80, center=center, power=2.0, window_fn=torch.hann_window)
    return int(mel(torch.zeros(n)).shape[-1])


def _backend_checker():
    backend = REPO_ROOT / "backend"
    if not backend.is_dir():
        return None
    sys.path.insert(0, str(backend))
    try:
        from app.models.validation import check_log_probs
        return check_log_probs
    except Exception:  # noqa: BLE001 — 백엔드 의존성이 없으면 자체 검사만
        return None
    finally:
        sys.path.remove(str(backend))


def verify(model_path: str | Path, reference_checkpoint: str | Path | None = None, mel_center: bool = True,
           contract: str | None = None, lengths: tuple[int, ...] = TEST_LENGTHS) -> dict[str, Any]:
    model_path = Path(model_path)
    model = torch.jit.load(str(model_path), map_location="cpu").eval()
    ref_model = None
    if reference_checkpoint:
        from .export import load_eval_model
        from .model import ContractWrapper, LogProbCore, conv_geometry

        m, _ = load_eval_model(reference_checkpoint)
        r, s = conv_geometry(m.config)
        ref_model = ContractWrapper(LogProbCore(m), r, s, center=mel_center).eval()
    backend_check = _backend_checker()
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        (logger.info if ok else logger.error)("%s %s %s", "OK  " if ok else "FAIL", name, detail)

    vocab = Vocab.from_contract(contract)
    vfile = model_path.parent / "vocab.json"
    if vfile.is_file():
        add("vocab.json == 규약 표", tuple(json.loads(vfile.read_text(encoding="utf-8"))) == vocab.phonemes)

    g = torch.Generator().manual_seed(0)
    for n in lengths:
        for kind in ("zeros", "noise"):
            wav = torch.zeros(1, n) if kind == "zeros" else 0.1 * torch.randn(1, n, generator=g)
            t = mel_frames(n, mel_center)
            ta = _torchaudio_frames(n, mel_center) if kind == "zeros" else None
            if ta is not None:
                add(f"N={n} 멜 프레임 공식", ta == t, f"공식 {t} / torchaudio {ta}")
            with torch.no_grad():
                out = model(wav)
            if isinstance(out, (tuple, list)):
                out = out[0]
            shape_ok = out.dim() in (2, 3) and (out.dim() == 2 or out.shape[0] == 1)
            o = out[0] if out.dim() == 3 else out
            label = f"N={n} {kind}"
            add(f"{label} shape", shape_ok and o.shape == (t // 2, NUM_CLASSES),
                f"{list(out.shape)} (기대 [1, {t // 2}, {NUM_CLASSES}])")
            add(f"{label} NaN/Inf 없음", bool(torch.isfinite(o).all()))
            lse = float((o.logsumexp(dim=-1)).abs().max()) if o.numel() else 0.0
            add(f"{label} log_softmax", lse <= 1e-3, f"max|logsumexp| {lse:.2e}")
            if backend_check is not None:
                try:
                    backend_check(out, num_input_frames=t, source="내보낸 모델")
                    add(f"{label} 백엔드 check_log_probs", True)
                except Exception as e:  # noqa: BLE001
                    add(f"{label} 백엔드 check_log_probs", False, str(e))
            if ref_model is not None:
                with torch.no_grad():
                    ref = ref_model(wav)
                diff = float((ref - out).abs().max()) if ref.shape == out.shape else float("inf")
                add(f"{label} eager 출력과 일치", diff <= 1e-3, f"max diff {diff:.2e}")
    ok = all(c["ok"] for c in checks)
    report = {"ok": ok, "model": str(model_path), "mel_center": mel_center,
              "backend_checker_used": backend_check is not None,
              "n_checks": len(checks), "n_failed": sum(not c["ok"] for c in checks), "checks": checks,
              "note": "입력은 원본 파형 [1, N]. 백엔드 custom 어댑터는 현재 멜 [1, T, 80] 을 넣으므로 파형 입력 경로가 필요."}
    (model_path.parent / "verify_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                                          encoding="utf-8")
    logger.info("규약 검사 %s (%d개 중 실패 %d) → %s", "통과" if ok else "실패", len(checks), report["n_failed"],
                model_path.parent / "verify_report.json")
    return report


def main(argv: list[str] | None = None) -> dict[str, Any]:
    from .evaluate import setup_logging

    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="phoneme_model.pt (TorchScript)")
    ap.add_argument("--checkpoint", default=None, help="원본 체크포인트 (eager 출력 대조용, 선택)")
    ap.add_argument("--mel-center", default="true", choices=["true", "false"])
    ap.add_argument("--contract", default=None)
    args = ap.parse_args(argv)
    setup_logging()
    rep = verify(args.model, args.checkpoint, args.mel_center == "true", args.contract)
    if not rep["ok"]:
        raise SystemExit(1)
    return rep


if __name__ == "__main__":
    main()
