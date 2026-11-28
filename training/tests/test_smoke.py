"""스모크 테스트: 가짜 음성/라벨 + 아주 작은 wav2vec2 로 CPU 에서 몇 스텝.

손실 계산 → 체크포인트 저장(최신 3개 유지) → 중단 후 resume(끊김 없이 돈 결과와 가중치 일치) → 평가 리포트 →
TorchScript 내보내기 → 백엔드 출력 규약 검사까지 확인한다. 네트워크·GPU·실데이터 불필요.

실행 (training/ 에서): python -m pytest tests -q
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
import torch
from aihub_fake import make_dataset

from phoneme_training import checkpoint as ckpt_mod
from phoneme_training import train as train_mod
from phoneme_training.data.base import Sample
from phoneme_training.data.mixing import (Mixture, SplitLeakError, TrainSource, build_train_sources,
                                          length_grouped_batches)
from phoneme_training.export import export
from phoneme_training.g2p import Phonemizer
from phoneme_training.metrics import PerAccumulator
from phoneme_training.verify_export import verify
from phoneme_training.vocab import REPO_ROOT, Vocab

LEXICON = {"the": "DH AH0", "cat": "K AE1 T", "sat": "S AE1 T", "on": "AA1 N", "mat": "M AE1 T",
           "big": "B IH1 G", "dog": "D AO1 G", "ran": "R AE1 N", "she": "SH IY1", "sees": "S IY1 Z"}
WORDS = list(LEXICON)


def _tone(path: Path, sec: float, rng: random.Random) -> None:
    t = np.arange(int(sec * 16000)) / 16000
    wav = 0.3 * np.sin(2 * np.pi * rng.uniform(150, 400) * t) + 0.02 * np.random.default_rng(rng.randint(0, 9999)) \
        .standard_normal(t.size)
    sf.write(str(path), wav.astype(np.float32), 16000)


def _fake_librispeech(root: Path, split: str, n: int, seed: int) -> None:
    rng = random.Random(seed)
    for spk in (100 + seed, 200 + seed):
        d = root / "LibriSpeech" / split / str(spk) / "1"
        d.mkdir(parents=True)
        lines = []
        for u in range(n):
            uid = f"{spk}-1-{u:04d}"
            _tone(d / f"{uid}.flac", rng.uniform(1.1, 2.4), rng)
            lines.append(f"{uid} " + " ".join(rng.choice(WORDS) for _ in range(rng.randint(2, 4))).upper())
        (d / f"{spk}-1.trans.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture(scope="module")
def data_root(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("data")
    _fake_librispeech(root, "train-clean-100", 6, 1)
    _fake_librispeech(root, "dev-clean", 2, 2)
    make_dataset(root / "aihub", n_speakers=10, per_speaker=2)
    (root / "lexicon.json").write_text(json.dumps(LEXICON), encoding="utf-8")
    return root


def _aihub_args(data_root: Path) -> dict:
    return {"label_root": str(data_root / "aihub" / "VL"), "audio_root": str(data_root / "aihub" / "VS")}


def _cfg(data_root: Path, out: Path, max_steps: int) -> dict:
    ls = str(data_root / "LibriSpeech")
    return {
        "run_name": "smoke",
        "paths": {"data_root": str(data_root), "output_root": str(out), "cache_dir": str(out / "cache"),
                  "contract": None},
        "g2p": {"use_cmudict": False, "oov": "error", "extra_lexicon": str(data_root / "lexicon.json")},
        "model": {"tiny": True, "mask_time_prob": 0.05, "mask_time_length": 5, "layerdrop": 0.0},
        "data": {
            "train": {"min_duration": 1.0, "max_duration": 16.0, "epoch_size": 12, "sources": [
                {"adapter": "librispeech", "ratio": 3, "args": {"split": "train-clean-100", "root": ls}},
                {"adapter": "aihub", "ratio": 1, "args": {"split": "train", **_aihub_args(data_root)}},
            ]},
            "eval": [
                {"name": "librispeech_dev_clean", "adapter": "librispeech",
                 "args": {"split": "dev-clean", "root": ls}, "periodic_max_samples": 3},
                {"name": "aihub_valid", "adapter": "aihub", "args": {"split": "valid", **_aihub_args(data_root)}},
                {"name": "aihub_missing", "adapter": "aihub", "optional": True,  # 폴더 없음 → 건너뜀
                 "args": {"split": "test", "label_root": str(data_root / "nope"), "audio_root": str(data_root)}},
            ],
        },
        "train": {"seed": 1, "device": "cpu", "fp16": True, "batch_size": 2, "grad_accum": 2,
                  "max_batch_seconds": 10, "num_workers": 0, "lr": 5.0e-4, "warmup_ratio": 0.2,
                  "max_steps": max_steps, "log_every": 1, "eval_every": 2, "save_every": 1, "keep_last": 3,
                  "eval_batch_size": 4, "best_metric_set": "librispeech_dev_clean"},
        "init_from": None,
    }


def test_vocab_matches_contract_and_backend():
    v = Vocab.from_contract()
    assert len(v) == 40 and v.phonemes[0] == "<blank>" and v.phonemes[1] == "AA" and v.phonemes[39] == "ZH"
    const = REPO_ROOT / "backend" / "app" / "core" / "constants.py"
    if const.is_file():  # 백엔드 상수와도 같은지 (파일만 읽는다)
        ns: dict = {}
        exec(compile(const.read_text(encoding="utf-8"), str(const), "exec"), ns)
        assert tuple(ns["PHONEMES"]) == v.phonemes


def test_g2p_strips_stress(data_root):
    p = Phonemizer(Vocab.from_contract().arpabet, use_cmudict=False, oov="error",
                   extra_lexicon=data_root / "lexicon.json")
    assert p.sentence("THE CAT, sat!") == ["DH", "AH", "K", "AE", "T", "S", "AE", "T"]


def test_mixture_ratio_and_length_batches():
    a = [Sample(f"a{i}", ("AA",), 1.0 + i * 0.1, f"a{i}") for i in range(10)]
    b = [Sample(f"b{i}", ("AA",), 2.0, f"b{i}") for i in range(3)]
    m = Mixture([TrainSource("a", a, 3), TrainSource("b", b, 1)], epoch_size=8, seed=0)
    idx = m.epoch_indices(0)
    assert sum(i < 10 for i in idx) == 6 and sum(i >= 10 for i in idx) == 2
    assert idx == m.epoch_indices(0) and idx != m.epoch_indices(1)  # 에폭별 결정적
    durs = [s.duration for s in m.samples]
    batches = length_grouped_batches(idx, durs, batch_size=4, max_batch_seconds=5.0)
    assert sorted(i for bt in batches for i in bt) == sorted(idx)
    assert all(max(durs[i] for i in bt) * len(bt) <= 5.0 or len(bt) == 1 for bt in batches)


def test_validation_split_never_trains(data_root):
    common = {"phonemizer": Phonemizer(Vocab.from_contract().arpabet, use_cmudict=False,
                                       extra_lexicon=data_root / "lexicon.json").sentence}
    with pytest.raises(SplitLeakError):
        build_train_sources([{"adapter": "aihub", "args": {"split": "valid", **_aihub_args(data_root)}}], common)
    with pytest.raises(SplitLeakError):
        build_train_sources([{"adapter": "librispeech", "args": {"split": "dev-clean",
                                                                 "root": str(data_root / "LibriSpeech")}}], common)


def test_per_metrics():
    acc = PerAccumulator()
    acc.add(["K", "AE", "T"], ["K", "EH", "T", "S"])
    r = acc.report()
    assert r["substitutions"] == 1 and r["insertions"] == 1 and r["deletions"] == 0
    assert math.isclose(r["per"], 2 / 3, abs_tol=1e-3)
    assert r["top_confusions"][0]["count"] == 1


def test_train_resume_export(data_root, tmp_path, monkeypatch):
    # A: 끊김 없이 6스텝
    res_a = train_mod.train(_cfg(data_root, tmp_path / "a", 6), resume="none")
    run_a = Path(res_a["run_dir"])
    assert res_a["step"] == 6 and math.isfinite(res_a["last_train"]["loss"])
    kept = [p.name for _, p in ckpt_mod.list_checkpoints(run_a / "checkpoints")]
    assert kept == ["step_00000004.pt", "step_00000005.pt", "step_00000006.pt"]  # 최신 3개만
    assert (run_a / "final" / "model.pt").is_file() and (run_a / "best" / "model.pt").is_file()
    rep = json.loads((run_a / "reports" / "final_librispeech_dev_clean.json").read_text(encoding="utf-8"))
    assert 0 <= rep["per"] and "top_confusions" in rep and "per_phoneme" in rep
    assert (run_a / "reports" / "final_aihub_valid.json").is_file()
    assert not list((run_a / "reports").glob("*aihub_missing*"))  # optional + 폴더 없음 → 건너뜀

    # B: 3스텝 저장 직후 '세션 끊김' → resume auto 로 6스텝까지
    real_save = ckpt_mod.save_training_state

    def crash_after_3(ckpt_dir, step, state, keep_last=3):
        path = real_save(ckpt_dir, step, state, keep_last)
        if step == 3:
            raise KeyboardInterrupt("simulated disconnect")
        return path

    monkeypatch.setattr(train_mod, "save_training_state", crash_after_3)
    with pytest.raises(KeyboardInterrupt):
        train_mod.train(_cfg(data_root, tmp_path / "b", 6), resume="none")
    monkeypatch.setattr(train_mod, "save_training_state", real_save)
    res_b = train_mod.train(_cfg(data_root, tmp_path / "b", 6), resume="auto")
    run_b = Path(res_b["run_dir"])
    assert res_b["step"] == 6
    assert "resume:" in (run_b / "train.log").read_text(encoding="utf-8")
    sa = torch.load(run_a / "final" / "model.pt", weights_only=False)["state_dict"]
    sb = torch.load(run_b / "final" / "model.pt", weights_only=False)["state_dict"]
    for k in sa:
        assert torch.allclose(sa[k].float(), sb[k].float(), atol=1e-5), f"resume 후 가중치가 다름: {k}"

    # 2단계처럼 init_from 으로 가중치만 이어받기
    cfg_c = _cfg(data_root, tmp_path / "c", 2)
    cfg_c["init_from"] = str(run_a / "final" / "model.pt")
    assert train_mod.train(cfg_c, resume="auto")["step"] == 2

    # 내보내기 + 규약 검사 (eager 대조 포함)
    model_path = export(run_a / "final" / "model.pt", tmp_path / "export")
    report = verify(model_path, reference_checkpoint=run_a / "final" / "model.pt")
    failed = [c for c in report["checks"] if not c["ok"]]
    assert report["ok"], failed
    assert (tmp_path / "export" / "vocab.json").is_file() and (tmp_path / "export" / "export_info.json").is_file()


def test_resume_with_smaller_max_steps(data_root, tmp_path, monkeypatch):
    """max_steps 10 으로 학습 → step 4 에서 끊김 → max_steps 7 로 resume (Colab 에서 6000 → 4000 으로 줄인 상황)."""
    lr = 5.0e-4
    real_save = ckpt_mod.save_training_state

    def crash_after_4(ckpt_dir, step, state, keep_last=3):
        path = real_save(ckpt_dir, step, state, keep_last)
        if step == 4:
            raise KeyboardInterrupt("simulated disconnect")
        return path

    monkeypatch.setattr(train_mod, "save_training_state", crash_after_4)
    with pytest.raises(KeyboardInterrupt):
        train_mod.train(_cfg(data_root, tmp_path, 10), resume="none")  # warmup round(10*0.2)=2
    monkeypatch.setattr(train_mod, "save_training_state", real_save)

    res = train_mod.train(_cfg(data_root, tmp_path, 7), resume="auto")  # warmup round(7*0.2)=1
    run = Path(res["run_dir"])
    assert res["step"] == 7
    recs = [json.loads(x) for x in (run / "train_log.jsonl").read_text(encoding="utf-8").splitlines()]
    resume = next(r for r in recs if r["type"] == "resume")
    # resume 직후 학습률 = 새 일정 f(4) = (7-4)/(7-1), 이전 일정이면 (10-4)/(10-2)
    assert resume["step"] == 4 and resume["max_steps"] == 7 and resume["warmup"] == 1
    assert math.isclose(resume["old_lr"], lr * 6 / 8, rel_tol=1e-6)
    assert math.isclose(resume["lr"], lr * 3 / 6, rel_tol=1e-6)
    after = {r["step"]: r["lr"] for r in recs[recs.index(resume):] if r["type"] == "train"}
    assert sorted(after) == [5, 6, 7]
    for s, v in after.items():  # 기록되는 lr = 그 스텝 업데이트 뒤의 값 = lr × (7 - s) / 6
        assert math.isclose(v, lr * (7 - s) / 6, rel_tol=1e-6, abs_tol=1e-12)
    final = torch.load(run / "final" / "model.pt", weights_only=False)
    assert final["step"] == 7 and final["train_config"]["train"]["max_steps"] == 7
    assert ckpt_mod.latest_checkpoint(run / "checkpoints").name == "step_00000007.pt"

    # 체크포인트가 이미 새 max_steps 이상이면: 에러 없이 학습은 건너뛰고 최종 평가·저장만
    res2 = train_mod.train(_cfg(data_root, tmp_path, 5), resume="auto")
    assert res2["step"] == 7 and (run / "final" / "model.pt").is_file()

    # 실제 학습 로그 형식으로 결과 요약 스크립트 확인
    import importlib.util
    spec = importlib.util.spec_from_file_location("summarize_run", Path(__file__).parents[1] / "scripts" / "summarize_run.py")
    summ = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(summ)
    text = summ.summarize(run)
    assert "(final, 전체)" in text and "| 4 | 7 | 1 |" in text and "| `train.max_steps` | 5 |" in text
