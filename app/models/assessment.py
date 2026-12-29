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
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AssessmentCycle(Base):
    """Assessment cycle locking child, teacher, Anganwadi, operator, and bank version snapshots."""

    __tablename__ = "assessment_cycles"
    __table_args__ = (
        Index("ix_assessment_cycles_child_created", "child_id", "created_at"),
        Index("ix_assessment_cycles_teacher_created", "teacher_id", "created_at"),
        UniqueConstraint(
            "child_id",
            "teacher_id",
            "sequence_no",
            name="uq_cycle_child_teacher_sequence",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    child_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("children.id", ondelete="RESTRICT"), nullable=False
    )
    teacher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("teachers.id", ondelete="RESTRICT"), nullable=False
    )
    anganwadi_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("anganwadis.id", ondelete="RESTRICT"), nullable=False
    )
    bank_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("question_bank_versions.id", ondelete="RESTRICT"), nullable=False
    )
    operator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("operators.id", ondelete="RESTRICT"), nullable=False
    )
    sequence_no: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="OPEN", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class AssessmentSession(Base):
    """PRE or POST assessment session within a cycle."""

    __tablename__ = "assessment_sessions"
    __table_args__ = (
        UniqueConstraint("cycle_id", "stage", name="uq_assessment_session_cycle_stage"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    cycle_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("assessment_cycles.id", ondelete="CASCADE"), nullable=False
    )
    stage: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="IN_PROGRESS", nullable=False)
    question_selection_version: Mapped[str] = mapped_column(
        String(32), default="v1", nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AssessmentSessionQuestion(Base):
    """Exact individualized question set and order selected for a session."""

    __tablename__ = "assessment_session_questions"
    __table_args__ = (
        UniqueConstraint("session_id", "sequence_no", name="uq_session_question_sequence"),
        UniqueConstraint("session_id", "question_id", name="uq_session_question_item"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("assessment_sessions.id", ondelete="CASCADE"), nullable=False
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False
    )
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    selection_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
