"""Create assessment cycle, session, and session question tables.

Revision ID: 0004_create_assessment_tables
Revises: 0003_create_question_bank_tables
Create Date: 2026-12-13
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_create_assessment_tables"
down_revision: Union[str, None] = "0003_create_question_bank_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "assessment_cycles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("child_id", sa.Uuid(), nullable=False),
        sa.Column("teacher_id", sa.Uuid(), nullable=False),
        sa.Column("anganwadi_id", sa.Uuid(), nullable=False),
        sa.Column("bank_version_id", sa.Uuid(), nullable=False),
        sa.Column("operator_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["anganwadi_id"], ["anganwadis.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["bank_version_id"], ["question_bank_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["child_id"], ["children.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["operator_id"], ["operators.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["teacher_id"], ["teachers.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_assessment_cycles_child_created",
        "assessment_cycles",
        ["child_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_assessment_cycles_teacher_created",
        "assessment_cycles",
        ["teacher_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "assessment_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("cycle_id", sa.Uuid(), nullable=False),
        sa.Column("stage", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("question_selection_version", sa.String(length=32), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["cycle_id"], ["assessment_cycles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("cycle_id", "stage", name="uq_assessment_session_cycle_stage"),
    )

    op.create_table(
        "assessment_session_questions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.Uuid(), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("selection_metadata", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["question_id"], ["questions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["session_id"], ["assessment_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "question_id", name="uq_session_question_item"),
        sa.UniqueConstraint("session_id", "sequence_no", name="uq_session_question_sequence"),
    )


def downgrade() -> None:
    op.drop_table("assessment_session_questions")
    op.drop_table("assessment_sessions")
    op.drop_index("ix_assessment_cycles_teacher_created", table_name="assessment_cycles")
    op.drop_index("ix_assessment_cycles_child_created", table_name="assessment_cycles")
    op.drop_table("assessment_cycles")
