"""DB 테이블. 변경 시 Alembic 마이그레이션을 함께 추가한다 (alembic revision --autogenerate)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    """DB 에는 timezone 정보 없이 UTC 로 저장한다."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, server_default=func.current_timestamp()
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"
    # 토큰(JWT)에는 사용자 ID 만 들어 있으므로, 탈퇴한 사용자의 ID 가 새 사용자에게 재사용되면 예전 토큰이
    # 새 계정으로 통한다. MySQL(InnoDB 8.0+)은 AUTO_INCREMENT 값을 재사용하지 않고,
    # SQLite(테스트)도 같게 하려고 AUTOINCREMENT 를 켠다.
    # sqlite_autoincrement 는 SQLite 에만 적용되는 옵션이라 MySQL 스키마·마이그레이션에는 영향이 없다.
    __table_args__ = (UniqueConstraint("provider", "provider_subject", name="uq_users_provider_subject"),
                      {"sqlite_autoincrement": True})

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    nickname: Mapped[str] = mapped_column(String(50), nullable=False)
    # 소셜 로그인 식별자: (제공자, 제공자 쪽 사용자 ID) 가 한 사람. 이메일은 바뀔 수 있어 식별에 쓰지 않는다
    provider: Mapped[str | None] = mapped_column(String(20), nullable=True)
    provider_subject: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    sentences: Mapped[list[Sentence]] = relationship(back_populates="user", cascade="all, delete-orphan")
    evaluations: Mapped[list[Evaluation]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Sentence(TimestampMixin, Base):
    """사용자가 직접 추가한 연습 문장."""

    __tablename__ = "sentences"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    user: Mapped[User] = relationship(back_populates="sentences")
    evaluations: Mapped[list[Evaluation]] = relationship(back_populates="sentence")


class Evaluation(TimestampMixin, Base):
    """평가 기록. /evaluate 응답을 요약 컬럼 + JSON 으로 저장한다."""

    __tablename__ = "evaluations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # 로그인한 사용자의 평가만 저장하므로 실제로는 항상 채워진다. 이전 기록(7~8단계)과 호환되게 nullable 유지
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    # 저장된 문장으로 평가했을 때만 값이 있다. 문장이 지워져도 기록은 남긴다.
    sentence_id: Mapped[int | None] = mapped_column(
        ForeignKey("sentences.id", ondelete="SET NULL"), nullable=True, index=True
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)  # 평가 당시 문장 스냅샷
    status: Mapped[str] = mapped_column(String(10), nullable=False)  # ok | retry
    retry_reason: Mapped[str | None] = mapped_column(String(30), nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)  # sentence.score (retry 면 null)
    intonation_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    # 응답의 words[] (단어별 phonemes[] 포함) 그대로
    # none_as_null: None 을 JSON 'null' 문자열이 아니라 SQL NULL 로 저장 (IS NULL 조회가 되도록)
    phoneme_results: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    model_backend: Mapped[str] = mapped_column(String(20), nullable=False)

    user: Mapped[User | None] = relationship(back_populates="evaluations")
    sentence: Mapped[Sentence | None] = relationship(back_populates="evaluations")


class WordEntry(Base):
    """사전 조회 캐시 (Free Dictionary API). 캐시가 있으면 외부 호출을 하지 않는다."""

    __tablename__ = "word_entries"

    word: Mapped[str] = mapped_column(String(64), primary_key=True)  # 소문자
    found: Mapped[bool] = mapped_column(Boolean, nullable=False)  # False = 사전에 없음 (TTL 동안만 캐시)
    phonetic: Mapped[str | None] = mapped_column(String(128), nullable=True)
    audio_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    meanings: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class TtsUsage(Base):
    """TTS 외부 호출 일일 집계 (과금 방지 상한). 서버를 재시작해도 유지된다."""

    __tablename__ = "tts_usage"

    day: Mapped[date] = mapped_column(Date, primary_key=True)  # UTC 날짜
    calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
