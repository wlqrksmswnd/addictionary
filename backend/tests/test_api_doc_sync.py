"""docs/api_schema.md(앱 팀용)가 실제 서버 스키마·응답과 일치하는지 자동 검증.

- 문서의 '필드' 표(첫 열 머리글이 '필드')에서 필드 이름을 읽어, 섹션마다 대응하는 pydantic 모델과 **양방향** 비교한다.
  모델에 있는데 문서에 없으면(설명 누락), 문서에 있는데 모델에 없으면(오래된 설명) 실패.
- 재녹음 사유 코드 표 ↔ RetryReason, 에러 코드 표 ↔ ErrorCode.
- /evaluate 요청 필드는 실제 OpenAPI 와 비교한다.
- 실제 엔드포인트 응답의 모든 키가 문서에 설명돼 있는지 확인한다.
스키마를 바꾸면 이 테스트가 문서 수정을 요구한다 (CLAUDE.md: 스키마를 바꾸면 문서도 같이 수정).
"""

from __future__ import annotations

import re
import typing
from pathlib import Path

import pytest
from pydantic import BaseModel

from app.schemas import account, error, evaluate, game, words

DOC = (Path(__file__).resolve().parents[1] / "docs" / "api_schema.md").read_text(encoding="utf-8")


def _sections() -> dict[str, str]:
    """제목(# 아무 단계) → 그 아래 본문 (다음 제목 전까지)."""
    out, title, buf = {}, None, []
    for line in DOC.splitlines():
        if line.startswith("#"):
            if title is not None:
                out[title] = "\n".join(buf)
            title, buf = line.lstrip("#").strip(), []
        else:
            buf.append(line)
    if title is not None:
        out[title] = "\n".join(buf)
    return out


SECTIONS = _sections()


def section(prefix: str) -> str:
    matches = [t for t in SECTIONS if t.startswith(prefix)]
    assert len(matches) == 1, f"문서에서 '{prefix}' 로 시작하는 제목을 하나 찾아야 함: {matches}"
    return SECTIONS[matches[0]]


def _tables(text: str) -> list[list[list[str]]]:
    tables, cur = [], []
    for line in text.splitlines():
        if line.startswith("|"):
            cur.append([c.strip() for c in line.strip().strip("|").split("|")])
        elif cur:
            tables.append(cur)
            cur = []
    if cur:
        tables.append(cur)
    return tables


