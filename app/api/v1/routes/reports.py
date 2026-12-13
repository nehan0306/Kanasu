import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_operator
from app.db.session import get_db
from app.models.operator import Operator
from app.schemas.reports import ChildCycleResultDto, TeacherRankingDto
from app.services.assessment_service import AssessmentNotFoundError
from app.services.directory_service import DirectoryAccessDeniedError, DirectoryNotFoundError
from app.services.report_service import (
    get_child_cycle_results,
    get_teacher_report,
    list_teacher_rankings,
)

router = APIRouter(tags=["reports"])


@router.get("/assessment-cycles/{cycle_id}/results", response_model=ChildCycleResultDto)
def read_cycle_results(
    cycle_id: uuid.UUID,
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> ChildCycleResultDto:
    """Return child-level PRE/POST scores, improvement, and per-question outcomes."""
    try:
        return get_child_cycle_results(
            db=db,
            operator_id=current_operator.id,
            cycle_id=cycle_id,
        )
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get("/reports/teachers/rankings", response_model=list[TeacherRankingDto])
def read_teacher_rankings(
    period: str | None = Query(default="quarterly"),
    anganwadi_id: uuid.UUID | None = Query(default=None),
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> list[TeacherRankingDto]:
    """Return period-filtered teacher rankings with eligibility and data-quality metrics."""
    try:
        return list_teacher_rankings(
            db=db,
            operator_id=current_operator.id,
            period=period,
            anganwadi_id=anganwadi_id,
        )
    except DirectoryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get("/reports/teachers/{teacher_id}", response_model=TeacherRankingDto)
def read_teacher_detail(
    teacher_id: uuid.UUID,
    period: str | None = Query(default="quarterly"),
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> TeacherRankingDto:
    """Return detailed evaluation metrics for a single teacher."""
    try:
        return get_teacher_report(
            db=db,
            operator_id=current_operator.id,
            teacher_id=teacher_id,
            period=period,
        )
    except DirectoryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
