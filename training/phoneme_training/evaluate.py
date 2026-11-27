"""검증: PER + 음소별 혼동 상위 항목을 JSON 리포트로 저장.

실행 (training/ 에서):
    python -m phoneme_training.evaluate --config configs/stage1_librispeech.yaml \
        --checkpoint /content/drive/MyDrive/pronunciation_model/stage1_librispeech/final/model.pt
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

import torch
from torch import nn
from torch.utils.data import DataLoader

from .data.base import Sample
from .data.mixing import AudioDataset, build_eval_sets, collate, length_grouped_batches
from .g2p import build_phonemizer
from .metrics import PerAccumulator, greedy_decode
from .model import ctc_step
from .vocab import Vocab

logger = logging.getLogger("phoneme_training")


def setup_logging(log_file: Path | None = None) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=handlers, force=True)


def pick_device(name: str = "auto") -> torch.device:
    if name == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(name)


def common_adapter_kwargs(cfg: dict[str, Any], vocab: Vocab) -> dict[str, Any]:
    paths = cfg.get("paths", {})
    phonemizer = build_phonemizer(cfg.get("g2p"), vocab.arpabet)
    return {"phonemizer": phonemizer.sentence, "cache_dir": paths.get("cache_dir"),
            "rebuild_cache": bool(cfg.get("data", {}).get("rebuild_cache", False))}


def _spread(samples: list[Sample], n: int | None) -> list[Sample]:
    if not n or len(samples) <= n:
        return samples
    step = len(samples) / n
    return [samples[int(k * step)] for k in range(n)]


@torch.no_grad()
def run_eval(model: nn.Module, samples: list[Sample], vocab: Vocab, device: torch.device, *, batch_size: int = 16,
             max_batch_seconds: float | None = 200.0, amp: bool = False, num_workers: int = 0,
             max_samples: int | None = None, top_k: int = 30) -> dict[str, Any]:
    samples = _spread(samples, max_samples)
    ds = AudioDataset(samples, vocab)
    batches = length_grouped_batches(list(range(len(samples))), [s.duration for s in samples], batch_size,
                                     max_batch_seconds, shuffle=False)
    loader = DataLoader(ds, batch_sampler=batches, collate_fn=collate, num_workers=num_workers,
                        generator=torch.Generator().manual_seed(0))
    was_training = model.training
    model.eval()
    acc, loss_sum, n_batches = PerAccumulator(), 0.0, 0
    for batch in loader:
        loss, log_probs, out_lens = ctc_step(model, batch, device, amp)
        loss_sum += float(loss)
        n_batches += 1
        for k, hyp in zip(batch["index"].tolist(), greedy_decode(log_probs, out_lens), strict=True):
            s = samples[k]
            acc.add(s.phonemes, vocab.decode(hyp), s.utt_id)
    model.train(was_training)
    rep = acc.report(top_k)
    rep["loss"] = round(loss_sum / max(1, n_batches), 4)
    return rep


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


def main(argv: list[str] | None = None) -> dict[str, Any]:
    from .checkpoint import load_any
    from .config import load_config
    from .model import build_model

    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--checkpoint", required=True, help="model.pt(가중치) 또는 step_*.pt(학습 상태)")
    ap.add_argument("--sets", default=None, help="평가할 세트 이름, 쉼표 구분 (기본: data.eval 전체)")
    ap.add_argument("--out", default=None, help="리포트 폴더 (기본: 체크포인트 옆 reports/)")
    ap.add_argument("--max-samples", type=int, default=None)
    ap.add_argument("--set", dest="overrides", action="append", default=[])
    args = ap.parse_args(argv)
    setup_logging()
    cfg = load_config(args.config, args.overrides)
    vocab = Vocab.from_contract(cfg.get("paths", {}).get("contract"))
    ck = load_any(args.checkpoint)
    if tuple(ck["phonemes"]) != vocab.phonemes:
        raise ValueError("체크포인트 음소 순서가 규약 문서와 다릅니다.")
    model = build_model({**cfg.get("model", {}), "tiny": False, "config_dict": ck["model_config"]})
    model.load_state_dict(ck["model_state"])
    device = pick_device(cfg.get("train", {}).get("device", "auto"))
    model.to(device)
    specs = cfg["data"]["eval"]
    if args.sets:
        wanted = set(args.sets.split(","))
        specs = [s for s in specs if s["name"] in wanted]
    eval_sets = build_eval_sets(specs, common_adapter_kwargs(cfg, vocab))
    out_dir = Path(args.out) if args.out else Path(args.checkpoint).parent / "reports"
    tcfg = cfg.get("train", {})
    results = {}
    for name, samples in eval_sets.items():
        rep = run_eval(model, samples, vocab, device, batch_size=tcfg.get("eval_batch_size", 16),
                       max_batch_seconds=tcfg.get("eval_max_batch_seconds", 200.0),
                       amp=bool(tcfg.get("fp16")) and device.type == "cuda", max_samples=args.max_samples)
        rep.update(set=name, checkpoint=str(args.checkpoint), step=ck.get("step"))
        write_report(out_dir / f"eval_{name}.json", rep)
        logger.info("[%s] PER %.4f (%d문장) → %s", name, rep["per"], rep["n_utts"], out_dir / f"eval_{name}.json")
        results[name] = rep
    return results


if __name__ == "__main__":
    main()
