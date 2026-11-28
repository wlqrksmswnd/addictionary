"""테스트용 합성 오디오. 실제 음성 대신 webrtcvad 가 유성음으로 판정하는 하모닉 신호를 쓴다."""

from __future__ import annotations

import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def voiced(sec: float, sr: int) -> np.ndarray:
    """모음 비슷한 신호: 120Hz 전후 기본주파수 + 포먼트 모양 하모닉 + 4Hz 음절 진폭 변조."""
    t = np.arange(int(sec * sr)) / sr
    f0 = 120 + 20 * np.sin(2 * np.pi * 1.5 * t)
    phase = 2 * np.pi * np.cumsum(f0) / sr
    x = sum(
        (1 / k) * np.sin(k * phase)
        * (np.exp(-((k * 120 - 700) / 300) ** 2) + 0.6 * np.exp(-((k * 120 - 1200) / 400) ** 2) + 0.3)
        for k in range(1, 30)
    )
    return (x / np.abs(x).max() * 0.4 * (0.55 + 0.45 * np.sin(2 * np.pi * 4 * t))).astype(np.float32)


def silence(sec: float, sr: int, noise_db: float | None = None) -> np.ndarray:
    n = int(sec * sr)
    if noise_db is None:
        return np.zeros(n, dtype=np.float32)
    return np.random.default_rng(0).normal(0, 10 ** (noise_db / 20), n).astype(np.float32)


def write_wav(path: Path, x: np.ndarray, sr: int, channels: int = 1) -> Path:
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    if channels > 1:
        pcm = np.repeat(pcm[:, None], channels, axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path


ENCODERS = {
    "m4a": ["-c:a", "aac", "-b:a", "96k"],
    "webm": ["-c:a", "libopus", "-b:a", "48k"],
    "mp3": ["-c:a", "libmp3lame", "-b:a", "96k"],
    "ogg": ["-c:a", "libvorbis"],
}


def encode(src_wav: Path, fmt: str) -> Path:
    dst = src_wav.with_suffix(f".{fmt}")
    subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src_wav), *ENCODERS[fmt], str(dst)],
        check=True,
    )
    return dst
