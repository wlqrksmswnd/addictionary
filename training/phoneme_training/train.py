"""학습 진입점.

실행 (training/ 에서):
    python -m phoneme_training.train --config configs/stage1_librispeech.yaml
    python -m phoneme_training.train --config configs/stage1_librispeech.yaml --set train.batch_size=4 --set train.grad_accum=8

- resume: 기본 `--resume auto` — <output_root>/<run_name>/checkpoints 의 최신 step_*.pt 에서 이어서 (없으면 새로 시작).
- 단계별 학습: 2단계 설정의 `init_from` 에 1단계 가중치(final/model.pt)를 넣으면 가중치만 받아 새 옵티마이저로 시작.
  같은 단계 안에서 끊겼다 이어 할 때는 resume 이 init_from 보다 우선한다.
- 출력: checkpoints/step_*.pt(최신 keep_last 개), best/model.pt(검증 PER 최저), final/model.pt, reports/*.json,
  train_log.jsonl, train.log, vocab.json, config.yaml
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import random
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
import yaml
from torch.utils.data import DataLoader

from .checkpoint import latest_checkpoint, load_any, save_training_state, save_weights
from .config import load_config
from .data.mixing import (AudioDataset, Mixture, assert_disjoint, build_eval_sets, build_train_sources, collate,
                          length_grouped_batches)
from .evaluate import common_adapter_kwargs, pick_device, run_eval, setup_logging, write_report
from .model import build_model, ctc_step, set_base_trainable
from .vocab import Vocab

logger = logging.getLogger("phoneme_training")


def _seed_all(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def _optimizer(model: torch.nn.Module, lr: float, weight_decay: float) -> torch.optim.Optimizer:
    decay, no_decay = [], []
    for name, p in model.named_parameters():
        if name.startswith("wav2vec2.feature_extractor."):
            continue  # 항상 동결
        (no_decay if p.ndim < 2 or "layer_norm" in name or name.endswith(".bias") else decay).append(p)
    return torch.optim.AdamW([{"params": decay, "weight_decay": weight_decay},
                              {"params": no_decay, "weight_decay": 0.0}], lr=lr, betas=(0.9, 0.98), eps=1e-8)


def _scheduler(opt: torch.optim.Optimizer, total: int, warmup: int) -> torch.optim.lr_scheduler.LambdaLR:
    def f(step: int) -> float:
        if step < warmup:
            return (step + 1) / max(1, warmup)
        return max(0.0, (total - step) / max(1, total - warmup))
    return torch.optim.lr_scheduler.LambdaLR(opt, f)


def _apply_schedule(sched: torch.optim.lr_scheduler.LambdaLR) -> float:
    """resume 직후 현재 설정의 스케줄(max_steps·warmup)로 학습률을 다시 계산해 옵티마이저에 넣는다.

    scheduler.load_state_dict 는 last_epoch·base_lrs 만 복원하고 lr 함수는 새 설정의 것을 쓰지만, 옵티마이저의 lr 은
    체크포인트에 저장된 '이전 일정' 값이라 다음 sched.step() 전까지 한 스텝을 이전 학습률로 업데이트하게 된다.
    """
    for g, base, fn in zip(sched.optimizer.param_groups, sched.base_lrs, sched.lr_lambdas, strict=True):
        g["lr"] = base * fn(sched.last_epoch)
    sched._last_lr = [g["lr"] for g in sched.optimizer.param_groups]
    return sched._last_lr[0]


# resume 때 바뀌면 에폭별 배치 순서가 달라져 '이미 본 배치 건너뛰기'가 어긋나는 설정 (거부하지 않고 경고)
_ORDER_KEYS = ("train.seed", "train.batch_size", "train.grad_accum", "train.max_batch_seconds", "data.train")


def _flatten(d: Any, prefix: str = "") -> dict[str, Any]:
    if not isinstance(d, dict):
        return {prefix: d}
    out: dict[str, Any] = {}
    for k, v in d.items():
        out.update(_flatten(v, f"{prefix}.{k}" if prefix else str(k)))
    return out


def _warn_config_diff(old: dict[str, Any], new: dict[str, Any]) -> None:
    a, b = _flatten(old), _flatten(new)
    changed = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
    for k in changed:
        risky = any(k == p or k.startswith(p + ".") for p in _ORDER_KEYS)
        note = " (데이터 순서가 바뀌어 resume 위치가 어긋날 수 있음)" if risky else ""
        if k == "train.lr":
            note = " (base lr 은 체크포인트 값을 그대로 쓴다)"
        (logger.warning if risky or k == "train.lr" else logger.info)(
            "resume 설정 차이: %s = %r → %r%s", k, a.get(k), b.get(k), note)


def _rng_state() -> dict[str, Any]:
    st = {"python": random.getstate(), "numpy": np.random.get_state(), "torch": torch.get_rng_state()}
    if torch.cuda.is_available():
        st["cuda"] = torch.cuda.get_rng_state_all()
    return st


def _set_rng_state(st: dict[str, Any]) -> None:
    random.setstate(st["python"])
    np.random.set_state(st["numpy"])
    torch.set_rng_state(st["torch"])
    if "cuda" in st and torch.cuda.is_available():
        torch.cuda.set_rng_state_all(st["cuda"])


def train(cfg: dict[str, Any], resume: str = "auto") -> dict[str, Any]:
    paths, tcfg = cfg["paths"], cfg["train"]
    run_dir = Path(paths["output_root"]) / cfg["run_name"]
    ckpt_dir = run_dir / "checkpoints"
    run_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(run_dir / "train.log")
    (run_dir / "config.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")

    seed = int(tcfg.get("seed", 42))
    _seed_all(seed)
    device = pick_device(tcfg.get("device", "auto"))
    amp = bool(tcfg.get("fp16", True)) and device.type == "cuda"
    vocab = Vocab.from_contract(paths.get("contract"))
    vocab.save(run_dir / "vocab.json")
    logger.info("장치 %s · fp16 %s · 음소 %d개 (0=%s)", device, amp, len(vocab), vocab.phonemes[0])

    # ---- 데이터 ----
    common = common_adapter_kwargs(cfg, vocab)
    dcfg = cfg["data"]
    tr = dcfg["train"]
    sources = build_train_sources(tr["sources"], common, defaults={
        k: tr[k] for k in ("min_duration", "max_duration") if tr.get(k) is not None})
    eval_sets = build_eval_sets(dcfg.get("eval", []), common)
    assert_disjoint(sources, eval_sets)
    mixture = Mixture(sources, epoch_size=tr.get("epoch_size"), seed=seed)
    dataset = AudioDataset(mixture.samples, vocab, dcfg.get("sample_rate", 16_000))
    durations = [s.duration for s in mixture.samples]
    batch_size, accum = int(tcfg["batch_size"]), int(tcfg.get("grad_accum", 1))
    max_batch_seconds = tcfg.get("max_batch_seconds")

    def epoch_batches(epoch: int) -> list[list[int]]:
        return length_grouped_batches(mixture.epoch_indices(epoch), durations, batch_size, max_batch_seconds,
                                      seed=seed * 7919 + epoch)

    steps_per_epoch = max(1, len(epoch_batches(0)) // accum)
    total = int(tcfg.get("max_steps") or 0) or steps_per_epoch * int(tcfg.get("epochs", 1))
    warmup = int(tcfg.get("warmup_steps") or round(total * float(tcfg.get("warmup_ratio", 0.1))))
    logger.info("에폭당 %d스텝 (배치 %d × 누적 %d) · 전체 %d스텝 · warmup %d", steps_per_epoch, batch_size, accum,
                total, warmup)

    # ---- 모델/옵티마이저 ----
    model = build_model(cfg["model"]).to(device)
    opt = _optimizer(model, float(tcfg["lr"]), float(tcfg.get("weight_decay", 0.0)))
    sched = _scheduler(opt, total, warmup)
    scaler = torch.amp.GradScaler("cuda", enabled=amp)
    step, epoch, batch_in_epoch, best = 0, 0, 0, math.inf

    ck_path, resume_rec = None, None
    if resume == "auto":
        ck_path = latest_checkpoint(ckpt_dir)
    elif resume not in ("none", ""):
        ck_path = Path(resume)
    if ck_path:
        st = load_any(ck_path)
        if tuple(st["phonemes"]) != vocab.phonemes:
            raise ValueError("체크포인트 음소 순서가 규약 문서와 다릅니다.")
        model.load_state_dict(st["model_state"])
        opt.load_state_dict(st["optimizer"])
        sched.load_state_dict(st["scheduler"])
        scaler.load_state_dict(st["scaler"])
        step, epoch, batch_in_epoch = st["step"], st["epoch"], st["batch_in_epoch"]
        best = st.get("best_metric", math.inf)
        _set_rng_state(st["rng"])
        _warn_config_diff(st.get("train_config") or {}, cfg)
        old_lr = opt.param_groups[0]["lr"]
        new_lr = _apply_schedule(sched)
        logger.info("resume: %s (step %d, epoch %d, 배치 %d부터) · lr %.3e → %.3e (전체 %d스텝 · warmup %d 기준)",
                    ck_path, step, epoch, batch_in_epoch, old_lr, new_lr, total, warmup)
        resume_rec = {"type": "resume", "step": step, "checkpoint": str(ck_path), "old_lr": old_lr, "lr": new_lr,
                      "max_steps": total, "warmup": warmup}
        if step >= total:
            logger.warning("체크포인트 step %d 가 max_steps %d 이상입니다 → 더 학습하지 않고 최종 평가·저장만 합니다.",
                           step, total)
    elif cfg.get("init_from"):
        st = load_any(cfg["init_from"])
        if tuple(st["phonemes"]) != vocab.phonemes:
            raise ValueError("init_from 체크포인트 음소 순서가 규약 문서와 다릅니다.")
        model.load_state_dict(st["model_state"])
        logger.info("init_from: %s 의 가중치로 시작 (이전 단계 step %s)", cfg["init_from"], st.get("step"))

    loader_kw = dict(collate_fn=collate, num_workers=int(tcfg.get("num_workers", 2)),
                     pin_memory=device.type == "cuda")
    eval_kw = dict(batch_size=int(tcfg.get("eval_batch_size", 16)),
                   max_batch_seconds=tcfg.get("eval_max_batch_seconds", 200.0), amp=amp,
                   num_workers=int(tcfg.get("num_workers", 2)))
    periodic = {s["name"]: s.get("periodic_max_samples") for s in dcfg.get("eval", []) if s.get("periodic", True)}
    best_set = tcfg.get("best_metric_set") or next(iter(periodic), None)
    log_f = (run_dir / "train_log.jsonl").open("a", encoding="utf-8")

    def log(rec: dict[str, Any]) -> None:
        log_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        log_f.flush()

    if resume_rec:
        log(resume_rec)

    def state() -> dict[str, Any]:
        return {"model_state": model.state_dict(), "optimizer": opt.state_dict(), "scheduler": sched.state_dict(),
                "scaler": scaler.state_dict(), "step": step, "epoch": epoch, "batch_in_epoch": batch_in_epoch,
                "best_metric": best, "rng": _rng_state(), "phonemes": list(vocab.phonemes),
                "model_config": model.config.to_dict(), "train_config": cfg}

    def evaluate(final: bool = False) -> dict[str, Any]:
        nonlocal best
        out = {}
        for name, samples in eval_sets.items():
            if not final and name not in periodic:
                continue
            rep = run_eval(model, samples, vocab, device, max_samples=None if final else periodic.get(name),
                           **eval_kw)
            rep.update(set=name, step=step)
            tag = "final" if final else f"step_{step:08d}"
            write_report(run_dir / "reports" / f"{tag}_{name}.json", rep)
            logger.info("[eval %s] step %d PER %.4f loss %.4f (%d문장)", name, step, rep["per"], rep["loss"],
                        rep["n_utts"])
            out[name] = {"per": rep["per"], "loss": rep["loss"], "n_utts": rep["n_utts"]}
        log({"type": "eval", "step": step, "final": final, **out})
        if best_set in out and out[best_set]["per"] < best:
            best = out[best_set]["per"]
            save_weights(run_dir / "best" / "model.pt", model, vocab.phonemes, cfg, step, out)
        return out

    freeze_base = int(tcfg.get("freeze_base_steps", 0))
    model.train()
    set_base_trainable(model, step >= freeze_base)
    opt.zero_grad(set_to_none=True)
    t0, run_loss, run_n, micro = time.time(), 0.0, 0, 0
    last = {}
    while step < total:
        batches = epoch_batches(epoch)
        usable = len(batches) - len(batches) % accum  # 누적 단위로 끊어 resume 경계를 맞춘다
        if usable == 0:
            raise ValueError(f"에폭 배치 수({len(batches)})가 grad_accum({accum})보다 적습니다. 데이터를 늘리거나 누적을 줄이세요.")
        sub = batches[batch_in_epoch:usable]
        # 전역 RNG 를 쓰지 않도록 전용 generator → resume 해도 dropout/SpecAugment 난수 흐름이 같다
        loader = DataLoader(dataset, batch_sampler=sub, generator=torch.Generator().manual_seed(seed + epoch),
                            **loader_kw)
        for batch in loader:
            loss, _, _ = ctc_step(model, batch, device, amp)
            scaler.scale(loss / accum).backward()
            run_loss, run_n, micro = run_loss + loss.item(), run_n + 1, micro + 1
            if micro % accum:
                continue
            scaler.unscale_(opt)
            grad_norm = torch.nn.utils.clip_grad_norm_(
                [p for p in model.parameters() if p.requires_grad], float(tcfg.get("max_grad_norm", 1.0)))
            scaler.step(opt)
            scaler.update()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            batch_in_epoch += accum
            if step == freeze_base:
                set_base_trainable(model, True)
                logger.info("step %d: transformer 본체 학습 시작", step)
            if step % int(tcfg.get("log_every", 25)) == 0 or step == total:
                rec = {"type": "train", "step": step, "epoch": epoch, "loss": round(run_loss / max(1, run_n), 4),
                       "lr": sched.get_last_lr()[0], "grad_norm": round(float(grad_norm), 3),
                       "sec_per_step": round((time.time() - t0) / int(tcfg.get("log_every", 25)), 3)}
                logger.info("step %d/%d · loss %.4f · lr %.2e · grad %.2f", step, total, rec["loss"], rec["lr"],
                            rec["grad_norm"])
                log(rec)
                last = rec
                t0, run_loss, run_n = time.time(), 0.0, 0
            if eval_sets and step % int(tcfg.get("eval_every", 1000)) == 0 and step < total:
                evaluate()
            if step % int(tcfg.get("save_every", 500)) == 0 or step == total:
                save_training_state(ckpt_dir, step, state(), int(tcfg.get("keep_last", 3)))
            if step >= total:
                break
        else:
            epoch, batch_in_epoch = epoch + 1, 0
            continue
        break

    final_metrics = evaluate(final=True) if eval_sets else {}
    save_weights(run_dir / "final" / "model.pt", model, vocab.phonemes, cfg, step, final_metrics)
    log_f.close()
    logger.info("학습 종료: step %d · 결과 %s", step, run_dir)
    return {"step": step, "run_dir": str(run_dir), "last_train": last, "final_eval": final_metrics}


def main(argv: list[str] | None = None) -> dict[str, Any]:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--set", dest="overrides", action="append", default=[], help="설정 덮어쓰기 a.b=값 (여러 번)")
    ap.add_argument("--resume", default="auto", help="auto(최신 체크포인트) | none | 체크포인트 경로")
    args = ap.parse_args(argv)
    return train(load_config(args.config, args.overrides), resume=args.resume)


if __name__ == "__main__":
    main()
