import uuid
from datetime import date, datetime, timezone

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models.directory import (
    Anganwadi,
    Child,
    ChildTeacherAssignment,
    OperatorAnganwadiAssignment,
    Teacher,
    TeacherAnganwadiAssignment,
)
from app.schemas.directory import AnganwadiDto, ChildDto, TeacherDto


class DirectoryNotFoundError(Exception):
    """Raised when a requested Anganwadi or teacher does not exist."""


class DirectoryAccessDeniedError(Exception):
    """Raised when an operator is not authorized for the requested centre or teacher."""


def _today_utc() -> date:
    return datetime.now(timezone.utc).date()


def _is_active_on(
    model_cls: type[TeacherAnganwadiAssignment] | type[ChildTeacherAssignment],
    on_date: date,
):
    return and_(
        model_cls.start_date <= on_date,
        or_(model_cls.end_date.is_(None), model_cls.end_date >= on_date),
    )


def get_operator_scoped_anganwadi_ids(
    db: Session,
    operator_id: uuid.UUID,
) -> list[uuid.UUID] | None:
    """Return assigned Anganwadi IDs if scoped, or None when operator has unrestricted access."""
    assigned_ids = list(
        db.scalars(
            select(OperatorAnganwadiAssignment.anganwadi_id).where(
                OperatorAnganwadiAssignment.operator_id == operator_id
            )
        ).all()
    )
    return assigned_ids if assigned_ids else None


def list_operator_anganwadis(
    db: Session,
    operator_id: uuid.UUID,
    include_inactive: bool = False,
) -> list[AnganwadiDto]:
    """Return Anganwadis the operator is authorized to access."""
    scoped_ids = get_operator_scoped_anganwadi_ids(db, operator_id)
    stmt = select(Anganwadi)
    if scoped_ids is not None:
        stmt = stmt.where(Anganwadi.id.in_(scoped_ids))
    if not include_inactive:
        stmt = stmt.where(Anganwadi.is_active.is_(True))
    stmt = stmt.order_by(Anganwadi.name)
    rows = db.scalars(stmt).all()
    return [AnganwadiDto.model_validate(row) for row in rows]


def verify_operator_anganwadi_access(
    db: Session,
    operator_id: uuid.UUID,
    anganwadi_id: uuid.UUID,
) -> Anganwadi:
    """Ensure the Anganwadi exists and the operator is allowed to access it."""
    anganwadi = db.get(Anganwadi, anganwadi_id)
    if anganwadi is None:
        raise DirectoryNotFoundError("Anganwadi not found.")

    scoped_ids = get_operator_scoped_anganwadi_ids(db, operator_id)
    if scoped_ids is not None and anganwadi_id not in scoped_ids:
        raise DirectoryAccessDeniedError("Operator is not authorized for this Anganwadi.")
    return anganwadi


def list_anganwadi_teachers(
    db: Session,
    operator_id: uuid.UUID,
    anganwadi_id: uuid.UUID,
    include_inactive: bool = False,
    on_date: date | None = None,
) -> list[TeacherDto]:
    """Return teachers assigned to the given Anganwadi."""
    verify_operator_anganwadi_access(db, operator_id, anganwadi_id)
    as_of = on_date or _today_utc()

    stmt = (
        select(Teacher)
        .join(
            TeacherAnganwadiAssignment,
            TeacherAnganwadiAssignment.teacher_id == Teacher.id,
        )
        .where(
            TeacherAnganwadiAssignment.anganwadi_id == anganwadi_id,
            _is_active_on(TeacherAnganwadiAssignment, as_of),
        )
    )
    if not include_inactive:
        stmt = stmt.where(Teacher.is_active.is_(True))
    stmt = stmt.order_by(Teacher.display_name)
    teachers = db.scalars(stmt).all()
    return [
        TeacherDto(
            id=t.id,
            anganwadi_id=anganwadi_id,
            external_code=t.external_code,
            display_name=t.display_name,
            is_active=t.is_active,
        )
        for t in teachers
    ]


def list_teacher_children(
    db: Session,
    operator_id: uuid.UUID,
    teacher_id: uuid.UUID,
    include_inactive: bool = False,
    on_date: date | None = None,
) -> list[ChildDto]:
    """Return children assigned to the given teacher, verifying operator scope."""
    teacher = db.get(Teacher, teacher_id)
    if teacher is None:
        raise DirectoryNotFoundError("Teacher not found.")

    as_of = on_date or _today_utc()
    scoped_ids = get_operator_scoped_anganwadi_ids(db, operator_id)

    awc_stmt = select(TeacherAnganwadiAssignment.anganwadi_id).where(
        TeacherAnganwadiAssignment.teacher_id == teacher_id,
        _is_active_on(TeacherAnganwadiAssignment, as_of),
    )
    if scoped_ids is not None:
        awc_stmt = awc_stmt.where(TeacherAnganwadiAssignment.anganwadi_id.in_(scoped_ids))

    authorized_anganwadi_id = db.scalar(awc_stmt.limit(1))
    if authorized_anganwadi_id is None:
        raise DirectoryAccessDeniedError("Operator is not authorized for this teacher.")

    stmt = (
        select(Child)
        .join(
            ChildTeacherAssignment,
            ChildTeacherAssignment.child_id == Child.id,
        )
        .where(
            ChildTeacherAssignment.teacher_id == teacher_id,
            _is_active_on(ChildTeacherAssignment, as_of),
        )
    )
    if not include_inactive:
        stmt = stmt.where(Child.is_active.is_(True))
    stmt = stmt.order_by(Child.display_name)
    children = db.scalars(stmt).all()
    return [
        ChildDto(
            id=c.id,
            teacher_id=teacher_id,
            anganwadi_id=authorized_anganwadi_id,
            external_code=c.external_code,
            display_name=c.display_name,
            is_active=c.is_active,
        )
        for c in children
    ]