def _names(cell: str) -> set[str]:
    return set(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", cell))


def doc_fields(prefix: str) -> set[str]:
    """섹션의 '필드' 표 첫 열에 적힌 이름들 (`a` / `b` 처럼 한 칸에 여러 개도 허용)."""
    names = set()
    for table in _tables(section(prefix)):
        if table and table[0][0] == "필드":
            for row in table[2:]:
                names |= _names(row[0])
    return names


def doc_codes(prefix: str, column: int) -> set[str]:
    codes = set()
    for table in _tables(section(prefix)):
        for row in table[2:]:
            if len(row) > column:
                codes |= _names(row[column])
    return codes


def fields(*models: type[BaseModel]) -> set[str]:
    return {name for m in models for name in m.model_fields}


# (문서 제목 시작, 표가 설명해야 하는 모델들)
CASES = [
    ("1. 최상위", [evaluate.EvaluateResponse]),
    ("2. `sentence`", [evaluate.SentenceResult]),
    ("3. `words[]`", [evaluate.WordResult]),
    ("4. `phonemes[]`", [evaluate.PhonemeResult]),
    ("5. `intonation`", [evaluate.IntonationResult]),
    ("억양 곡선 점", [evaluate.PitchPoint]),
    ("6. `meta`", [evaluate.Meta]),
    ("7. 에러 응답", [error.ErrorResponse]),
    ("8. `GET /words/{word}`", [words.WordResponse, words.Meaning, words.Definition]),
    ("9. `POST /tts`", [words.TtsRequest, words.TtsResponse]),
    ("11. `POST /auth/login`", [account.LoginRequest, account.LoginResponse]),
    ("`GET /me/sentences`", [account.SentenceList, account.SentenceOut]),
    ("`GET /me/history", [account.HistoryOut, account.HistoryItem]),
    ("`GET /me/weak-phonemes", [account.WeakPhonemesOut, account.WeakPhoneme]),
    ("게임 응답 필드", [game.GameSpeakResponse]),
]


@pytest.mark.parametrize("prefix, models", CASES, ids=[c[0] for c in CASES])
def test_field_tables_match_models(prefix, models):
    documented, actual = doc_fields(prefix), fields(*models)
    assert actual - documented == set(), f"[{prefix}] 문서 표에 없는 필드: {sorted(actual - documented)}"
    assert documented - actual == set(), f"[{prefix}] 모델에 없는(오래된) 필드: {sorted(documented - actual)}"


# 표가 아니라 설명 문장 안에서 다루는 하위 객체: 필드 이름이 섹션 어딘가에 `이름` 으로 나와야 한다
NESTED = [
    ("11. `POST /auth/login`", [account.UserOut]),
]


@pytest.mark.parametrize("prefix, models", NESTED, ids=[c[0] for c in NESTED])
def test_nested_objects_are_described(prefix, models):
    mentioned = _names(section(prefix))
    missing = fields(*models) - mentioned
    assert not missing, f"[{prefix}] 설명에 없는 하위 필드: {sorted(missing)}"


def test_retry_reason_codes_match():
    documented = doc_codes("`retry_reason` 코드", 0)
    assert documented == set(typing.get_args(evaluate.RetryReason))


def test_error_codes_match():
    documented = doc_codes("7. 에러 응답", 1)
    assert documented == set(typing.get_args(error.ErrorCode)), (
        f"문서에만: {sorted(documented - set(typing.get_args(error.ErrorCode)))}, "
        f"코드에만: {sorted(set(typing.get_args(error.ErrorCode)) - documented)}")


def test_evaluate_request_fields_match_openapi(client):
    spec = client.get("/openapi.json").json()
    body = next(v for k, v in spec["components"]["schemas"].items() if k.startswith("Body_evaluate"))
    assert doc_fields("0. 요청") == set(body["properties"])


def test_game_speak_request_fields_match_openapi(client):
    spec = client.get("/openapi.json").json()
    body = next(v for k, v in spec["components"]["schemas"].items() if k.startswith("Body_game_speak"))
    assert doc_fields("게임 요청 필드") == set(body["properties"])


def test_documented_paths_exist(client):
    """문서 제목에 나오는 엔드포인트가 실제 서버에 있다."""
    paths = set(client.get("/openapi.json").json()["paths"])
    for title in SECTIONS:
        m = re.search(r"`(?:GET|POST|DELETE) (/[^`?]*)", title)
        if m:
            path = re.sub(r"\{[^}]+\}", "{}", m.group(1))
            assert any(re.sub(r"\{[^}]+\}", "{}", p) == path for p in paths), f"문서의 {m.group(1)} 가 서버에 없음"


# ---------------------------------------------------------------------------
# 실제 응답의 모든 키가 문서에 설명돼 있는지
# ---------------------------------------------------------------------------
ALL_DOC_FIELDS = set().union(*(doc_fields(p) for p, _ in CASES)) | _names(DOC)


def _keys(obj, out: set[str]) -> set[str]:
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(k)
            _keys(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _keys(v, out)
    return out


@pytest.mark.skipif(__import__("shutil").which("ffmpeg") is None, reason="ffmpeg 필요")
def test_real_responses_only_use_documented_keys(client, login, tmp_path, mock_http):
    import numpy as np

    from tests.audio_utils import silence, voiced, write_wav
    from tests.fakes import DICT_HOST, dict_entry, dictionary_handler

    wav = write_wav(tmp_path / "r.wav", np.concatenate([silence(0.4, 16000), voiced(1.6, 16000),
                                                        silence(0.4, 16000)]), 16000).read_bytes()
    mock_http.route(DICT_HOST, dictionary_handler({"hello": dict_entry("hello", audio="https://x/hello-us.mp3")}))
    headers = login("alice")
    responses = {
        "evaluate ok": client.post("/evaluate", files={"audio": ("r.wav", wav)},
                                   data={"text": "I think so.", "mock_substitutions": "TH:S"}, headers=headers),
        "evaluate retry": client.post("/evaluate", files={"audio": ("r.wav", wav)},
                                      data={"text": "Walk down the street.", "mock_transcript": "Blue whales."}),
        "game ok": client.post("/game/speak", files={"audio": ("r.wav", wav)},
                               data={"target": "sheep", "alternative": "ship"}),
        "words": client.get("/words/hello"),
        "sentences post": client.post("/me/sentences", json={"text": "I think so."}, headers=headers),
        "sentences": client.get("/me/sentences", headers=headers),
        "history": client.get("/me/history", headers=headers),
        "weak": client.get("/me/weak-phonemes", headers=headers),
        "error": client.get("/me/history"),
    }
    for name, res in responses.items():
        assert res.status_code in (200, 201, 401), (name, res.text)
        undocumented = _keys(res.json(), set()) - ALL_DOC_FIELDS
        assert not undocumented, f"{name} 응답에 문서에 없는 키: {sorted(undocumented)}"
