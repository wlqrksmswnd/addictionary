"""외부 API 가짜 응답 (실제 응답 형식을 따른다)."""

from __future__ import annotations

import base64
import io
import json
import wave

import httpx
import numpy as np

DICT_HOST = "api.dictionaryapi.dev"
TTS_HOST = "texttospeech.googleapis.com"
FAKE_KEY = "AIzaFAKE-test-key-1234567890"


def dict_entry(word: str, audio: str = "", phonetic: str | None = "/həˈləʊ/") -> list[dict]:
    """Free Dictionary API 응답 형식 (리스트)."""
    return [{
        "word": word,
        "phonetic": phonetic,
        "phonetics": [
            {"text": phonetic, "audio": ""},
            {"text": phonetic, "audio": audio, "sourceUrl": "https://commons.wikimedia.org/x", "license": {}},
        ],
        "meanings": [
            {"partOfSpeech": "noun", "definitions": [
                {"definition": f"{word} definition {i}", "example": f"example {i}" if i == 0 else None,
                 "synonyms": [], "antonyms": []}
                for i in range(5)
            ], "synonyms": [], "antonyms": []},
            {"partOfSpeech": "verb", "definitions": [{"definition": f"to {word}", "synonyms": [], "antonyms": []}]},
        ],
        "license": {"name": "CC BY-SA 3.0"},
        "sourceUrls": [f"https://en.wiktionary.org/wiki/{word}"],
    }]


NOT_FOUND = {"title": "No Definitions Found", "message": "Sorry pal...", "resolution": "..."}


def dictionary_handler(words: dict[str, list[dict] | None]):
    """words[단어] = 응답 리스트 (None 이면 404)."""
    def handle(request: httpx.Request) -> httpx.Response:
        word = request.url.path.rsplit("/", 1)[-1]
        data = words.get(word)
        if data is None:
            return httpx.Response(404, json=NOT_FOUND)
        return httpx.Response(200, json=data)
    return handle


def wav_bytes(seconds: float = 0.5, sr: int = 16_000, samples: np.ndarray | None = None) -> bytes:
    x = samples if samples is not None else 0.2 * np.sin(2 * np.pi * 220 * np.arange(int(seconds * sr)) / sr)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def tts_handler(audio: bytes | None = None, status: int = 200, error_status: str = "PERMISSION_DENIED"):
    """Google text:synthesize 가짜. 요청 본문은 request.content 로 확인."""
    def handle(request: httpx.Request) -> httpx.Response:
        if status != 200:
            return httpx.Response(status, json={"error": {
                "code": status, "status": error_status,
                "message": f"API key not valid. key={request.url.params.get('key')}",  # 일부러 키를 넣어 둔다
            }})
        return httpx.Response(200, json={"audioContent": base64.b64encode(audio or wav_bytes()).decode()})
    return handle


def body(request: httpx.Request) -> dict:
    return json.loads(request.content)
