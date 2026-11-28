"""서버 시작 시 무거운 첫 로딩을 미리 해 둔다 (앱의 첫 요청이 느려져 타임아웃 나지 않게).

첫 요청에서 오래 걸리던 것 (CPU, 개발 PC 측정):
- g2p: NLTK 데이터 확인 + g2p_en import + CMUdict 로딩 약 7초, 품사 태거 첫 로딩 약 0.6초
- pitch: librosa pyin 첫 실행(numba 컴파일) 약 8초 — 억양 비교(TTS 키 또는 원어민 음성)가 있을 때만 쓰인다
- features: 멜 변환 첫 실행 (짧음)

백그라운드 스레드에서 돌리므로 서버는 바로 요청을 받는다. warm-up 중에 온 요청도 정상 처리된다(같은 로딩을
기다릴 뿐). 단계가 실패해도 서버는 계속 뜨고 /health 의 warmup_status 가 "error" 가 된다 (원인은 서버 로그).
상태: disabled(WARMUP_ON_STARTUP=false) / loading / ready / error.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from app.core.constants import SAMPLE_RATE

logger = logging.getLogger(__name__)

WarmupStatus = Literal["disabled", "loading", "ready", "error"]


def _warm_g2p() -> None:
    from app.services.g2p import sentence_to_phonemes

    sentence_to_phonemes("I think so.")  # G2p 싱글턴 + CMUdict + 품사 태거까지 로드


def _warm_features() -> None:
    from app.services.features import log_mel

    log_mel(np.zeros(SAMPLE_RATE // 2, dtype=np.float32))


def _warm_pitch() -> None:
    from app.services.pitch import pitch_curve

    t = np.arange(SAMPLE_RATE // 2) / SAMPLE_RATE
    pitch_curve((0.3 * np.sin(2 * np.pi * 150 * t)).astype(np.float32))  # pyin(numba) 첫 컴파일


DEFAULT_STEPS: tuple[tuple[str, Callable[[], None]], ...] = (
    ("g2p", _warm_g2p),
    ("features", _warm_features),
    ("pitch", _warm_pitch),
)


@dataclass
class WarmupState:
    status: WarmupStatus = "loading"
    steps: dict[str, str] = field(default_factory=dict)  # 단계 이름 → "ready" | "error"
    seconds: dict[str, float] = field(default_factory=dict)
    done: threading.Event = field(default_factory=threading.Event)

    def wait(self, timeout: float | None = None) -> bool:
        return self.done.wait(timeout)


def run_warmup(state: WarmupState, steps: tuple[tuple[str, Callable[[], None]], ...] = DEFAULT_STEPS) -> WarmupState:
    """단계를 순서대로 실행한다. 한 단계가 실패해도 나머지는 계속한다."""
    total = time.perf_counter()
    for name, fn in steps:
        t0 = time.perf_counter()
        try:
            fn()
            state.steps[name] = "ready"
        except Exception:  # warm-up 실패로 서버가 죽으면 안 된다. 원인은 로그(스택 포함)로 남긴다
            state.steps[name] = "error"
            logger.exception("warm-up 실패: %s (서버는 계속 동작, 첫 요청에서 다시 시도)", name)
        state.seconds[name] = round(time.perf_counter() - t0, 2)
    state.status = "ready" if all(v == "ready" for v in state.steps.values()) else "error"
    logger.info("warm-up %s (%.1fs) | %s", state.status, time.perf_counter() - total,
                " ".join(f"{k}={state.steps[k]}:{v}s" for k, v in state.seconds.items()))
    state.done.set()
    return state


def start_warmup(enabled: bool,
                 steps: tuple[tuple[str, Callable[[], None]], ...] = DEFAULT_STEPS) -> WarmupState:
    """enabled 면 백그라운드 스레드로 warm-up 을 시작하고 상태 객체를 돌려준다."""
    if not enabled:
        state = WarmupState(status="disabled")
        state.done.set()
        return state
    state = WarmupState()
    threading.Thread(target=run_warmup, args=(state, steps), name="warmup", daemon=True).start()
    return state
