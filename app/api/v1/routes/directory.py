import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_operator
from app.db.session import get_db
from app.models.operator import Operator
from app.schemas.directory import AnganwadiDto, ChildDto, TeacherDto
from app.services.directory_service import (
    DirectoryAccessDeniedError,
    DirectoryNotFoundError,
    list_anganwadi_teachers,
    list_operator_anganwadis,
    list_teacher_children,
)

router = APIRouter(tags=["directory"])


@router.get("/anganwadis", response_model=list[AnganwadiDto])
def get_anganwadis(
    include_inactive: bool = Query(default=False),
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> list[AnganwadiDto]:
    """List Anganwadis accessible to the authenticated operator."""
    return list_operator_anganwadis(
        db=db,
        operator_id=current_operator.id,
        include_inactive=include_inactive,
    )


@router.get("/anganwadis/{anganwadi_id}/teachers", response_model=list[TeacherDto])
def get_anganwadi_teachers(
    anganwadi_id: uuid.UUID,
    include_inactive: bool = Query(default=False),
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> list[TeacherDto]:
    """List teachers assigned to an authorized Anganwadi."""
    try:
        return list_anganwadi_teachers(
            db=db,
            operator_id=current_operator.id,
            anganwadi_id=anganwadi_id,
            include_inactive=include_inactive,
        )
    except DirectoryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get("/teachers/{teacher_id}/children", response_model=list[ChildDto])
def get_teacher_children(
    teacher_id: uuid.UUID,
    include_inactive: bool = Query(default=False),
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> list[ChildDto]:
    """List children assigned to a teacher within the operator's scope."""
    try:
        return list_teacher_children(
            db=db,
            operator_id=current_operator.id,
            teacher_id=teacher_id,
            include_inactive=include_inactive,
        )
    except DirectoryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
