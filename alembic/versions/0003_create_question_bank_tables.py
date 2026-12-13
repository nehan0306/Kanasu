"""Create question bank tables.

Revision ID: 0003_create_question_bank_tables
Revises: 0002_create_directory_tables
Create Date: 2026-12-13
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_create_question_bank_tables"
down_revision: Union[str, None] = "0002_create_directory_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "question_bank_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("bank_key", sa.String(length=64), nullable=False),
        sa.Column("version_label", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("bank_key", "version_label", name="uq_bank_key_version_label"),
    )
    op.create_index(
        "uq_active_published_bank",
        "question_bank_versions",
        ["bank_key"],
        unique=True,
        postgresql_where=sa.text("status = 'PUBLISHED'"),
        sqlite_where=sa.text("status = 'PUBLISHED'"),
    )

    op.create_table(
        "questions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("bank_version_id", sa.Uuid(), nullable=False),
        sa.Column("question_code", sa.String(length=64), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("topic", sa.String(length=64), nullable=False),
        sa.Column("difficulty_level", sa.String(length=32), nullable=False),
        sa.Column("prompt_kn", sa.Text(), nullable=False),
        sa.Column("answer_type", sa.String(length=32), nullable=False),
        sa.Column("expected_answers_json", sa.JSON(), nullable=False),
        sa.Column("prompt_audio_asset_key", sa.String(length=255), nullable=True),
        sa.ForeignKeyConstraint(["bank_version_id"], ["question_bank_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("bank_version_id", "question_code", name="uq_bank_version_question_code"),
    )
    op.create_index(
        "ix_questions_bank_version_sequence",
        "questions",
        ["bank_version_id", "sequence_no"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_questions_bank_version_sequence", table_name="questions")
    op.drop_table("questions")
    op.drop_index("uq_active_published_bank", table_name="question_bank_versions")
    op.drop_table("question_bank_versions")
