"""scripts/ 의 Colab 복구·정리 스크립트: 상태 판정, 조각 합치기(오프셋 숫자순), 멱등성, 결과 요약."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import random
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


libri = _load("prepare_librispeech")
aihub = _load("prepare_aihub")
summ = _load("summarize_run")


# ---------------- prepare_librispeech ----------------

def _fake_libri_tar(path: Path, split: str, n: int = 2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as t:
        for i in range(n):
            data = b"fLaC" + bytes(16)
            info = tarfile.TarInfo(f"LibriSpeech/{split}/19/198/19-198-{i:04d}.flac")
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))


def test_libri_status_and_command(tmp_path):
    dl, root, s = tmp_path / "dl", tmp_path / "data", "dev-clean"
    dl.mkdir()
    assert libri.status(dl, root, s) == "missing"
    arc = libri.archive(dl, s)
    arc.write_bytes(b"partial")
    (dl / f"{s}.tar.gz.aria2").write_bytes(b"ctl")
    assert libri.status(dl, root, s) == "stalled"  # .aria2 남음 + aria2c 없음 → start 로 이어받기
    (dl / f"{s}.pid").write_text(str(os.getpid()))  # 살아 있는 프로세스
    assert libri.status(dl, root, s) == "downloading"
    (dl / f"{s}.pid").unlink()
    (dl / f"{s}.tar.gz.aria2").unlink()
    assert libri.status(dl, root, s) == "downloaded"
    libri.done_marker(root, s).parent.mkdir(parents=True)
    libri.done_marker(root, s).write_text("ok")
    assert libri.status(dl, root, s) == "extracted"
    cmd = libri.aria2_cmd(s, dl)
    assert cmd[0] == "aria2c" and "-c" in cmd and "-x16" in cmd and "-s16" in cmd
    assert cmd[-1].endswith("/12/dev-clean.tar.gz")


def test_libri_finish_idempotent(tmp_path, capsys):
    dl, root = tmp_path / "dl", tmp_path / "data"
    splits = ("dev-clean", "test-clean")
    for s in splits:
        _fake_libri_tar(libri.archive(dl, s), s)
    libri.start(dl, root, splits, 16)  # 이미 다 받음 → aria2c 없이도 건너뛰기만
    assert "건너뜀" in capsys.readouterr().out
    assert libri.finish(dl, root, splits, poll=0) == {"dev-clean": 2, "test-clean": 2}
    for s in splits:
        libri.archive(dl, s).unlink()  # 압축 파일이 없어도 이미 풀린 것은 건너뜀
    assert libri.finish(dl, root, splits, poll=0) == {"dev-clean": 2, "test-clean": 2}
    assert "이미 풀려 있음" in capsys.readouterr().out


def test_libri_finish_refuses_stalled(tmp_path):
    dl, root = tmp_path / "dl", tmp_path / "data"
    dl.mkdir()
    (dl / "dev-clean.tar.gz.aria2").write_bytes(b"ctl")
    with pytest.raises(SystemExit):
        libri.finish(dl, root, ("dev-clean",), poll=0)


# ---------------- prepare_aihub ----------------

def _split(data: bytes, sizes: list[int], out_dir: Path, base: str) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths, off = [], 0
    for size in [*sizes, len(data) - sum(sizes)]:
        p = out_dir / f"{base}.part{off}"
        p.write_bytes(data[off:off + size])
        paths.append(p)
        off += size
    return paths


def test_parts_sorted_by_numeric_offset(tmp_path):
    data = bytes(random.Random(0).randrange(256) for _ in range(300))
    paths = _split(data, [50, 50], tmp_path / "p", "x.zip")  # part0, part50, part100
    assert sorted(p.name for p in paths) == ["x.zip.part0", "x.zip.part100", "x.zip.part50"]  # 문자열 정렬은 틀림
    random.Random(1).shuffle(paths)
    groups = aihub.group_parts(paths)
    assert [off for off, _ in groups["x.zip"]] == [0, 50, 100]
    out = aihub.merge_parts("x.zip", groups["x.zip"], tmp_path / "x.zip")
    assert out.read_bytes() == data


def test_parts_gap_or_overlap_rejected(tmp_path):
    data = bytes(range(200))
    paths = _split(data, [50, 50], tmp_path / "gap", "y.zip")
    paths[1].unlink()  # part50 빠짐
    with pytest.raises(aihub.PartError, match="빠진 조각"):
        aihub.merge_parts("y.zip", aihub.group_parts(paths[::2])["y.zip"], tmp_path / "y.zip")
    d = tmp_path / "overlap"
    d.mkdir()
    (d / "z.zip.part0").write_bytes(data[:60])
    (d / "z.zip.part50").write_bytes(data[50:])
    with pytest.raises(aihub.PartError, match="겹치는 조각"):
        aihub.merge_parts("z.zip", aihub.group_parts(list(d.iterdir()))["z.zip"], tmp_path / "z.zip")


def _zip_bytes(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def _tar(path: Path, members: dict[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w") as t:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))


def test_prepare_aihub_end_to_end_and_idempotent(tmp_path, capsys):
    drive, out = tmp_path / "drive", tmp_path / "aihub"
    n = 3
    vl = _zip_bytes({f"labels/sub/u{i}.json": json.dumps({"fileNm": f"u{i}"}).encode() for i in range(n)})
    vs = _zip_bytes({f"audio/sub/u{i}.wav": b"RIFF" + bytes(80) for i in range(n)})
    assert len(vs) > 150
    _tar(drive / aihub.TARS["VL"], {"VL_PRN_en_NA_NA/TL_labels.zip": vl})
    # VS: 조각 3개, 오프셋 0 / 50 / 100 → 문자열 정렬이면 0, 100, 50 순서로 깨진다
    _tar(drive / aihub.TARS["VS"], {f"VS_PRN_en_NA_NA/TS_audio.zip.part{off}": vs[off:end]
                                    for off, end in ((100, len(vs)), (0, 50), (50, 100))})
    assert aihub.prepare(drive, out, expected=n) == {"json": n, "wav": n}
    text = capsys.readouterr().out
    assert "같음" in text and "일치" in text and "오프셋순" in text
    assert aihub.prepare(drive, out, expected=n) == {"json": n, "wav": n}  # 두 번째: 전부 건너뜀
    assert capsys.readouterr().out.count("이미 준비됨") == 2


# ---------------- summarize_run ----------------

def test_summarize_run(tmp_path):
    run = tmp_path / "stage1_librispeech"
    (run / "reports").mkdir(parents=True)
    log = [
        {"type": "train", "step": 1000, "epoch": 1, "loss": 1.2, "lr": 9e-5, "grad_norm": 2.0, "sec_per_step": 1.5},
        {"type": "eval", "step": 1000, "final": False, "librispeech_dev_clean": {"per": 0.21, "loss": 0.8,
                                                                                 "n_utts": 600}},
        {"type": "resume", "step": 2500, "checkpoint": "x", "old_lr": 6.48e-5, "lr": 4.17e-5, "max_steps": 4000,
         "warmup": 400},
        {"type": "train", "step": 4000, "epoch": 4, "loss": 0.31, "lr": 0.0, "grad_norm": 1.1, "sec_per_step": 1.4},
    ]
    (run / "train_log.jsonl").write_text("\n".join(json.dumps(r) for r in log) + '\n{"type": "tra',
                                         encoding="utf-8")  # 잘린 마지막 줄
    (run / "reports" / "step_00002000_librispeech_dev_clean.json").write_text(
        json.dumps({"per": 0.15, "loss": 0.5, "n_utts": 600, "step": 2000}), encoding="utf-8")
    (run / "reports" / "final_librispeech_dev_clean.json").write_text(
        json.dumps({"per": 0.12, "loss": 0.4, "n_utts": 2703, "step": 4000}), encoding="utf-8")
    (run / "reports" / "final_librispeech_test_clean.json").write_text(
        json.dumps({"per": 0.13, "loss": 0.4, "n_utts": 2620, "step": 4000}), encoding="utf-8")
    (run / "config.yaml").write_text(
        "run_name: stage1_librispeech\ntrain:\n  max_steps: 4000\n  lr: 1.0e-4\n  batch_size: 8\n"
        "  best_metric_set: librispeech_dev_clean\ndata:\n  train:\n    sources:\n"
        "    - adapter: librispeech\n      ratio: 1.0\n      args: {split: train-clean-100, max_hours: 30}\n",
        encoding="utf-8")
    text = summ.main([str(run)])
    assert (run / "results_summary.md").read_text(encoding="utf-8") == text
    assert "| 1000 | 0.2100 (600문장) | - |" in text
    assert "| 2000 | 0.1500 (600문장) | - |" in text
    assert "| 4000 (final, 전체) | **0.1200** (2703문장) | 0.1300 (2620문장) |" in text
    assert "| 4000 | 4 | 0.31 | 0 | 1.1 | 1.4 |" in text
    assert "| 2500 | 4000 | 400 |" in text
    assert "| `train.max_steps` | 4000 |" in text and "max_hours=30" in text
