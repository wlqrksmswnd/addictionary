"""시연 스크립트: 실행 중인 서버에 3가지 상황을 요청하고 결과를 요약 출력한다.

  1. 정상 발음          "I think so."
  2. TH → S 발음 오류   "I think so."  (think → sink)
  3. 다른 문장을 읽음   목표 "Walk down the street." / 실제 "Blue whales eat krill daily."

실행:
  Docker:  docker compose exec api python -m scripts.demo
  로컬:    python -m scripts.demo [--base-url http://localhost:8000] [--audio 녹음.wav]

- 음소 모델이 mock(기본)이면 2·3번은 개발용 입력(mock_substitutions / mock_transcript)으로 상황을 만든다.
  mock 은 소리를 알아듣지 못하므로 음성 파일 내용과 상관없이 결과가 정해진다(시연이 항상 같게 나옴).
- public/custom(실제 모델)이면 개발용 입력은 서버가 무시한다 → 2·3번 결과는 녹음 내용에 따라 달라지고,
  기대 결과 검사는 건너뛴다.
- 모든 요청이 기대대로면 종료 코드 0, 아니면 1.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import httpx

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_AUDIO = BACKEND_ROOT / "data" / "samples" / "demo_voiced.wav"

CASES = [
    {"title": "1. 정상 발음", "text": "I think so.", "form": {}, "expect": "ok"},
    {"title": "2. TH → S 발음 오류 (think → sink)", "text": "I think so.",
     "form": {"mock_substitutions": "TH:S"}, "expect": "substitution TH→S"},
    {"title": "3. 다른 문장을 읽음", "text": "Walk down the street.",
     "form": {"mock_transcript": "Blue whales eat krill daily."}, "expect": "retry text_mismatch"},
]


def _out(line: str = "") -> None:
    sys.stdout.write(line + "\n")


def summarize(body: dict) -> list[str]:
    lines = []
    status, reason = body["status"], body["retry_reason"]
    lines.append(f"  상태: {status}" + (f" (재녹음 사유: {reason})" if reason else ""))
    if body["sentence"]:
        s = body["sentence"]
        lines.append(f"  문장 점수: {s['score']:.1f}  (계산: {s['score_source']})")
        for w in body["words"]:
            marks = []
            for p in w["phonemes"]:
                if p["error_type"] == "substitution":
                    marks.append(f"{p['expected']}→{p['heard']}")
                elif p["error_type"] == "deletion":
                    marks.append(f"{p['expected']} 빠짐")
                elif p["error_type"] == "insertion":
                    marks.append(f"+{p['heard']} 끼어듦")
            lines.append(f"    {w['word']:<10} {w['score']:5.1f}점  " + (", ".join(marks) if marks else "정상"))
        tips = [p for w in body["words"] for p in w["phonemes"] if p["tip"]]
        for p in tips[:2]:
            lines.append(f"  교정 팁 [{p['expected'] or '+' + p['heard']}]: {p['tip']}")
        it = body["intonation"]
        lines.append(f"  억양: {it['score']:.1f}점 (기준 {it['reference']})" if it else
                     "  억양: 없음 (기준 음성 없음 — TTS 키가 없거나 비교 불가)")
    lines.append(f"  처리 시간: {body['meta']['latency_ms']:.0f}ms  (모델: {body['meta']['model_backend']})")
    return lines


def check(case: dict, body: dict) -> bool:
    expect = case["expect"]
    if expect == "ok":
        return body["status"] == "ok"
    if expect.startswith("substitution"):
        return body["status"] == "ok" and any(
            p["error_type"] == "substitution" and p["expected"] == "TH" and p["heard"] == "S"
            for w in body["words"] for p in w["phonemes"])
    return body["status"] == "retry" and body["retry_reason"] == "text_mismatch"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="발음 평가 서버 시연")
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--audio", default=str(DEFAULT_AUDIO), help="녹음 파일 (wav/m4a/webm/mp3)")
    args = ap.parse_args(argv)
    audio = Path(args.audio)
    if not audio.is_file():
        _out(f"음성 파일이 없습니다: {audio}")
        return 1

    with httpx.Client(base_url=args.base_url, timeout=120) as client:
        try:
            health = client.get("/health").json()
        except httpx.HTTPError as e:
            _out(f"서버에 연결할 수 없습니다: {args.base_url} ({type(e).__name__}). 서버가 떠 있는지 확인하세요.")
            return 1
        backend = health.get("model_backend")
        _out(f"서버 {args.base_url} · API v{health.get('version')} · "
             f"음소 모델 {backend} ({health.get('model_status')})")
        _out(f"음성: {audio.name}")
        strict = backend == "mock"
        if not strict:
            _out("※ 실제 모델이라 개발용 입력은 무시됩니다. "
                 "2·3번 결과는 녹음 내용에 따라 달라지며 기대 결과 검사는 건너뜁니다.")

        results = []
        for case in CASES:
            _out()
            _out(f"■ {case['title']}  — 목표 문장: \"{case['text']}\"")
            res = client.post("/evaluate", data={"text": case["text"], **case["form"]},
                              files={"audio": (audio.name, audio.read_bytes())})
            if res.status_code != 200:
                _out(f"  요청 실패: HTTP {res.status_code} {res.text}")
                results.append((case, False))
                continue
            body = res.json()
            for line in summarize(body):
                _out(line)
            ok = check(case, body) if strict else True
            results.append((case, ok))

    _out()
    _out("요약")
    for case, ok in results:
        mark = "OK " if ok else "다름"
        _out(f"  [{mark}] {case['title']}  (기대: {case['expect'] if strict else '검사 안 함'})")
    return 0 if all(ok for _, ok in results) else 1


if __name__ == "__main__":
    sys.exit(main())
