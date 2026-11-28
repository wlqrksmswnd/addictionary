"""음성 전처리: 형식 확인 → FFmpeg 16kHz 모노 WAV 변환 → VAD 앞뒤 무음 제거 → 길이 검증.

품질 문제(형식, 길이, 무음)는 예외가 아니라 `AudioResult.retry_reason` 으로 돌려준다.
서버 설정 문제(ffmpeg 없음, 타임아웃)는 `AudioProcessingError` 로 던진다.
FFmpeg 호출은 블로킹이므로 API 에서는 asyncio.to_thread 로 감싸서 호출한다.
"""

from __future__ import annotations

import json
import logging
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from app.core.config import Settings, get_settings
from app.core.constants import SAMPLE_RATE
from app.schemas.evaluate import RetryReason

logger = logging.getLogger(__name__)


class AudioProcessingError(RuntimeError):
    """재녹음으로 해결되지 않는 서버 측 오류 (ffmpeg 미설치, 타임아웃 등)."""


@dataclass(frozen=True)
class AudioResult:
    retry_reason: RetryReason | None
    # 무음 제거된 발화 파형 (float32, -1~1, 16kHz 모노). retry 면 None
    waveform: np.ndarray | None = None
    sample_rate: int = SAMPLE_RATE
    # 변환 직후(무음 제거 전) 길이(초). 형식 오류면 0
    duration_sec: float = 0.0
    # 원본 녹음 기준 잘라낸 구간(패딩 포함). 음소 시각을 녹음 기준으로 되돌릴 때 start_sec 을 더한다
    trim_start_sec: float = 0.0
    trim_end_sec: float = 0.0
    # 패딩 없는 순수 발화 길이(초)
    speech_sec: float = 0.0
    detected_format: str | None = None
    vad_backend: str | None = None

    @property
    def ok(self) -> bool:
        return self.retry_reason is None


# ---------------------------------------------------------------------------
# FFmpeg
# ---------------------------------------------------------------------------
def _run(cmd: list[str], timeout: float) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
    except FileNotFoundError as e:
        raise AudioProcessingError(
            f"'{cmd[0]}' 실행 파일을 찾을 수 없습니다. FFmpeg 를 설치하거나 FFMPEG_PATH/FFPROBE_PATH 를 설정하세요."
        ) from e
    except subprocess.TimeoutExpired as e:
        raise AudioProcessingError(f"'{cmd[0]}' 가 {timeout}초 안에 끝나지 않았습니다.") from e


def probe_format(src: Path, settings: Settings | None = None) -> str | None:
    """허용된 형식이면 그 이름(wav/m4a/webm/mp3), 아니면(디코딩 불가 포함) None."""
    s = settings or get_settings()
    proc = _run(
        [s.FFPROBE_PATH, "-v", "error", "-show_entries", "format=format_name:stream=codec_type",
         "-of", "json", str(src)],
        s.FFMPEG_TIMEOUT_SEC,
    )
    if proc.returncode != 0:
        return None
    try:
        info = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None
    if not any(st.get("codec_type") == "audio" for st in info.get("streams", [])):
        return None
    names = set(info.get("format", {}).get("format_name", "").split(","))
    return next((f for f in s.ALLOWED_AUDIO_FORMATS if f in names), None)


def convert_to_wav(src: Path, dst: Path, max_sec: float | None = None, settings: Settings | None = None) -> bool:
    """16kHz 모노 16-bit PCM WAV 로 변환. max_sec 가 있으면 그보다 조금 길게만 디코딩한다.

    Returns: 성공 여부 (디코딩 실패 = False)
    """
    s = settings or get_settings()
    cmd = [s.FFMPEG_PATH, "-nostdin", "-v", "error", "-y", "-i", str(src), "-vn",
           "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", "-f", "wav"]
    if max_sec is not None:
        cmd += ["-t", f"{max_sec + 0.5:.3f}"]  # too_long 판정용으로 최대 길이 + 여유만 디코딩
    proc = _run([*cmd, str(dst)], s.FFMPEG_TIMEOUT_SEC)
    if proc.returncode != 0:
        logger.info("ffmpeg decode failed: %s", proc.stderr.decode(errors="replace")[-500:])
        return False
    return dst.exists() and dst.stat().st_size > 44


def load_wav(path: Path) -> np.ndarray:
    """16-bit PCM WAV → float32 [-1, 1] 1차원 배열."""
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1 or w.getframerate() != SAMPLE_RATE:
            raise ValueError(f"expected 16kHz mono 16-bit WAV: {path}")
        pcm = w.readframes(w.getnframes())
    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0


# ---------------------------------------------------------------------------
# VAD
# ---------------------------------------------------------------------------
class Vad(Protocol):
    name: str

    def prime(self, frames: list[np.ndarray]) -> None:
        """본 판정 전에 앞쪽 프레임으로 내부 상태(잡음 추정)를 초기화한다."""

    def is_speech(self, frame: np.ndarray) -> bool: ...


