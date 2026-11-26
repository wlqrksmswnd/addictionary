"""/auth, /me 스키마. docs/api_schema.md 와 일치해야 한다."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# 로그인
# ---------------------------------------------------------------------------
class LoginRequest(_Strict):
    provider: Literal["google"] = Field(description="로그인 제공자 (현재 google 만)")
    id_token: str | None = Field(None, description="구글 로그인으로 받은 ID 토큰 (권장)")
    access_token: str | None = Field(None, description="구글 액세스 토큰 (id_token 이 없을 때)")

    @model_validator(mode="after")
    def _one_token(self) -> LoginRequest:
        if bool(self.id_token) == bool(self.access_token):
            raise ValueError("id_token 과 access_token 중 하나만 보내야 합니다")
        return self


class UserOut(_Strict):
    id: int
    nickname: str
    email: str | None
    provider: str | None


class LoginResponse(_Strict):
    access_token: str = Field(description="자체 JWT. 이후 요청에 Authorization: Bearer <access_token>")
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="유효 시간(초). 지나면 다시 로그인")
    user: UserOut
    is_new_user: bool = Field(description="이번 로그인으로 가입했는지")


# ---------------------------------------------------------------------------
# 내 문장
# ---------------------------------------------------------------------------
class SentenceIn(_Strict):
    text: str = Field(description="연습할 영어 문장 (최대 20단어, 서버 설정)")


class SentenceOut(_Strict):
    id: int
    text: str
    created_at: datetime


class SentenceList(_Strict):
    sentences: list[SentenceOut]


# ---------------------------------------------------------------------------
# 기록 / 약점
# ---------------------------------------------------------------------------
class HistoryItem(_Strict):
    id: int
    text: str
    status: Literal["ok", "retry"]
    retry_reason: str | None
    score: float | None = Field(description="문장 점수 (retry 면 null)")
    intonation_score: float | None
    model_backend: str
    created_at: datetime


class HistoryOut(_Strict):
    items: list[HistoryItem] = Field(description="최신순")
    limit: int


class WeakPhoneme(_Strict):
    phoneme: str = Field(description="ARPAbet 음소")
    count: int = Field(description="집계한 기록에서 이 음소가 나온 횟수")
    error_count: int = Field(description="치환·탈락으로 판정된 횟수")
    error_rate: float = Field(description="error_count / count")
    mean_gop: float = Field(description="평균 GOP (0 이 가장 좋음, 음수일수록 나쁨)")
    mean_score: float = Field(description="평균 음소 점수 0~100")
    common_heard: str | None = Field(description="가장 많이 대신 들린 음소 (치환이 없으면 null)")
    tip: str | None = Field(description="가장 흔한 오류에 대한 교정 문구 (없으면 null)")


class WeakPhonemesOut(_Strict):
    phonemes: list[WeakPhoneme] = Field(description="자주 틀리는 순서")
    evaluations_used: int = Field(description="집계에 쓴 평가 기록 수 (최근 것부터)")
