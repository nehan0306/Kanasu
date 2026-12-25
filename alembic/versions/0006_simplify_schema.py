"""Simplify schema from 15 tables to 11 lean tables.

Revision ID: 0006_simplify_schema
Revises: 0005_create_response_media
Create Date: 2026-12-25
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006_simplify_schema"
down_revision: Union[str, None] = "0005_create_response_media"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add direct anganwadi_id FK on teachers and backfill from teacher_anganwadi_assignments
    op.add_column("teachers", sa.Column("anganwadi_id", sa.Uuid(), nullable=True))
    op.execute(
        """
        UPDATE teachers t
        SET anganwadi_id = (
            SELECT taa.anganwadi_id
            FROM teacher_anganwadi_assignments taa
            WHERE taa.teacher_id = t.id
            ORDER BY (taa.end_date IS NULL) DESC, taa.start_date DESC
            LIMIT 1
        )
        """
    )
    op.alter_column("teachers", "anganwadi_id", nullable=False)
    op.create_foreign_key(
        "fk_teachers_anganwadi_id",
        "teachers",
        "anganwadis",
        ["anganwadi_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(op.f("ix_teachers_anganwadi_id"), "teachers", ["anganwadi_id"], unique=False)

    # 2. Add direct teacher_id FK on children and backfill from child_teacher_assignments
    op.add_column("children", sa.Column("teacher_id", sa.Uuid(), nullable=True))
    op.execute(
        """
        UPDATE children c
        SET teacher_id = (
            SELECT cta.teacher_id
            FROM child_teacher_assignments cta
            WHERE cta.child_id = c.id
            ORDER BY (cta.end_date IS NULL) DESC, cta.start_date DESC
            LIMIT 1
        )
        """
    )
    op.alter_column("children", "teacher_id", nullable=False)
    op.create_foreign_key(
        "fk_children_teacher_id",
        "children",
        "teachers",
        ["teacher_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(op.f("ix_children_teacher_id"), "children", ["teacher_id"], unique=False)

    # 3. Merge processing_jobs tracking columns directly onto media_assets
    op.add_column(
        "media_assets",
        sa.Column("job_status", sa.String(length=32), nullable=False, server_default="PENDING"),
    )
    op.add_column(
        "media_assets",
        sa.Column("job_attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "media_assets",
        sa.Column("last_error_code", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "media_assets",
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        """
        UPDATE media_assets m
        SET
            job_status = COALESCE(
                (SELECT pj.status FROM processing_jobs pj WHERE pj.media_asset_id = m.id ORDER BY pj.queued_at DESC LIMIT 1),
                'PENDING'
            ),
            job_attempts = COALESCE(
                (SELECT pj.attempts FROM processing_jobs pj WHERE pj.media_asset_id = m.id ORDER BY pj.queued_at DESC LIMIT 1),
                0
            ),
            last_error_code = (
                SELECT pj.last_error_code FROM processing_jobs pj WHERE pj.media_asset_id = m.id ORDER BY pj.queued_at DESC LIMIT 1
            ),
            processed_at = (
                SELECT pj.completed_at FROM processing_jobs pj WHERE pj.media_asset_id = m.id ORDER BY pj.queued_at DESC LIMIT 1
            )
        """
    )

    # 4. Drop the 4 redundant tables
    op.drop_table("processing_jobs")
    op.drop_table("operator_anganwadi_assignments")
    op.drop_index("uq_child_active_teacher_assignment", table_name="child_teacher_assignments")
    op.drop_index("ix_child_teacher_pair", table_name="child_teacher_assignments")
    op.drop_table("child_teacher_assignments")
    op.drop_index("ix_teacher_anganwadi_pair", table_name="teacher_anganwadi_assignments")
    op.drop_table("teacher_anganwadi_assignments")


def downgrade() -> None:
    op.create_table(
        "teacher_anganwadi_assignments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("teacher_id", sa.Uuid(), nullable=False),
        sa.Column("anganwadi_id", sa.Uuid(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(["anganwadi_id"], ["anganwadis.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["teacher_id"], ["teachers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_teacher_anganwadi_pair",
        "teacher_anganwadi_assignments",
        ["teacher_id", "anganwadi_id"],
        unique=False,
    )

    op.create_table(
        "child_teacher_assignments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("child_id", sa.Uuid(), nullable=False),
        sa.Column("teacher_id", sa.Uuid(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(["child_id"], ["children.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["teacher_id"], ["teachers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_child_teacher_pair",
        "child_teacher_assignments",
        ["child_id", "teacher_id"],
        unique=False,
    )
    op.create_index(
        "uq_child_active_teacher_assignment",
        "child_teacher_assignments",
        ["child_id"],
        unique=True,
        postgresql_where=sa.text("end_date IS NULL"),
        sqlite_where=sa.text("end_date IS NULL"),
    )

    op.create_table(
        "operator_anganwadi_assignments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("operator_id", sa.Uuid(), nullable=False),
        sa.Column("anganwadi_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["anganwadi_id"], ["anganwadis.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["operator_id"], ["operators.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("operator_id", "anganwadi_id", name="uq_operator_anganwadi"),
    )

    op.create_table(
        "processing_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("media_asset_id", sa.Uuid(), nullable=False),
        sa.Column("job_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error_code", sa.String(length=128), nullable=True),
        sa.Column(
            "queued_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["media_asset_id"], ["media_assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.drop_column("media_assets", "processed_at")
    op.drop_column("media_assets", "last_error_code")
    op.drop_column("media_assets", "job_attempts")
    op.drop_column("media_assets", "job_status")

    op.drop_index(op.f("ix_children_teacher_id"), table_name="children")
    op.drop_constraint("fk_children_teacher_id", "children", type_="foreignkey")
    op.drop_column("children", "teacher_id")

    op.drop_index(op.f("ix_teachers_anganwadi_id"), table_name="teachers")
    op.drop_constraint("fk_teachers_anganwadi_id", "teachers", type_="foreignkey")
    op.drop_column("teachers", "anganwadi_id")
