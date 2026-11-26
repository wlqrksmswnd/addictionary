"""Colab 세션 복구용: Drive 의 AI Hub tar → /content/data/aihub/{VL,VS} (멱등, 끝난 단계는 건너뜀). 표준 라이브러리만 사용.

    python scripts/prepare_aihub.py [--drive-dir /content/drive/MyDrive/aihub]

단계 (tar 마다, 끝나면 <raw>/.markers/ 에 표시 파일)
1. 복사: <drive-dir>/VS_PRN_en_NA_NA.tar, VL_PRN_en_NA_NA.tar → /content/data/aihub/raw (크기 같으면 건너뜀)
2. tar 풀기 → raw/<tar 이름>/
3. *.zip.partN 조각 합치기: N 은 바이트 오프셋 → **숫자 크기순** (문자열 정렬 금지). 0 부터 시작하고
   각 조각이 이전 조각 끝(오프셋 + 크기)에 정확히 이어지는지 검사. 조각 없는 *.zip 은 그대로
4. zip 해제 → /content/data/aihub/VL (라벨 JSON), /content/data/aihub/VS (음성 wav)
5. JSON 수와 wav 수를 세어 비교 (우리 데이터의 정상 값: 둘 다 11,450)
"""

from __future__ import annotations

import argparse
import re
import shutil
import tarfile
import zipfile
from pathlib import Path

DRIVE_DIR = Path("/content/drive/MyDrive/aihub")
OUT = Path("/content/data/aihub")
TARS = {"VL": "VL_PRN_en_NA_NA.tar", "VS": "VS_PRN_en_NA_NA.tar"}
EXPECTED = 11_450
_PART = re.compile(r"^(?P<base>.+\.zip)\.part(?P<off>\d+)$")


class PartError(RuntimeError):
    pass


def group_parts(files: list[Path]) -> dict[str, list[tuple[int, Path]]]:
    """{zip 이름: [(오프셋, 조각 경로), ...] 오프셋 숫자순}."""
    groups: dict[str, list[tuple[int, Path]]] = {}
    for f in files:
        m = _PART.match(f.name)
        if m:
            groups.setdefault(m.group("base"), []).append((int(m.group("off")), f))
    for parts in groups.values():
        parts.sort(key=lambda x: x[0])
    return groups


def check_contiguous(base: str, parts: list[tuple[int, Path]]) -> int:
    """오프셋 0 부터 빈틈·겹침 없이 이어지는지 확인 → 전체 크기."""
    expect = 0
    for off, p in parts:
        if off != expect:
            what = "빠진 조각" if off > expect else "겹치는 조각"
            raise PartError(f"{base}: {what} — {p.name} 의 오프셋 {off:,} 인데 {expect:,} 이어야 합니다.")
        expect = off + p.stat().st_size
    return expect


def merge_parts(base: str, parts: list[tuple[int, Path]], out: Path) -> Path:
    total = check_contiguous(base, parts)
    tmp = out.with_name(out.name + ".tmp")
    with tmp.open("wb") as w:
        for _, p in parts:
            with p.open("rb") as r:
                shutil.copyfileobj(r, w, 16 << 20)
    if tmp.stat().st_size != total:
        raise PartError(f"{base}: 합친 크기 {tmp.stat().st_size:,} != {total:,}")
    tmp.replace(out)
    return out


