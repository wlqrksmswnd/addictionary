"""DB 테이블. 변경 시 Alembic 마이그레이션을 함께 추가한다 (alembic revision --autogenerate)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, Text, func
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

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # TODO(USER): 로그인 방식(이메일/소셜/기기 ID) 확정 후 인증 식별자 컬럼 추가
    nickname: Mapped[str] = mapped_column(String(50), nullable=False)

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
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    # 저장된 문장으로 평가했을 때만 값이 있다. 문장이 지워져도 기록은 남긴다.
    sentence_id: Mapped[int | None] = mapped_column(
        ForeignKey("sentences.id", ondelete="SET NULL"), nullable=True, index=True
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)  # 평가 당시 문장 스냅샷
    status: Mapped[str] = mapped_column(String(10), nullable=False)  # ok | retry
    score: Mapped[float | None] = mapped_column(Float, nullable=True)  # sentence.score (retry 면 null)
    intonation_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    # 응답의 words[] (단어별 phonemes[] 포함) 그대로
    phoneme_results: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    model_backend: Mapped[str] = mapped_column(String(20), nullable=False)

    user: Mapped[User] = relationship(back_populates="evaluations")
    sentence: Mapped[Sentence | None] = relationship(back_populates="evaluations")
