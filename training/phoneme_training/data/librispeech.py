"""LibriSpeech 어댑터. 문장 전사를 CMUdict + g2p_en 으로 음소열(강세 제거)로 바꾼다.

폴더 구조 (OpenSLR 압축을 /content/data 에 풀면 이렇게 된다):
    <root>/<split>/<speaker>/<chapter>/<speaker>-<chapter>.trans.txt
    <root>/<split>/<speaker>/<chapter>/<speaker>-<chapter>-<utt>.flac
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .audio import audio_duration
from .base import DatasetAdapter, Sample, register

logger = logging.getLogger(__name__)

SPLITS = ("train-clean-100", "train-clean-360", "train-other-500",
          "dev-clean", "dev-other", "test-clean", "test-other")


@register("librispeech")
class LibriSpeechAdapter(DatasetAdapter):
    def __init__(self, split: str, root: str = "/content/data/LibriSpeech", num_workers: int = 16, **kwargs) -> None:
        if split not in SPLITS:
            raise ValueError(f"LibriSpeech split 은 {SPLITS} 중 하나: {split!r}")
        super().__init__(split, **kwargs)
        self.root = Path(root)
        self.num_workers = num_workers

    @property
    def is_eval_split(self) -> bool:
        return not self.split.startswith("train")

    def build(self) -> list[Sample]:
        if self.phonemizer is None:
            raise ValueError("LibriSpeech 어댑터에는 phonemizer 가 필요합니다.")
        split_dir = self.root / self.split
        if not split_dir.is_dir():
            raise FileNotFoundError(f"LibriSpeech 폴더가 없습니다: {split_dir}")
        rows: list[tuple[str, str, Path]] = []
        for trans in sorted(split_dir.rglob("*.trans.txt")):
            for line in trans.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                uid, _, text = line.partition(" ")
                path = trans.parent / f"{uid}.flac"
                if path.is_file():
                    rows.append((uid, text, path))
                else:
                    logger.warning("오디오 없음, 건너뜀: %s", path)
        if not rows:
            raise FileNotFoundError(f"{split_dir} 아래에서 *.trans.txt / *.flac 를 찾지 못했습니다.")
        logger.info("[librispeech/%s] %d문장 음소 변환·길이 측정 중...", self.split, len(rows))
        with ThreadPoolExecutor(self.num_workers) as ex:
            durations = list(ex.map(lambda r: audio_duration(r[2]), rows))
        samples = []
        for (uid, text, path), dur in zip(rows, durations, strict=True):
            phones = tuple(self.phonemizer(text))
            samples.append(Sample(str(path), phones, float(dur), uid, f"librispeech/{self.split}"))
        stats = getattr(getattr(self.phonemizer, "__self__", None), "stats", None)
        if stats:
            logger.info("[librispeech/%s] g2p 통계: %s", self.split, stats)
        return samples
