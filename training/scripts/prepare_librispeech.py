"""Colab 세션 복구용: LibriSpeech 받기 (멱등 — 여러 번 실행해도 안전, 끝난 단계는 건너뜀). 표준 라이브러리만 사용.

    python scripts/prepare_librispeech.py start    # aria2c(16연결, -c 이어받기)로 백그라운드 다운로드 시작 후 바로 종료
    python scripts/prepare_librispeech.py finish   # 다운로드 완료(.aria2 소멸)까지 기다렸다가 /content/data 에 풀고 확인

- 받는 곳: /content/data/librispeech/<split>.tar.gz (+ <split>.log, <split>.pid)
- 푸는 곳: /content/data/LibriSpeech/<split>/ (다 풀리면 /content/data/LibriSpeech/.<split>.done 표시 파일)
- aria2c 가 없으면: !apt-get -qq install -y aria2
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

URL = "https://www.openslr.org/resources/12/{split}.tar.gz"
SPLITS = ("train-clean-100", "dev-clean", "test-clean")
DL_DIR = Path("/content/data/librispeech")
DATA_ROOT = Path("/content/data")


def archive(dl_dir: Path, split: str) -> Path:
    return dl_dir / f"{split}.tar.gz"


def done_marker(data_root: Path, split: str) -> Path:
    return data_root / "LibriSpeech" / f".{split}.done"


def pid_alive(pid_file: Path) -> bool:
    try:
        pid = int(pid_file.read_text().strip())
    except (OSError, ValueError):
        return False
    try:
        os.kill(pid, 0)
    except (OSError, SystemError):
        return False
    if sys.platform.startswith("linux"):  # 좀비(끝났지만 회수 안 됨)는 죽은 것으로
        try:
            return Path(f"/proc/{pid}/stat").read_text().split()[2] != "Z"
        except OSError:
            return False
    return True


def status(dl_dir: Path, data_root: Path, split: str) -> str:
    """extracted | downloaded | downloading | stalled | missing"""
    if done_marker(data_root, split).is_file():
        return "extracted"
    arc = archive(dl_dir, split)
    ctrl = arc.with_name(arc.name + ".aria2")
    running = pid_alive(dl_dir / f"{split}.pid")
    if arc.is_file() and not ctrl.exists() and not running:
        return "downloaded"
    if running:
        return "downloading"
    if arc.exists() or ctrl.exists():
        return "stalled"  # .aria2 가 남았는데 aria2c 가 없음 → start 로 이어받기
    return "missing"


def aria2_cmd(split: str, dl_dir: Path, connections: int = 16) -> list[str]:
    return ["aria2c", "-c", f"-x{connections}", f"-s{connections}", "-k1M", "--file-allocation=none",
            "--summary-interval=30", "--console-log-level=notice", "--auto-file-renaming=false",
            "-d", str(dl_dir), "-o", archive(dl_dir, split).name, URL.format(split=split)]


def start(dl_dir: Path, data_root: Path, splits: tuple[str, ...], connections: int) -> None:
    dl_dir.mkdir(parents=True, exist_ok=True)
    launched = []
    for split in splits:
        st = status(dl_dir, data_root, split)
        if st in ("extracted", "downloaded", "downloading"):
            print(f"[{split}] {st} → 건너뜀")
            continue
        if shutil.which("aria2c") is None:
            raise SystemExit("aria2c 가 없습니다. 먼저 실행: !apt-get -qq install -y aria2")
        log = dl_dir / f"{split}.log"
        with log.open("ab") as f:
            proc = subprocess.Popen(aria2_cmd(split, dl_dir, connections), stdout=f, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, start_new_session=True)
        (dl_dir / f"{split}.pid").write_text(str(proc.pid))
        launched.append(split)
        print(f"[{split}] 다운로드 시작 (pid {proc.pid}, {'이어받기' if st == 'stalled' else '새로'}) → 로그 {log}")
    print("\n진행률 확인:")
    print(f"  !tail -n 2 {dl_dir}/*.log")
    print(f"  !ls -lh {dl_dir}")
    print("  !python scripts/prepare_librispeech.py status")
    print("다 받으면(또는 기다리게 하려면): !python scripts/prepare_librispeech.py finish")


def extract(arc: Path, data_root: Path) -> None:
    data_root.mkdir(parents=True, exist_ok=True)
    if shutil.which("tar"):
        subprocess.run(["tar", "-xzf", str(arc), "-C", str(data_root)], check=True)
    else:
        with tarfile.open(arc) as t:
            t.extractall(data_root, filter="data")


def finish(dl_dir: Path, data_root: Path, splits: tuple[str, ...], poll: float = 15.0, timeout: float | None = None,
           delete_archives: bool = False) -> dict[str, int]:
    t0 = time.time()
    for split in splits:
        while True:
            st = status(dl_dir, data_root, split)
            if st in ("extracted", "downloaded"):
                break
            if st in ("missing", "stalled"):
                raise SystemExit(f"[{split}] {st}: 받는 중이 아닙니다. 먼저(또는 다시) "
                                 "!python scripts/prepare_librispeech.py start")
            if timeout is not None and time.time() - t0 > timeout:
                raise SystemExit(f"[{split}] {timeout:.0f}초 동안 다운로드가 끝나지 않았습니다.")
            size = archive(dl_dir, split).stat().st_size if archive(dl_dir, split).exists() else 0
            print(f"[{split}] 받는 중... {size / 1e9:.2f} GB", flush=True)
            time.sleep(poll)
        if st == "extracted":
            print(f"[{split}] 이미 풀려 있음 → 건너뜀")
            continue
        print(f"[{split}] 압축 해제 중 → {data_root / 'LibriSpeech' / split}", flush=True)
        extract(archive(dl_dir, split), data_root)
        if not (data_root / "LibriSpeech" / split).is_dir():
            raise SystemExit(f"[{split}] 풀었는데 {data_root / 'LibriSpeech' / split} 가 없습니다. 압축 파일을 확인하세요.")
        done_marker(data_root, split).write_text("ok")
        if delete_archives:
            archive(dl_dir, split).unlink()
    counts = {}
    for split in splits:
        d = data_root / "LibriSpeech" / split
        if not d.is_dir():
            raise SystemExit(f"없음: {d}")
        counts[split] = sum(1 for _ in d.rglob("*.flac"))
        print(f"OK {d} — flac {counts[split]:,}개")
    return counts


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["start", "finish", "status"])
    ap.add_argument("--dl-dir", type=Path, default=DL_DIR)
    ap.add_argument("--data-root", type=Path, default=DATA_ROOT)
    ap.add_argument("--splits", default=",".join(SPLITS))
    ap.add_argument("--connections", type=int, default=16)
    ap.add_argument("--poll", type=float, default=15.0)
    ap.add_argument("--timeout", type=float, default=None, help="finish 대기 상한(초)")
    ap.add_argument("--delete-archives", action="store_true", help="풀고 나서 tar.gz 삭제 (디스크 절약)")
    a = ap.parse_args(argv)
    splits = tuple(s for s in a.splits.split(",") if s)
    if a.command == "start":
        start(a.dl_dir, a.data_root, splits, a.connections)
    elif a.command == "status":
        for s in splits:
            print(f"[{s}] {status(a.dl_dir, a.data_root, s)}")
    else:
        finish(a.dl_dir, a.data_root, splits, a.poll, a.timeout, a.delete_archives)


if __name__ == "__main__":
    main()
