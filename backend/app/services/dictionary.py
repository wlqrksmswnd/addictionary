"""단어 사전: Free Dictionary API 로 뜻·발음기호·음성 URL 조회, DB 캐시.

- 캐시(word_entries)에 있으면 외부 호출을 하지 않는다. 사전에 없는 단어(404)도
  DICTIONARY_NOT_FOUND_TTL_HOURS 동안 캐시해 같은 단어로 반복 호출하지 않는다.
- 타임아웃·연결 오류·429(호출 제한)·5xx 는 지수 백오프로 재시도 (app/services/http.py).
- 음성 URL 이 없으면 needs_tts=True 로 돌려줘 호출하는 쪽이 TTS 로 대체하게 한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any
from urllib.parse import quote

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import ApiError
from app.db.models import WordEntry, utcnow
from app.services import http

WORD_PATTERN = re.compile(r"^[A-Za-z][A-Za-z'\-]{0,63}$")


@dataclass(frozen=True)
class WordInfo:
    word: str
    phonetic: str | None
    audio_url: str | None
    meanings: list[dict[str, Any]] = field(default_factory=list)
    cached: bool = False  # 캐시에서 나왔는지

    @property
    def needs_tts(self) -> bool:
        """사전에 음성이 없어 TTS 로 대체해야 하는지."""
        return not self.audio_url


def normalize_word(word: str) -> str:
    w = word.strip()
    if not WORD_PATTERN.match(w):
        raise ApiError(400, "invalid_word", "영어 단어 하나(알파벳, 아포스트로피, 하이픈, 최대 64자)를 입력해 주세요.")
    return w.lower()


# ---------------------------------------------------------------------------
# 응답 파싱
# ---------------------------------------------------------------------------
def _audio_url(entries: list[dict[str, Any]]) -> str | None:
    """미국 발음(-us) 음성을 우선, 없으면 첫 음성. //로 시작하는 URL 은 https 를 붙인다."""
    urls = [ph.get("audio") or "" for e in entries for ph in e.get("phonetics", [])]
    urls = [("https:" + u if u.startswith("//") else u) for u in urls if u.strip()]
    us = [u for u in urls if re.search(r"-us\.(mp3|ogg|wav)$", u)]
    return (us or urls or [None])[0]


def _phonetic(entries: list[dict[str, Any]]) -> str | None:
    for e in entries:
        if e.get("phonetic"):
            return e["phonetic"]
        for ph in e.get("phonetics", []):
            if ph.get("text"):
                return ph["text"]
    return None


def _meanings(entries: list[dict[str, Any]], max_defs: int) -> list[dict[str, Any]]:
    by_pos: dict[str, list[dict[str, str | None]]] = {}
    for e in entries:
        for m in e.get("meanings", []):
            pos = m.get("partOfSpeech") or "unknown"
            defs = by_pos.setdefault(pos, [])
            for d in m.get("definitions", []):
                if len(defs) < max_defs and d.get("definition"):
                    defs.append({"definition": d["definition"], "example": d.get("example")})
    return [{"part_of_speech": pos, "definitions": defs} for pos, defs in by_pos.items()]


def parse_entries(word: str, entries: list[dict[str, Any]], max_defs: int) -> WordInfo:
    return WordInfo(word=word, phonetic=_phonetic(entries), audio_url=_audio_url(entries),
                    meanings=_meanings(entries, max_defs))


# ---------------------------------------------------------------------------
# 조회
# ---------------------------------------------------------------------------
def _fetch(word: str, s: Settings) -> list[dict[str, Any]] | None:
    """외부 호출. 단어가 없으면 None."""
    url = s.DICTIONARY_API_URL.format(word=quote(word))
    resp = http.request_with_retry(
        lambda c: c.get(url), timeout=s.DICTIONARY_TIMEOUT_SEC, max_retries=s.DICTIONARY_MAX_RETRIES,
        backoff_sec=s.DICTIONARY_BACKOFF_SEC, service="사전 API",
    )
    if resp.status_code == 404:
        return None
    if resp.status_code != 200:
        raise http.UpstreamError(f"사전 API 응답 오류 (HTTP {resp.status_code})", resp.status_code)
    try:
        data = resp.json()
    except ValueError as e:
        raise http.UpstreamError("사전 API 응답이 JSON 이 아닙니다") from e
    if not isinstance(data, list) or not data:
        return None
    return data


def lookup_word(word: str, db: Session, settings: Settings | None = None) -> WordInfo:
    """
    Raises:
        ApiError: invalid_word(400), word_not_found(404), dictionary_unavailable(503)
    """
    s = settings or get_settings()
    key = normalize_word(word)

    cached = db.get(WordEntry, key)
    if cached is not None:
        fresh = cached.found or utcnow() - cached.fetched_at < timedelta(hours=s.DICTIONARY_NOT_FOUND_TTL_HOURS)
        if fresh:
            if not cached.found:
                raise ApiError(404, "word_not_found", f"사전에서 '{key}' 를 찾을 수 없습니다.")
            return WordInfo(word=key, phonetic=cached.phonetic, audio_url=cached.audio_url,
                            meanings=cached.meanings or [], cached=True)

    try:
        entries = _fetch(key, s)
    except http.UpstreamError as e:
        raise ApiError(503, "dictionary_unavailable",
                       f"사전 서비스에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요. ({e})") from e

    entry = cached or WordEntry(word=key)
    entry.fetched_at = utcnow()
    if entries is None:
        entry.found, entry.phonetic, entry.audio_url, entry.meanings = False, None, None, None
        db.merge(entry)
        db.commit()
        raise ApiError(404, "word_not_found", f"사전에서 '{key}' 를 찾을 수 없습니다.")

    info = parse_entries(key, entries, s.DICTIONARY_MAX_DEFINITIONS)
    # 컬럼 길이(128/512)를 넘는 값은 잘라서 저장 (MySQL 은 초과 시 에러)
    entry.found, entry.phonetic, entry.meanings = True, (info.phonetic or None) and info.phonetic[:128], info.meanings
    entry.audio_url = info.audio_url if info.audio_url and len(info.audio_url) <= 512 else None
    if entry.audio_url != info.audio_url:
        info = WordInfo(word=key, phonetic=info.phonetic, audio_url=None, meanings=info.meanings)
    db.merge(entry)
    db.commit()
    return info
