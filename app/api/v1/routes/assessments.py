import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_operator
from app.db.session import get_db
from app.models.operator import Operator
from app.schemas.assessment import (
    AssessmentCycleDto,
    AssessmentSessionDto,
    CompleteSessionRequest,
    CreateCycleRequest,
    CreateSessionRequest,
    SessionQuestionDto,
    StartNewSequenceRequest,
    StartNewSequenceResponse,
)
from app.services.assessment_service import (
    AssessmentConflictError,
    AssessmentNotFoundError,
    AssessmentValidationError,
    complete_assessment_session,
    create_assessment_cycle,
    create_assessment_session,
    get_assessment_cycle,
    get_next_session_question,
    get_session_questions,
    list_assessment_cycles,
    start_new_assessment_sequence,
)
from app.services.directory_service import DirectoryAccessDeniedError, DirectoryNotFoundError
from app.services.question_bank_service import ActiveQuestionBankNotFoundError

router = APIRouter(tags=["assessments"])


@router.post(
    "/assessment-cycles",
    response_model=AssessmentCycleDto,
    status_code=status.HTTP_201_CREATED,
)
def post_assessment_cycle(
    payload: CreateCycleRequest,
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> AssessmentCycleDto:
    """Create a new assessment cycle and lock the active published question bank version."""
    try:
        return create_assessment_cycle(db=db, operator_id=current_operator.id, request=payload)
    except (DirectoryNotFoundError, ActiveQuestionBankNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except AssessmentValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except AssessmentConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/assessment-cycles", response_model=list[AssessmentCycleDto])
def get_assessment_cycles(
    anganwadi_id: uuid.UUID | None = Query(default=None),
    teacher_id: uuid.UUID | None = Query(default=None),
    child_id: uuid.UUID | None = Query(default=None),
    current_sequence_only: bool = Query(default=True),
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> list[AssessmentCycleDto]:
    """List server-authoritative assessment cycles for frontend state synchronization."""
    try:
        return list_assessment_cycles(
            db=db,
            operator_id=current_operator.id,
            anganwadi_id=anganwadi_id,
            teacher_id=teacher_id,
            child_id=child_id,
            current_sequence_only=current_sequence_only,
        )
    except DirectoryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/assessment-sequences/start", response_model=StartNewSequenceResponse)
def post_start_new_sequence(
    payload: StartNewSequenceRequest | None = None,
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> StartNewSequenceResponse:
    """Start a new assessment sequence at teacher, Anganwadi, or global dashboard level."""
    req = payload or StartNewSequenceRequest()
    try:
        return start_new_assessment_sequence(
            db=db,
            operator_id=current_operator.id,
            anganwadi_id=req.anganwadi_id,
            teacher_id=req.teacher_id,
        )
    except DirectoryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except AssessmentValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/assessment-cycles/{cycle_id}", response_model=AssessmentCycleDto)
def get_cycle_detail(
    cycle_id: uuid.UUID,
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> AssessmentCycleDto:
    """Retrieve assessment cycle status and snapshot metadata."""
    try:
        return get_assessment_cycle(db=db, operator_id=current_operator.id, cycle_id=cycle_id)
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post(
    "/assessment-cycles/{cycle_id}/sessions",
    response_model=AssessmentSessionDto,
    status_code=status.HTTP_201_CREATED,
)
def post_assessment_session(
    cycle_id: uuid.UUID,
    payload: CreateSessionRequest,
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> AssessmentSessionDto:
    """Create a PRE or POST session with an individualized, balanced question set."""
    try:
        return create_assessment_session(
            db=db,
            operator_id=current_operator.id,
            cycle_id=cycle_id,
            stage=payload.stage,
        )
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except AssessmentConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "/assessment-cycles/{cycle_id}/sessions/{stage}/questions",
    response_model=list[SessionQuestionDto],
)
def get_cycle_session_questions(
    cycle_id: uuid.UUID,
    stage: Literal["PRE", "POST"],
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> list[SessionQuestionDto]:
    """Return the selected ordered questions for a cycle's PRE or POST session."""
    try:
        return get_session_questions(
            db=db,
            operator_id=current_operator.id,
            cycle_id=cycle_id,
            stage=stage,
        )
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get("/sessions/{session_id}/questions/next", response_model=SessionQuestionDto)
def get_next_question(
    session_id: uuid.UUID,
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> SessionQuestionDto:
    """Return the next ordered question for an in-progress session."""
    try:
        return get_next_session_question(
            db=db,
            operator_id=current_operator.id,
            session_id=session_id,
        )
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except AssessmentConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/sessions/{session_id}/complete", response_model=AssessmentSessionDto)
def post_complete_session(
    session_id: uuid.UUID,
    payload: CompleteSessionRequest | None = None,
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> AssessmentSessionDto:
    """Complete a session and update the parent cycle lifecycle state."""
    allow_exceptions = payload.allow_exceptions if payload is not None else True
    try:
        return complete_assessment_session(
            db=db,
            operator_id=current_operator.id,
            session_id=session_id,
            allow_exceptions=allow_exceptions,
        )
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except AssessmentConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
