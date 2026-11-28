"""Google Cloud TTS 목소리 목록 조회 — TTS_VOICE_MALE / TTS_VOICE_FEMALE 에 넣을 이름을 확인한다.

실행: python -m scripts.list_voices [--gender MALE|FEMALE] [--type Standard] [--language en-US]

- API 키는 .env 의 GOOGLE_TTS_API_KEY 를 쓰고 화면·로그에 출력하지 않는다.
- '종류'는 목소리 이름의 세 번째 부분(en-US-<종류>-X)이다. 종류마다 무료 한도와 단가가 다르므로
  README 의 'TTS 목소리 선택' 표와 공식 가격표(https://cloud.google.com/text-to-speech/pricing)를 확인한다.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter

from app.core.config import Settings, get_settings
from app.services import http


def voice_type(name: str) -> str:
    """en-US-Neural2-F → Neural2, en-US-Chirp3-HD-Achernar → Chirp3-HD."""
    parts = name.split("-")
    if len(parts) < 4:
        return "?"
    middle = parts[2:-1]
    return "-".join(middle) if middle else parts[2]


def fetch_voices(language: str, settings: Settings | None = None) -> list[dict]:
    s = settings or get_settings()
    key = s.GOOGLE_TTS_API_KEY.get_secret_value().strip() if s.GOOGLE_TTS_API_KEY else ""
    if not key:
        raise SystemExit("GOOGLE_TTS_API_KEY 가 설정되지 않았습니다 (.env).")
    resp = http.request_with_retry(
        lambda c: c.get(s.TTS_VOICES_URL, params={"languageCode": language, "key": key}),
        timeout=s.TTS_TIMEOUT_SEC, max_retries=1, backoff_sec=0.5, service="Google TTS voices",
    )
    if resp.status_code != 200:
        raise SystemExit(f"목소리 목록 조회 실패 (HTTP {resp.status_code})")  # 응답 본문·URL 은 출력하지 않음
    return resp.json().get("voices", [])


def format_table(voices: list[dict], gender: str | None = None, vtype: str | None = None) -> str:
    rows = []
    for v in voices:
        name = v.get("name", "")
        g = v.get("ssmlGender", "")
        t = voice_type(name)
        if gender and g != gender.upper():
            continue
        if vtype and t.lower() != vtype.lower():
            continue
        rows.append((t, g, name, v.get("naturalSampleRateHertz", "")))
    rows.sort()
    lines = [f"{'종류':<14}{'성별':<10}{'이름':<36}{'기본 샘플레이트':>14}"]
    lines += [f"{t:<14}{g:<10}{n:<36}{sr:>14}" for t, g, n, sr in rows]
    counts = Counter(t for t, *_ in rows)
    lines.append("")
    lines.append("종류별 개수: " + ", ".join(f"{t} {c}" for t, c in sorted(counts.items())))
    lines.append("선택한 이름을 .env 의 TTS_VOICE_MALE / TTS_VOICE_FEMALE 에 넣으세요. "
                 "응답은 항상 16kHz 로 요청합니다(sampleRateHertz=16000).")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--language", default=None, help="기본: TTS_LANGUAGE_CODE")
    ap.add_argument("--gender", choices=["MALE", "FEMALE", "NEUTRAL"])
    ap.add_argument("--type", dest="vtype", help="예: Standard, Wavenet, Neural2, Chirp3-HD")
    args = ap.parse_args(argv)
    s = get_settings()
    voices = fetch_voices(args.language or s.TTS_LANGUAGE_CODE, s)
    sys.stdout.write(format_table(voices, args.gender, args.vtype) + "\n")


if __name__ == "__main__":
    main()
