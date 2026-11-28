"""데이터 어댑터 공통 인터페이스.

각 어댑터는 (오디오 경로, ARPAbet 39 음소 시퀀스) 샘플 목록을 돌려준다 → `DatasetAdapter.load() -> list[Sample]`.
새 데이터셋은 `@register("이름")` 으로 등록하고 `build()` 만 구현하면 설정 파일에서 바로 쓸 수 있다.

- 매니페스트 캐시: build() 결과(음소열·길이)를 JSONL 로 저장해 다음 세션에서 g2p·길이 측정을 건너뛴다.
- 부분 사용: max_samples / max_hours / fraction 으로 학습 시간 제한용 일부만 쓴다 (seed 고정).
- 분할 안전장치: is_eval_split 이 True 인 어댑터(검증·테스트 분할)는 학습 소스로 쓸 수 없다 (mixing.py 에서 거부).
"""

from __future__ import annotations

import json
import logging
import random
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, ClassVar

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Sample:
    audio_path: str
    phonemes: tuple[str, ...]
    duration: float  # 초
    utt_id: str = ""
    source: str = field(default="", compare=False)
    # 정답에 쓰지 않는 부가 정보 (AI Hub: 표준 발음·tagging·점수·화자 → 오류 검출 평가용)
    meta: dict | None = field(default=None, compare=False)


@dataclass
class SubsetOptions:
    max_samples: int | None = None
    max_hours: float | None = None
    fraction: float | None = None
    min_duration: float | None = None
    max_duration: float | None = None
    seed: int = 0

    @classmethod
    def pop_from(cls, kwargs: dict[str, Any]) -> SubsetOptions:
        names = cls.__dataclass_fields__.keys()
        return cls(**{k: kwargs.pop(k) for k in list(kwargs) if k in names})


def apply_subset(samples: list[Sample], opt: SubsetOptions) -> list[Sample]:
    out = [s for s in samples if s.phonemes
           and (opt.min_duration is None or s.duration >= opt.min_duration)
           and (opt.max_duration is None or s.duration <= opt.max_duration)]
    dropped = len(samples) - len(out)
    if opt.fraction is None and opt.max_samples is None and opt.max_hours is None:
        if dropped:
            logger.info("길이/빈 음소열 조건으로 %d개 제외", dropped)
        return out
    rng = random.Random(opt.seed)
    out = out[:]
    rng.shuffle(out)
    if opt.fraction is not None:
        out = out[: max(1, int(len(out) * opt.fraction))]
    if opt.max_samples is not None:
        out = out[: opt.max_samples]
    if opt.max_hours is not None:
        budget, kept = opt.max_hours * 3600.0, []
        for s in out:
            if budget - s.duration < 0:
                break
            budget -= s.duration
            kept.append(s)
        out = kept
    out.sort(key=lambda s: s.utt_id)
    return out


class DatasetAdapter(ABC):
    name: ClassVar[str] = ""

    def __init__(self, split: str, cache_dir: str | Path | None = None, rebuild_cache: bool = False,
                 phonemizer: Callable[[str], list[str]] | None = None, **kwargs: Any) -> None:
        self.split = split
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.rebuild_cache = rebuild_cache
        self.phonemizer = phonemizer
        self.subset = SubsetOptions.pop_from(kwargs)
        if kwargs:
            raise TypeError(f"{self.name} 어댑터가 모르는 설정: {sorted(kwargs)}")

    @property
    @abstractmethod
    def is_eval_split(self) -> bool:
        """검증/테스트 분할이면 True → 학습에 절대 섞지 않는다."""

    @abstractmethod
    def build(self) -> list[Sample]:
        """원본 데이터를 읽어 전체 샘플 목록을 만든다 (부분 사용·캐시는 load() 가 처리)."""

    def cache_key(self) -> str:
        return f"{self.name}_{self.split}"

    def load(self) -> list[Sample]:
        cache = self.cache_dir / f"{self.cache_key()}.jsonl" if self.cache_dir else None
        if cache and cache.is_file() and not self.rebuild_cache:
            samples = read_manifest(cache)
            logger.info("[%s/%s] 매니페스트 캐시 사용: %s (%d개)", self.name, self.split, cache, len(samples))
        else:
            samples = self.build()
            if cache:
                write_manifest(cache, samples)
                logger.info("[%s/%s] 매니페스트 저장: %s (%d개)", self.name, self.split, cache, len(samples))
        samples = apply_subset(samples, self.subset)
        hours = sum(s.duration for s in samples) / 3600
        logger.info("[%s/%s] 사용 샘플 %d개 (%.2f시간)", self.name, self.split, len(samples), hours)
        return samples


def write_manifest(path: Path, samples: list[Sample]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for s in samples:
            d = asdict(s)
            d["phonemes"] = " ".join(s.phonemes)
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    tmp.replace(path)


def read_manifest(path: Path) -> list[Sample]:
    out = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            d["phonemes"] = tuple(d["phonemes"].split())
            out.append(Sample(**d))
    return out


REGISTRY: dict[str, type[DatasetAdapter]] = {}


def register(name: str):
    def deco(cls: type[DatasetAdapter]) -> type[DatasetAdapter]:
        cls.name = name
        REGISTRY[name] = cls
        return cls
    return deco


def build_adapter(name: str, **kwargs: Any) -> DatasetAdapter:
    from . import aihub, librispeech  # noqa: F401  (등록)

    if name not in REGISTRY:
        raise KeyError(f"모르는 어댑터 {name!r}. 등록된 어댑터: {sorted(REGISTRY)}")
    return REGISTRY[name](**kwargs)
