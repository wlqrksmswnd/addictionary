"""실행 폴더의 학습 결과를 마크다운으로 정리 → <run_dir>/results_summary.md

    python scripts/summarize_run.py /content/drive/MyDrive/pronunciation_model/stage1_librispeech

읽는 것 (phoneme_training/train.py 가 쓰는 형식)
- train_log.jsonl: {"type": "train", step, epoch, loss, lr, grad_norm, sec_per_step}
                   {"type": "eval", step, final, <세트 이름>: {per, loss, n_utts}, ...}
                   {"type": "resume", step, checkpoint, old_lr, lr, max_steps, warmup}
- reports/step_XXXXXXXX_<세트>.json, reports/final_<세트>.json: {per, loss, n_utts, substitutions, ...}
  (주기 평가는 periodic_max_samples 만큼의 일부, final 은 전체)
- config.yaml: 마지막 실행 때의 설정 (resume 하며 바꾼 값 포함)
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

_REPORT = re.compile(r"^(?:step_(?P<step>\d+)|(?P<final>final))_(?P<set>.+)\.json$")

CONFIG_KEYS = ("run_name", "init_from", "train.max_steps", "train.epochs", "train.lr", "train.warmup_ratio",
               "train.warmup_steps", "train.batch_size", "train.grad_accum", "train.max_batch_seconds", "train.fp16",
               "train.eval_every", "train.save_every", "train.keep_last", "train.best_metric_set", "train.seed",
               "model.pretrained", "model.gradient_checkpointing", "model.mask_time_prob", "model.mask_feature_prob",
               "data.train.max_duration", "data.train.epoch_size")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue  # 세션이 끊기며 잘린 마지막 줄
    return out


def collect_evals(run_dir: Path, log: list[dict[str, Any]]) -> dict[tuple[int, bool], dict[str, dict[str, Any]]]:
    """{(step, final): {세트: {per, n_utts, loss}}}. reports/*.json 이 있으면 그 값이 우선 (같은 스텝은 마지막 값)."""
    evals: dict[tuple[int, bool], dict[str, dict[str, Any]]] = {}
    for rec in log:
        if rec.get("type") != "eval":
            continue
        key = (int(rec["step"]), bool(rec.get("final")))
        for k, v in rec.items():
            if isinstance(v, dict) and "per" in v:
                evals.setdefault(key, {})[k] = v
    rep_dir = run_dir / "reports"
    if rep_dir.is_dir():
        for p in sorted(rep_dir.glob("*.json")):
            m = _REPORT.match(p.name)
            if not m:
                continue
            try:
                r = json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            final = m.group("final") is not None
            step = int(r.get("step", 0)) if final else int(m.group("step"))
            evals.setdefault((step, final), {})[m.group("set")] = {
                k: r.get(k) for k in ("per", "loss", "n_utts", "substitutions", "deletions", "insertions")}
    return evals


def _flatten(d: Any, prefix: str = "") -> dict[str, Any]:
    if not isinstance(d, dict):
        return {prefix: d}
    out: dict[str, Any] = {}
    for k, v in d.items():
        out.update(_flatten(v, f"{prefix}.{k}" if prefix else str(k)))
    return out


def load_config(run_dir: Path) -> dict[str, Any]:
    p = run_dir / "config.yaml"
    if not p.is_file():
        return {}
    import yaml

    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def _fmt(v: Any) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.3e}" if (v != 0 and abs(v) < 1e-2) else f"{v:.4f}".rstrip("0").rstrip(".")
    return str(v)


def summarize(run_dir: Path) -> str:
    log = read_jsonl(run_dir / "train_log.jsonl")
    evals = collect_evals(run_dir, log)
    cfg = load_config(run_dir)
    flat = _flatten(cfg)
    best_set = flat.get("train.best_metric_set")
    L = [f"# 학습 결과 요약 — `{run_dir.name}`\n", f"- 실행 폴더: `{run_dir}`"]

    # (a) 평가 표
    L.append("\n## 평가 (PER, 낮을수록 좋음)\n")
    sets = sorted({s for v in evals.values() for s in v}, key=lambda s: (s != best_set, s))
    if evals:
        L.append("| 스텝 | " + " | ".join(f"{s}{' (best 기준)' if s == best_set else ''}" for s in sets) + " |")
        L.append("|---|" + "---|" * len(sets))
        best_per = min((v[best_set]["per"] for v in evals.values() if best_set in v
                        and v[best_set].get("per") is not None), default=None)
        for (step, final), row in sorted(evals.items(), key=lambda kv: (kv[0][0], kv[0][1])):
            cells = []
            for s in sets:
                r = row.get(s)
                if not r or r.get("per") is None:
                    cells.append("-")
                    continue
                txt = f"{r['per']:.4f}"
                if s == best_set and best_per is not None and r["per"] == best_per:
                    txt = f"**{txt}**"
                if r.get("n_utts"):
                    txt += f" ({r['n_utts']}문장)"
                cells.append(txt)
            L.append(f"| {step}{' (final, 전체)' if final else ''} | " + " | ".join(cells) + " |")
        L.append("\n주기 평가는 `periodic_max_samples` 만큼의 일부, final 은 세트 전체로 계산한 값.")
    else:
        L.append("평가 기록이 없습니다.")

    # (b) 마지막 학습 상태
    trains = [r for r in log if r.get("type") == "train"]
    L.append("\n## 마지막 학습 기록\n")
    if trains:
        t = trains[-1]
        L.append("| 스텝 | 에폭 | loss | lr | grad_norm | 초/스텝 |")
        L.append("|---|---|---|---|---|---|")
        L.append(f"| {t.get('step')} | {t.get('epoch')} | {_fmt(t.get('loss'))} | {_fmt(t.get('lr'))} | "
                 f"{_fmt(t.get('grad_norm'))} | {_fmt(t.get('sec_per_step'))} |")
    else:
        L.append("학습 기록이 없습니다.")
    resumes = [r for r in log if r.get("type") == "resume"]
    if resumes:
        L.append("\n### resume 기록\n")
        L.append("| 이어 한 스텝 | max_steps | warmup | lr (이전 일정 → 새 일정) |")
        L.append("|---|---|---|---|")
        for r in resumes:
            L.append(f"| {r.get('step')} | {r.get('max_steps')} | {r.get('warmup')} | "
                     f"{_fmt(r.get('old_lr'))} → {_fmt(r.get('lr'))} |")

    # (c) 설정
    L.append("\n## 사용한 설정 (config.yaml, 마지막 실행 기준)\n")
    if flat:
        L.append("| 항목 | 값 |")
        L.append("|---|---|")
        for k in CONFIG_KEYS:
            if k in flat:
                L.append(f"| `{k}` | {_fmt(flat[k])} |")
        for i, src in enumerate((cfg.get("data") or {}).get("train", {}).get("sources", []) or []):
            args = src.get("args") or {}
            sub = ", ".join(f"{k}={args[k]}" for k in ("max_hours", "fraction", "max_samples") if args.get(k))
            L.append(f"| `data.train.sources.{i}` | {src.get('adapter')}/{args.get('split')} · ratio "
                     f"{src.get('ratio', 1.0)}{' · ' + sub if sub else ''} |")
    else:
        L.append("config.yaml 이 없습니다.")
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> str:
    ap = argparse.ArgumentParser(description="학습 결과를 results_summary.md 로 정리")
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--out", type=Path, default=None, help="기본: <run_dir>/results_summary.md")
    a = ap.parse_args(argv)
    if not a.run_dir.is_dir():
        raise SystemExit(f"실행 폴더가 없습니다: {a.run_dir}")
    text = summarize(a.run_dir)
    out = a.out or a.run_dir / "results_summary.md"
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"→ {out}")
    return text


if __name__ == "__main__":
    main()
