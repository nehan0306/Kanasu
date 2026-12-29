import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.assessment import AssessmentCycle
from app.models.directory import Anganwadi, Child, Teacher
from app.schemas.directory import AnganwadiDto, ChildDto, TeacherDto


class DirectoryNotFoundError(Exception):
    """Raised when a requested Anganwadi or teacher does not exist."""


class DirectoryAccessDeniedError(Exception):
    """Raised when an operator is not authorized for a requested resource."""


def list_operator_anganwadis(
    db: Session,
    operator_id: uuid.UUID,
    include_inactive: bool = False,
) -> list[AnganwadiDto]:
    """Return Anganwadis accessible to the authenticated operator."""
    _ = operator_id
    stmt = select(Anganwadi)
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
    """Ensure the Anganwadi exists."""
    _ = operator_id
    anganwadi = db.get(Anganwadi, anganwadi_id)
    if anganwadi is None:
        raise DirectoryNotFoundError("Anganwadi not found.")
    return anganwadi


def list_anganwadi_teachers(
    db: Session,
    operator_id: uuid.UUID,
    anganwadi_id: uuid.UUID,
    include_inactive: bool = False,
) -> list[TeacherDto]:
    """Return teachers assigned to the given Anganwadi."""
    verify_operator_anganwadi_access(db, operator_id, anganwadi_id)

    stmt = select(Teacher).where(Teacher.anganwadi_id == anganwadi_id)
    if not include_inactive:
        stmt = stmt.where(Teacher.is_active.is_(True))
    stmt = stmt.order_by(Teacher.display_name)
    teachers = db.scalars(stmt).all()
    return [
        TeacherDto(
            id=t.id,
            anganwadi_id=t.anganwadi_id,
            external_code=t.external_code,
            display_name=t.display_name,
            is_active=t.is_active,
            current_sequence_no=t.current_sequence_no,
        )
        for t in teachers
    ]


def list_teacher_children(
    db: Session,
    operator_id: uuid.UUID,
    teacher_id: uuid.UUID,
    include_inactive: bool = False,
) -> list[ChildDto]:
    """Return children assigned to the given teacher."""
    _ = operator_id
    teacher = db.get(Teacher, teacher_id)
    if teacher is None:
        raise DirectoryNotFoundError("Teacher not found.")

    stmt = select(Child).where(Child.teacher_id == teacher_id)
    if not include_inactive:
        stmt = stmt.where(Child.is_active.is_(True))
    stmt = stmt.order_by(Child.display_name)
    children = db.scalars(stmt).all()
    current_cycles = db.scalars(
        select(AssessmentCycle).where(
            AssessmentCycle.teacher_id == teacher_id,
            AssessmentCycle.sequence_no == teacher.current_sequence_no,
            AssessmentCycle.status != "ABANDONED",
        )
    ).all()
    cycle_by_child = {cycle.child_id: cycle for cycle in current_cycles}

    return [
        ChildDto(
            id=c.id,
            teacher_id=c.teacher_id,
            anganwadi_id=teacher.anganwadi_id,
            external_code=c.external_code,
            display_name=c.display_name,
            is_active=c.is_active,
            current_sequence_no=teacher.current_sequence_no,
            current_cycle_id=cycle_by_child[c.id].id if c.id in cycle_by_child else None,
            current_cycle_status=(
                cycle_by_child[c.id].status if c.id in cycle_by_child else "NOT_STARTED"
            ),
        )
        for c in children
    ]
