"""Windows 내장 음성 합성(SAPI)으로 영어 샘플 음성을 만든다 — 실제 녹음이 생기기 전 모델 동작 확인용.

실행 (Windows): python -m scripts.make_samples_sapi [--out data/samples/generated] [--voice "Microsoft Zira Desktop"]

- 16kHz 모노 16-bit WAV 와, 파일별 정답 문장을 적은 samples.json 을 만든다 (scripts/check_model.py 가 읽음).
- 합성 음성이라 원어민·학습자 녹음을 대신하지 못한다. 임계값은 실제 녹음으로 다시 정해야 한다.
- 생성 파일은 커밋하지 않는다 (.gitignore: data/samples/generated/).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
SENTENCES = [
    "I think so.",
    "I really like it.",
    "Walk down the street.",
    "Thank you very much.",
    "She sells seashells by the seashore.",
    "The weather is very nice today.",
]

_PS = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice('{voice}')
$bits = [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen
$mono = [System.Speech.AudioFormat.AudioChannel]::Mono
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, $bits, $mono)
$s.SetOutputToWaveFile('{path}', $fmt)
$s.Speak('{text}')
$s.Dispose()
"""


def synthesize(text: str, path: Path, voice: str) -> None:
    script = _PS.format(voice=voice.replace("'", "''"), path=str(path).replace("'", "''"), text=text.replace("'", "''"))
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, capture_output=True)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/samples/generated")
    ap.add_argument("--voice", default="Microsoft Zira Desktop")
    args = ap.parse_args(argv)
    if sys.platform != "win32":
        raise SystemExit("Windows 전용입니다 (System.Speech). "
                         "다른 OS 에서는 직접 녹음한 파일과 samples.json 을 쓰세요.")

    out = Path(args.out)
    out = out if out.is_absolute() else BACKEND_ROOT / out
    out.mkdir(parents=True, exist_ok=True)
    samples = []
    for i, text in enumerate(SENTENCES, 1):
        path = out / f"sapi_{i:02d}.wav"
        synthesize(text, path, args.voice)
        samples.append({"file": path.name, "text": text, "source": f"SAPI {args.voice}"})
        print(f"{path.name}: {text}")
    (out / "samples.json").write_text(json.dumps(samples, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"→ {out / 'samples.json'}")


if __name__ == "__main__":
    main()
