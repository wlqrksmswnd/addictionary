"""어댑터 여러 개를 비율대로 섞어 학습 배치를 만든다 + 검증 세트 구성 + 학습/검증 분리 검사.

- 비율: 에폭마다 소스 i 에서 round(ratio_i / Σratio × epoch_size) 개를 뽑는다. 소스가 모자라면 다시 섞어 반복한다.
- 길이 기준 배치: 섞은 뒤 batch_size×mega_batch 묶음 안에서 길이순 정렬 → 배치로 자르고 배치 순서를 섞는다
  (패딩 최소화). max_batch_seconds 를 주면 배치의 '최장 길이×개수'가 그 값을 넘지 않게 잘라 메모리를 제한한다.
- 에폭 e 의 배치 목록은 (seed, e) 로 결정되므로 resume 때 같은 순서를 다시 만들고 이미 본 배치를 건너뛴다.
"""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch
from torch.utils.data import Dataset

from ..vocab import Vocab
from .audio import load_audio, normalize
from .base import Sample, build_adapter

logger = logging.getLogger(__name__)


class SplitLeakError(RuntimeError):
    """검증/테스트 분할이 학습에 섞이려 함."""


@dataclass
class TrainSource:
    name: str
    samples: list[Sample]
    ratio: float


def _adapter_kwargs(spec: dict[str, Any], common: dict[str, Any]) -> dict[str, Any]:
    kw = dict(spec.get("args") or {})
    for k, v in common.items():
        kw.setdefault(k, v)
    return kw


def build_train_sources(specs: list[dict[str, Any]], common: dict[str, Any],
                        defaults: dict[str, Any] | None = None) -> list[TrainSource]:
    out = []
    for spec in specs:
        kw = _adapter_kwargs(spec, common)
        for k, v in (defaults or {}).items():
            kw.setdefault(k, v)
        adapter = build_adapter(spec["adapter"], **kw)
        if adapter.is_eval_split:
            raise SplitLeakError(
                f"학습 소스에 검증/테스트 분할이 들어 있습니다: {spec['adapter']}/{adapter.split}. "
                "검증 분할은 data.eval 에만 넣으세요.")
        ratio = float(spec.get("ratio", 1.0))
        if ratio <= 0:
            raise ValueError(f"ratio 는 0 보다 커야 합니다: {spec}")
        samples = adapter.load()
        if not samples:
            raise ValueError(f"학습 소스가 비었습니다: {spec}")
        out.append(TrainSource(spec.get("name") or f"{spec['adapter']}/{adapter.split}", samples, ratio))
    return out


def build_eval_sets(specs: list[dict[str, Any]], common: dict[str, Any]) -> dict[str, list[Sample]]:
    """optional: true 인 세트는 폴더 없음/파서 미구현이면 경고만 하고 건너뛴다."""
    out: dict[str, list[Sample]] = {}
    for spec in specs:
        name = spec["name"]
        try:
            adapter = build_adapter(spec["adapter"], **_adapter_kwargs(spec, common))
            if not adapter.is_eval_split:
                raise SplitLeakError(f"검증 세트 {name} 이 학습 분할({adapter.split})입니다.")
            out[name] = adapter.load()
        except (FileNotFoundError, NotImplementedError) as e:
            if not spec.get("optional", False):
                raise
            logger.warning("검증 세트 %s 건너뜀 (optional): %s", name, e)
    return out


def assert_disjoint(train: list[TrainSource], eval_sets: dict[str, list[Sample]]) -> None:
    """분할 이름과 별개로, 같은 오디오 파일이 학습과 검증에 함께 있으면 실패."""
    train_paths = {str(Path(s.audio_path).resolve()) for src in train for s in src.samples}
    for name, samples in eval_sets.items():
        overlap = train_paths & {str(Path(s.audio_path).resolve()) for s in samples}
        if overlap:
            raise SplitLeakError(f"학습과 검증 세트 {name} 에 같은 오디오가 {len(overlap)}개 있습니다. "
                                 f"예: {sorted(overlap)[:3]}")


class Mixture:
    def __init__(self, sources: list[TrainSource], epoch_size: int | None = None, seed: int = 0) -> None:
        self.sources = sources
        self.samples: list[Sample] = [s for src in sources for s in src.samples]
        self.offsets, off = [], 0
        for src in sources:
            self.offsets.append(off)
            off += len(src.samples)
        total_ratio = sum(src.ratio for src in sources)
        size = epoch_size or len(self.samples)
        self.counts = [max(1, round(src.ratio / total_ratio * size)) for src in sources]
        self.seed = seed
        for src, n in zip(sources, self.counts, strict=True):
            logger.info("섞기: %s → 에폭당 %d개 (보유 %d개, 비율 %.2f)", src.name, n, len(src.samples),
                        src.ratio / total_ratio)

    def epoch_indices(self, epoch: int) -> list[int]:
        rng = random.Random(self.seed * 1_000_003 + epoch)
        out: list[int] = []
        for src, off, n in zip(self.sources, self.offsets, self.counts, strict=True):
            pool: list[int] = []
            while len(pool) < n:
                perm = list(range(len(src.samples)))
                rng.shuffle(perm)
                pool.extend(perm)
            out.extend(off + i for i in pool[:n])
        rng.shuffle(out)
        return out


def length_grouped_batches(indices: list[int], durations: list[float], batch_size: int,
                           max_batch_seconds: float | None = None, mega_batch: int = 50,
                           seed: int = 0, shuffle: bool = True) -> list[list[int]]:
    rng = random.Random(seed)
    group = batch_size * mega_batch
    batches: list[list[int]] = []
    for g in range(0, len(indices), group):
        chunk = sorted(indices[g:g + group], key=lambda i: -durations[i])
        cur: list[int] = []
        for i in chunk:
            longest = durations[cur[0]] if cur else durations[i]
            too_long = max_batch_seconds is not None and cur and longest * (len(cur) + 1) > max_batch_seconds
            if len(cur) >= batch_size or too_long:
                batches.append(cur)
                cur = []
            cur.append(i)
        if cur:
            batches.append(cur)
    if shuffle:
        rng.shuffle(batches)
    return batches


class AudioDataset(Dataset):
    def __init__(self, samples: list[Sample], vocab: Vocab, sample_rate: int = 16_000) -> None:
        self.samples = samples
        self.vocab = vocab
        self.sample_rate = sample_rate

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, i: int) -> dict[str, Any]:
        s = self.samples[i]
        wav = normalize(load_audio(s.audio_path, self.sample_rate))
        return {"wav": wav, "labels": torch.tensor(self.vocab.encode(s.phonemes), dtype=torch.long), "index": i}


def collate(items: list[dict[str, Any]]) -> dict[str, torch.Tensor]:
    wav_lens = torch.tensor([it["wav"].numel() for it in items], dtype=torch.long)
    wav = torch.zeros(len(items), int(wav_lens.max()))
    for k, it in enumerate(items):
        wav[k, : it["wav"].numel()] = it["wav"]
    label_lens = torch.tensor([it["labels"].numel() for it in items], dtype=torch.long)
    labels = torch.zeros(len(items), int(label_lens.max()), dtype=torch.long)  # 0(blank)으로 패딩, 길이로 구분
    for k, it in enumerate(items):
        labels[k, : it["labels"].numel()] = it["labels"]
    return {"wav": wav, "wav_lens": wav_lens, "labels": labels, "label_lens": label_lens,
            "index": torch.tensor([it["index"] for it in items])}
