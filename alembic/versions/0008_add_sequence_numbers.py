"""Add assessment sequence numbers to teachers and assessment_cycles.

Revision ID: 0008_add_sequence_numbers
Revises: 0007_create_refresh_tokens
Create Date: 2026-12-29
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0008_add_sequence_numbers"
down_revision: Union[str, None] = "0007_create_refresh_tokens"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "teachers",
        sa.Column("current_sequence_no", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "assessment_cycles",
        sa.Column("sequence_no", sa.Integer(), server_default="1", nullable=False),
    )

    # Backfill distinct sequence numbers if any child already has multiple cycles under a teacher.
    op.execute(
        """
        WITH ranked AS (
            SELECT
                id,
                ROW_NUMBER() OVER (
                    PARTITION BY child_id, teacher_id
                    ORDER BY created_at ASC, id ASC
                ) AS rn
            FROM assessment_cycles
        )
        UPDATE assessment_cycles AS ac
        SET sequence_no = ranked.rn
        FROM ranked
        WHERE ac.id = ranked.id AND ranked.rn > 1
        """
    )
    op.execute(
        """
        UPDATE teachers AS t
        SET current_sequence_no = GREATEST(
            1,
            COALESCE(
                (SELECT MAX(ac.sequence_no) FROM assessment_cycles AS ac WHERE ac.teacher_id = t.id),
                1
            )
        )
        """
    )

    op.create_unique_constraint(
        "uq_cycle_child_teacher_sequence",
        "assessment_cycles",
        ["child_id", "teacher_id", "sequence_no"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_cycle_child_teacher_sequence",
        "assessment_cycles",
        type_="unique",
    )
    op.drop_column("assessment_cycles", "sequence_no")
    op.drop_column("teachers", "current_sequence_no")