def _member_name(info: zipfile.ZipInfo) -> str:
    """UTF-8 표시가 없는 zip 의 한글 이름(cp949)을 복원."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("cp949")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return info.filename


def unzip(zip_path: Path, dest: Path) -> int:
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    n = 0
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            info.filename = _member_name(info)
            target = (dest / info.filename).resolve()
            if not target.is_relative_to(root):
                raise PartError(f"{zip_path.name}: 폴더 밖을 가리키는 항목 {info.filename!r}")
            z.extract(info, dest)
            n += 1
    return n


class Steps:
    def __init__(self, raw: Path) -> None:
        self.dir = raw / ".markers"
        self.dir.mkdir(parents=True, exist_ok=True)

    def done(self, key: str) -> bool:
        return (self.dir / key).is_file()

    def mark(self, key: str) -> None:
        (self.dir / key).write_text("ok")


def copy_if_needed(src: Path, dst: Path) -> bool:
    if dst.is_file() and dst.stat().st_size == src.stat().st_size:
        return False
    tmp = dst.with_name(dst.name + ".tmp")
    shutil.copyfile(src, tmp)
    tmp.replace(dst)
    return True


def prepare(drive_dir: Path = DRIVE_DIR, out: Path = OUT, expected: int | None = EXPECTED,
            keep_intermediate: bool = True) -> dict[str, int]:
    raw = out / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    steps = Steps(raw)
    for kind, tar_name in TARS.items():
        tag = tar_name.removesuffix(".tar")
        src, local, unpacked = drive_dir / tar_name, raw / tar_name, raw / tag
        if steps.done(f"{tag}.unzipped"):
            print(f"[{kind}] 이미 준비됨 → 건너뜀")
            continue
        if not steps.done(f"{tag}.untarred"):
            if not src.is_file() and not local.is_file():
                raise SystemExit(f"[{kind}] {src} 가 없습니다 (Drive 마운트·--drive-dir 확인).")
            if src.is_file():
                print(f"[{kind}] 복사 {src} → {local}" if copy_if_needed(src, local) else f"[{kind}] 복사본 있음")
            print(f"[{kind}] tar 풀기 → {unpacked}", flush=True)
            unpacked.mkdir(exist_ok=True)
            with tarfile.open(local) as t:
                t.extractall(unpacked, filter="data")
            steps.mark(f"{tag}.untarred")
        files = [p for p in unpacked.rglob("*") if p.is_file()]
        zips = [p for p in files if p.suffix == ".zip"]
        merged_dir = raw / f"{tag}_merged"
        merged_dir.mkdir(exist_ok=True)
        for base, parts in sorted(group_parts(files).items()):
            target = merged_dir / base
            key = f"{tag}.merged.{base}"
            if not steps.done(key):
                print(f"[{kind}] 조각 {len(parts)}개 합치기 (오프셋순) → {target.name}", flush=True)
                merge_parts(base, parts, target)
                steps.mark(key)
            zips.append(target)
        if not zips:
            raise SystemExit(f"[{kind}] {unpacked} 에 .zip / .zip.partN 이 없습니다.")
        dest = out / kind
        for z in sorted(zips):
            key = f"{tag}.unzip.{z.name}"
            if steps.done(key):
                continue
            print(f"[{kind}] 해제 {z.name} → {dest}", flush=True)
            n = unzip(z, dest)
            print(f"[{kind}]   항목 {n:,}개")
            steps.mark(key)
        steps.mark(f"{tag}.unzipped")
        if not keep_intermediate:
            shutil.rmtree(unpacked, ignore_errors=True)
            shutil.rmtree(merged_dir, ignore_errors=True)
            local.unlink(missing_ok=True)
    n_json = sum(1 for _ in (out / "VL").rglob("*.json"))
    n_wav = sum(1 for _ in (out / "VS").rglob("*.wav"))
    print(f"\nJSON(VL) {n_json:,}개 · wav(VS) {n_wav:,}개 → {'같음' if n_json == n_wav else '**다름**'}")
    if expected is not None:
        ok = n_json == n_wav == expected
        print(f"정상 값 {expected:,} 와 {'일치' if ok else '**불일치** — 복사·조각·압축 해제를 확인하세요'}")
    return {"json": n_json, "wav": n_wav}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--drive-dir", type=Path, default=DRIVE_DIR)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--expected", type=int, default=EXPECTED, help="정상 파일 수 (0 이면 비교 안 함)")
    ap.add_argument("--cleanup", action="store_true", help="끝나면 raw 의 tar·조각·합친 zip 삭제 (디스크 절약)")
    a = ap.parse_args(argv)
    prepare(a.drive_dir, a.out, a.expected or None, keep_intermediate=not a.cleanup)


if __name__ == "__main__":
    main()
