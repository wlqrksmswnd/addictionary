"""모델 점검 리포트: 샘플 음성으로 모델을 돌려 출력 shape, 음소별 평균 확률, 정렬 신뢰도·GOP 분포를 정리한다.

실행: python -m scripts.check_model [--backend public] [--samples data/samples/generated]
                                  [--out configs/thresholds_report.md]

- 샘플 폴더의 samples.json([{file, text}, ...])을 읽는다. 없으면 scripts/make_samples_sapi.py 로 만든다 (Windows).
- 정렬 신뢰도는 '맞는 문장'과 '다른 문장'(다음 샘플의 문장)으로 각각 정렬해 두 분포를 비교한다
  → MIN_ALIGN_CONFIDENCE 를 어디에 둘지 판단하는 데 쓴다.
- 결과는 **참고값**이다. 샘플이 합성 음성이거나 몇 개뿐이면 실제 학습자 녹음으로 다시 돌려야 한다.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import torch

from app.core.config import get_settings
from app.core.constants import INDEX_TO_PHONEME, PHONEME_TO_INDEX, model_output_length
from app.models.factory import get_phoneme_model
from app.services.alignment import AlignmentError, forced_align
from app.services.audio import preprocess_audio
from app.services.features import log_mel
from app.services.g2p import sentence_to_phonemes
from app.services.gop import compute_gops

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _resolve(p: str) -> Path:
    path = Path(p)
    return path if path.is_absolute() else BACKEND_ROOT / path


def _pct(values: list[float], q: float) -> float:
    s = sorted(values)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def _dist(values: list[float]) -> str:
    if not values:
        return "-"
    return (f"min {min(values):.3f} · p25 {_pct(values, .25):.3f} · 중앙 {statistics.median(values):.3f} · "
            f"p75 {_pct(values, .75):.3f} · max {max(values):.3f} (n={len(values)})")


def _infer(model, waveform, mel):
    if getattr(model, "requires_waveform", False):
        return model.predict_waveform(waveform, num_frames=model_output_length(mel.shape[0]))
    return model.predict(mel)


def run(backend: str, samples_dir: Path, work: Path) -> dict:
    s = get_settings()
    samples = json.loads((samples_dir / "samples.json").read_text(encoding="utf-8"))
    if len(samples) < 2:
        raise SystemExit("samples.json 에 샘플이 2개 이상 있어야 합니다 (다른 문장 비교용).")

    t0 = time.perf_counter()
    model = None if backend == "mock" else get_phoneme_model(backend)
    load_sec = time.perf_counter() - t0

    rows, conf_ok, conf_bad, gops, spp = [], [], [], [], []
    per_phoneme = defaultdict(lambda: {"n": 0, "prob": [], "gop": []})
    class_mass = torch.zeros(40)
    total_frames = 0
    for i, sample in enumerate(samples):
        audio = preprocess_audio(samples_dir / sample["file"], work)
        if not audio.ok:
            rows.append({"file": sample["file"], "text": sample["text"], "skip": audio.retry_reason})
            continue
        g2p = sentence_to_phonemes(sample["text"])
        mel = log_mel(audio.waveform)
        m = model or get_phoneme_model("mock", phonemes=g2p.phonemes)
        t = time.perf_counter()
        lp = _infer(m, audio.waveform, mel)
        infer_ms = (time.perf_counter() - t) * 1000

        expected = model_output_length(mel.shape[0])
        class_mass += lp.exp().sum(dim=0)
        total_frames += lp.shape[0]
        spp.append(audio.speech_sec / len(g2p.phonemes))

        targets = [PHONEME_TO_INDEX[p] for p in g2p.phonemes]
        ali = forced_align(lp, targets)
        conf_ok.append(ali.confidence)
        for seg, g in zip(ali.segments, compute_gops(lp, ali), strict=True):
            d = per_phoneme[seg.phoneme]
            d["n"] += 1
            d["prob"].append(float(lp[seg.start_frame:seg.end_frame, seg.phoneme_id].exp().mean()))
            d["gop"].append(g.gop)
            gops.append(g.gop)

        other = samples[(i + 1) % len(samples)]["text"]  # 다른 문장으로 정렬 → 신뢰도가 낮아야 정상
        try:
            bad = forced_align(lp, [PHONEME_TO_INDEX[p] for p in sentence_to_phonemes(other).phonemes]).confidence
        except AlignmentError:
            bad = None
        if bad is not None:
            conf_bad.append(bad)
        rows.append({"file": sample["file"], "text": sample["text"], "sec": audio.duration_sec, "mel_t": mel.shape[0],
                     "expected": expected, "got": tuple(lp.shape), "ok": tuple(lp.shape) == (expected, 40),
                     "conf": ali.confidence, "conf_other": bad, "other": other, "ms": infer_ms})
    return {"settings": s, "backend": backend, "rows": rows, "conf_ok": conf_ok, "conf_bad": conf_bad, "gops": gops,
            "spp": spp, "per_phoneme": per_phoneme, "class_mass": class_mass, "frames": total_frames,
            "load_sec": load_sec, "model": model, "samples_dir": samples_dir}


def report(r: dict) -> str:
    s = r["settings"]
    model = r["model"]
    name = {"public": s.PUBLIC_MODEL_NAME, "custom": s.MODEL_CHECKPOINT_PATH}.get(r["backend"], "MockPhonemeModel")
    device = getattr(model, "device", "cpu")
    rows = [x for x in r["rows"] if "skip" not in x]
    skipped = [x for x in r["rows"] if "skip" in x]
    sources = sorted({json.dumps(x.get("source", "")) for x in json.loads(
        (r["samples_dir"] / "samples.json").read_text(encoding="utf-8"))})
    L = []
    L.append("# 모델 점검 리포트 (임계값 참고용)\n")
    L.append(f"- 생성: {datetime.now():%Y-%m-%d %H:%M} · `python -m scripts.check_model`")
    L.append(f"- 모델: `MODEL_BACKEND={r['backend']}` · `{name}` · device={device} · 로드 {r['load_sec']:.1f}초")
    sd = r["samples_dir"]
    shown = sd.relative_to(BACKEND_ROOT) if sd.is_relative_to(BACKEND_ROOT) else sd
    L.append(f"- 샘플: `{shown}` "
             f"{len(r['rows'])}개 (출처: {', '.join(json.loads(x) or '미기재' for x in sources)})")
    L.append("\n> **참고값이다.** 샘플이 합성 음성(SAPI)이거나 몇 개뿐이면 분포를 대표하지 못한다. "
             "실제 원어민·한국인 학습자 녹음으로 다시 돌린 뒤 임계값을 정할 것. "
             f"public 모델(`{s.PUBLIC_MODEL_NAME}`)은 파이프라인 확인용이며 최종 모델이 아니다.\n")

    L.append("## 1. 출력 규약 (shape)\n")
    L.append("| 파일 | 문장 | 길이(초) | 멜 T | 기대 [T//2, 40] | 실제 | 결과 | 추론 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for x in rows:
        L.append(f"| {x['file']} | {x['text']} | {x['sec']:.2f} | {x['mel_t']} | [{x['expected']}, 40] | "
                 f"{list(x['got'])} | {'OK' if x['ok'] else '**불일치**'} | {x['ms']:.0f}ms |")
    for x in skipped:
        L.append(f"| {x['file']} | {x['text']} | - | - | - | - | 전처리 retry: {x['skip']} | - |")

    L.append("\n## 2. 정렬 신뢰도 (`MIN_ALIGN_CONFIDENCE`, 현재 "
             f"{s.MIN_ALIGN_CONFIDENCE})\n")
    L.append("정렬 경로 전체 평균 로그확률. 맞는 문장은 높고(0에 가까움) 다른 문장은 낮아야 한다.\n")
    L.append("| 파일 | 맞는 문장 | 다른 문장으로 정렬 | 다른 문장 |")
    L.append("|---|---|---|---|")
    for x in rows:
        other = f"{x['conf_other']:.3f}" if x["conf_other"] is not None else "정렬 불가"
        L.append(f"| {x['file']} | {x['conf']:.3f} | {other} | {x['other']} |")
    L.append(f"\n- 맞는 문장: {_dist(r['conf_ok'])}")
    L.append(f"- 다른 문장: {_dist(r['conf_bad'])}")
    if r["conf_ok"] and r["conf_bad"]:
        lo_ok, hi_bad = min(r["conf_ok"]), max(r["conf_bad"])
        now = s.MIN_ALIGN_CONFIDENCE
        miss_ok = sum(c < now for c in r["conf_ok"])
        pass_bad = sum(c >= now for c in r["conf_bad"])
        L.append(f"- 현재 기준 {now} 적용 시: 맞는 문장 {miss_ok}/{len(r['conf_ok'])}개를 재녹음으로 잘못 판정, "
                 f"다른 문장 {pass_bad}/{len(r['conf_bad'])}개를 통과시킴")
        if lo_ok > hi_bad:
            L.append(f"- 두 분포가 겹치지 않는다 (맞는 문장 최솟값 {lo_ok:.3f} > 다른 문장 최댓값 {hi_bad:.3f}). "
                     f"참고 후보: 중간값 **{(lo_ok + hi_bad) / 2:.2f}**")
        else:
            L.append(f"- 두 분포가 겹친다 (맞는 문장 최솟값 {lo_ok:.3f} ≤ 다른 문장 최댓값 {hi_bad:.3f}) "
                     "→ 신뢰도만으로는 구분이 어렵다")

    L.append(f"\n## 3. GOP 분포 — 맞는 문장 (`GOP_SCORE_FLOOR` {s.GOP_SCORE_FLOOR} → 0점, "
             f"`GOP_SCORE_CEIL` {s.GOP_SCORE_CEIL} → 100점)\n")
    g = r["gops"]
    L.append(f"- {_dist(g)}")
    if g:
        rng = s.GOP_SCORE_CEIL - s.GOP_SCORE_FLOOR
        score = lambda v: max(0.0, min(100.0, (v - s.GOP_SCORE_FLOOR) / rng * 100))  # noqa: E731
        low = sum(score(v) < s.LOW_SCORE_TIP_THRESHOLD for v in g)
        L.append(f"- 현재 환산으로 점수: 중앙 {score(statistics.median(g)):.0f}점, p25 {score(_pct(g, .25)):.0f}점, "
                 f"p5 {score(_pct(g, .05)):.0f}점 · `LOW_SCORE_TIP_THRESHOLD`({s.LOW_SCORE_TIP_THRESHOLD}) 미만 "
                 f"{low}/{len(g)}개")
        L.append(f"- 참고: 맞게 읽은 음성의 p5 GOP 는 {_pct(g, .05):.2f}. "
                 "정상 발음이 대부분 높은 점수가 되려면 FLOOR 를 "
                 "이보다 충분히 낮게 둬야 한다. 오류 발음 녹음의 GOP 분포와 함께 보고 정할 것.")

    L.append("\n## 4. 음소별 — 정렬 구간의 정답 음소 평균 확률 / 평균 GOP (맞는 문장)\n")
    L.append("| 음소 | 개수 | 평균 확률 | 평균 GOP |")
    L.append("|---|---|---|---|")
    for ph, d in sorted(r["per_phoneme"].items(), key=lambda kv: statistics.mean(kv[1]["prob"])):
        L.append(f"| {ph} | {d['n']} | {statistics.mean(d['prob']):.3f} | {statistics.mean(d['gop']):.2f} |")
    L.append("\n(위쪽일수록 모델이 잘 못 듣는 음소. 샘플에 없는 음소는 표에 없다.)")

    L.append("\n## 5. 전체 프레임의 클래스별 평균 확률 (상위 12)\n")
    mass = (r["class_mass"] / max(1, r["frames"])).tolist()
    top = sorted(range(40), key=lambda k: -mass[k])[:12]
    L.append("| 클래스 | 평균 확률 |")
    L.append("|---|---|")
    for k in top:
        L.append(f"| {INDEX_TO_PHONEME[k]} | {mass[k]:.3f} |")
    L.append(f"\n- blank 평균 확률 {mass[0]:.3f} — CTC 모델은 대부분 프레임에서 blank 가 우세하다(peaky). "
             "Mock(blank ≈ 0)과 크게 다르므로 오류 판별 기준(`INSERTION_MIN_PROB` 등)은 이 값을 보고 다시 볼 것.")

    L.append(f"\n## 6. 초/음소 (`MIN_SEC_PER_PHONEME` {s.MIN_SEC_PER_PHONEME} · `MAX_SEC_PER_PHONEME` "
             f"{s.MAX_SEC_PER_PHONEME})\n")
    L.append(f"- {_dist(r['spp'])}")
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> None:
    import tempfile

    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default=None, help="mock|public|custom (기본: MODEL_BACKEND)")
    ap.add_argument("--samples", default=None, help="samples.json 이 있는 폴더 (기본: data/samples/generated)")
    ap.add_argument("--out", default="configs/thresholds_report.md")
    args = ap.parse_args(argv)
    backend = args.backend or get_settings().MODEL_BACKEND
    samples_dir = _resolve(args.samples or "data/samples/generated")
    if not (samples_dir / "samples.json").exists():
        raise SystemExit(f"{samples_dir / 'samples.json'} 이 없습니다. python -m scripts.make_samples_sapi 로 만들거나 "
                         "녹음 파일과 samples.json([{\"file\": ..., \"text\": ...}])을 준비하세요.")
    with tempfile.TemporaryDirectory() as work:
        text = report(run(backend, samples_dir, Path(work)))
    out = _resolve(args.out)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"→ {out}")


if __name__ == "__main__":
    main()
