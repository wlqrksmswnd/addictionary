"""GET /words/{word}, POST /tts 스키마. docs/api_schema.md 와 일치해야 한다."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.error import ErrorCode


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Definition(_Strict):
    definition: str
    example: str | None


class Meaning(_Strict):
    part_of_speech: str
    definitions: list[Definition]


class WordResponse(_Strict):
    word: str = Field(description="소문자로 정규화된 단어")
    phonetic: str | None = Field(description="발음기호 (IPA). 사전에 없으면 null")
    meanings: list[Meaning]
    audio_url: str | None = Field(description="예시 음성 URL. 사전 음성 또는 TTS 대체 음성. 둘 다 없으면 null")
    audio_source: Literal["dictionary", "tts"] | None
    audio_error: ErrorCode | None = Field(description="TTS 대체에 실패한 이유 (audio_url 이 null 일 때)")
    cached: bool = Field(description="사전 정보가 서버 캐시에서 나왔는지")


class TtsRequest(_Strict):
    text: str = Field(description="음성으로 만들 영어 문장 (최대 20단어, 서버 설정)")
    voice: Literal["male", "female"] | None = Field(None, description="목소리. 생략하면 서버 기본값")
    speed: float | None = Field(None, ge=0.25, le=2.0,
                                description="말하기 속도 (1.0 = 보통, 0.7 = 느리게). 생략하면 1.0. 소수 둘째 자리로 반올림")


class TtsResponse(_Strict):
    text: str = Field(description="공백을 정리한 입력 문장")
    voice: Literal["male", "female"]
    speed: float = Field(description="사용한 말하기 속도")
    audio_url: str = Field(description="WAV(16kHz 모노) 파일 URL")
    cached: bool = Field(description="이전에 만든 음성을 재사용했는지 (Google 호출 안 함)")
