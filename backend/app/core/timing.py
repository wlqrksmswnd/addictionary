"""단계별 실행 시간 측정 (병목 확인용)."""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager


class StageTimer:
    def __init__(self) -> None:
        self.started = time.perf_counter()
        self.stages: dict[str, float] = {}  # 단계 이름 → ms (같은 이름이 여러 번이면 합산)

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        t0 = time.perf_counter()
        try:
            yield
        finally:
            self.stages[name] = self.stages.get(name, 0.0) + (time.perf_counter() - t0) * 1000

    def total_ms(self) -> float:
        return (time.perf_counter() - self.started) * 1000

    def summary(self) -> str:
        parts = " ".join(f"{k}={v:.0f}ms" for k, v in self.stages.items())
        return f"total={self.total_ms():.0f}ms {parts}"


@contextmanager
def maybe_stage(timer: StageTimer | None, name: str) -> Iterator[None]:
    if timer is None:
        yield
    else:
        with timer.stage(name):
            yield
