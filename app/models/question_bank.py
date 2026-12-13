import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class QuestionBankVersion(Base):
    """Globally shared, versioned question bank (one PUBLISHED version at a time)."""

    __tablename__ = "question_bank_versions"
    __table_args__ = (
        UniqueConstraint("bank_key", "version_label", name="uq_bank_key_version_label"),
        Index(
            "uq_active_published_bank",
            "bank_key",
            unique=True,
            postgresql_where=text("status = 'PUBLISHED'"),
            sqlite_where=text("status = 'PUBLISHED'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    bank_key: Mapped[str] = mapped_column(String(64), default="COMMON_LITERACY", nullable=False)
    version_label: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT", nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Question(Base):
    """Question belonging to an immutable question bank version."""

    __tablename__ = "questions"
    __table_args__ = (
        UniqueConstraint("bank_version_id", "question_code", name="uq_bank_version_question_code"),
        Index("ix_questions_bank_version_sequence", "bank_version_id", "sequence_no"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    bank_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("question_bank_versions.id", ondelete="CASCADE"), nullable=False
    )
    question_code: Mapped[str] = mapped_column(String(64), nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    topic: Mapped[str] = mapped_column(String(64), nullable=False)
    difficulty_level: Mapped[str] = mapped_column(String(32), nullable=False)
    prompt_kn: Mapped[str] = mapped_column(Text, nullable=False)
    answer_type: Mapped[str] = mapped_column(String(32), nullable=False)
    expected_answers_json: Mapped[dict[str, Any] | list[Any]] = mapped_column(JSON, nullable=False)
    prompt_audio_asset_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