class WebRtcVad:
    """webrtcvad 는 상태를 가진다. 잡음 추정이 비어 있는 시작 직후 약 3프레임을 잡음이 있어도
    음성으로 판정하므로, 앞쪽 프레임으로 먼저 prime 한 뒤 처음부터 다시 판정한다."""

    name = "webrtc"
    PRIME_FRAMES = 10

    def __init__(self, aggressiveness: int) -> None:
        import webrtcvad  # webrtcvad-wheels 패키지가 제공 (pyproject 참고)

        self._vad = webrtcvad.Vad(aggressiveness)

    def prime(self, frames: list[np.ndarray]) -> None:
        for frame in frames[: self.PRIME_FRAMES]:
            self.is_speech(frame)

    def is_speech(self, frame: np.ndarray) -> bool:
        pcm = (np.clip(frame, -1.0, 1.0) * 32767).astype("<i2").tobytes()
        return self._vad.is_speech(pcm, SAMPLE_RATE)


class EnergyVad:
    name = "energy"

    def __init__(self, threshold_dbfs: float) -> None:
        self.threshold_dbfs = threshold_dbfs

    def prime(self, frames: list[np.ndarray]) -> None:  # 상태 없음
        pass

    def is_speech(self, frame: np.ndarray) -> bool:
        rms = float(np.sqrt(np.mean(np.square(frame, dtype=np.float64))))
        return 20 * np.log10(max(rms, 1e-10)) > self.threshold_dbfs


def make_vad(settings: Settings | None = None) -> Vad:
    s = settings or get_settings()
    if s.VAD_BACKEND in ("auto", "webrtc"):
        try:
            return WebRtcVad(s.VAD_AGGRESSIVENESS)
        except ImportError as e:
            if s.VAD_BACKEND == "webrtc":
                raise AudioProcessingError("VAD_BACKEND=webrtc 이지만 webrtcvad 를 import 할 수 없습니다.") from e
            logger.warning("webrtcvad unavailable, falling back to energy VAD")
    return EnergyVad(s.ENERGY_VAD_THRESHOLD_DBFS)


def detect_speech(
    waveform: np.ndarray, vad: Vad, frame_ms: int, min_speech_frames: int
) -> tuple[int, int] | None:
    """첫/마지막 발화 구간의 [start, end) 샘플 위치. 연속 min_speech_frames 이상인 구간만 발화로 본다."""
    frame_len = SAMPLE_RATE * frame_ms // 1000
    frames = [waveform[i * frame_len:(i + 1) * frame_len] for i in range(len(waveform) // frame_len)]
    vad.prime(frames)
    flags = [vad.is_speech(f) for f in frames]

    runs: list[tuple[int, int]] = []  # 연속 음성 프레임 [start, end)
    start = None
    for i, f in enumerate([*flags, False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            if i - start >= min_speech_frames:
                runs.append((start, i))
            start = None
    if not runs:
        return None
    return runs[0][0] * frame_len, runs[-1][1] * frame_len


# ---------------------------------------------------------------------------
# 전체 흐름
# ---------------------------------------------------------------------------
def preprocess_audio(src: Path, work_dir: Path, settings: Settings | None = None) -> AudioResult:
    """업로드 파일 하나를 전처리한다. work_dir 에 변환된 WAV 를 남긴다(요청 임시 디렉터리 사용)."""
    s = settings or get_settings()

    fmt = probe_format(src, s)
    if fmt is None:
        return AudioResult(retry_reason="unsupported_format")

    wav_path = work_dir / "converted.wav"
    if not convert_to_wav(src, wav_path, max_sec=s.AUDIO_MAX_SEC, settings=s):
        return AudioResult(retry_reason="unsupported_format", detected_format=fmt)  # 손상된 파일

    audio = load_wav(wav_path)
    duration = len(audio) / SAMPLE_RATE
    common = {"duration_sec": duration, "detected_format": fmt}

    if duration > s.AUDIO_MAX_SEC:
        return AudioResult(retry_reason="too_long", **common)
    if duration < s.AUDIO_MIN_SEC:
        return AudioResult(retry_reason="too_short", **common)

    vad = make_vad(s)
    common["vad_backend"] = vad.name
    span = detect_speech(audio, vad, s.VAD_FRAME_MS, s.VAD_MIN_SPEECH_FRAMES)
    if span is None:
        return AudioResult(retry_reason="no_speech", **common)

    speech_sec = (span[1] - span[0]) / SAMPLE_RATE
    if speech_sec < s.AUDIO_MIN_SEC:
        return AudioResult(retry_reason="too_short", speech_sec=speech_sec, **common)

    pad = int(s.VAD_PADDING_SEC * SAMPLE_RATE)
    start, end = max(0, span[0] - pad), min(len(audio), span[1] + pad)
    return AudioResult(
        retry_reason=None,
        waveform=audio[start:end].copy(),
        trim_start_sec=start / SAMPLE_RATE,
        trim_end_sec=end / SAMPLE_RATE,
        speech_sec=speech_sec,
        **common,
    )

