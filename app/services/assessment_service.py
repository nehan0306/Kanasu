import random
import uuid
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.assessment import (
    AssessmentCycle,
    AssessmentSession,
    AssessmentSessionQuestion,
)
from app.models.directory import Anganwadi, Child, Teacher
from app.models.question_bank import Question, QuestionBankVersion
from app.models.response import AssessmentResponse
from app.schemas.assessment import (
    AssessmentCycleDto,
    AssessmentSessionDto,
    CreateCycleRequest,
    SessionQuestionDto,
    StartNewSequenceResponse,
)
from app.services.directory_service import (
    DirectoryNotFoundError,
    verify_operator_anganwadi_access,
)
from app.services.question_bank_service import get_active_question_bank_version
from app.services.storage_service import create_presigned_download_url

DEFAULT_SESSION_QUESTION_COUNT = 2
SELECTION_ALGORITHM_VERSION = "v1"


class AssessmentNotFoundError(Exception):
    """Raised when a cycle or session is not found."""


class AssessmentValidationError(Exception):
    """Raised when relationship or assignment validation fails."""


class AssessmentConflictError(Exception):
    """Raised on invalid cycle/session state transitions or duplicate stage creation."""


def _resolve_prompt_audio_url(asset_key: str | None) -> str | None:
    if not asset_key:
        return None
    if asset_key.startswith(("http://", "https://")):
        return asset_key
    return create_presigned_download_url(object_key=asset_key)


def _cycle_to_dto(db: Session, cycle: AssessmentCycle) -> AssessmentCycleDto:
    bank = db.get(QuestionBankVersion, cycle.bank_version_id)
    return AssessmentCycleDto(
        id=cycle.id,
        child_id=cycle.child_id,
        teacher_id=cycle.teacher_id,
        anganwadi_id=cycle.anganwadi_id,
        bank_version_id=cycle.bank_version_id,
        question_bank_version=bank.version_label if bank else None,
        operator_id=cycle.operator_id,
        sequence_no=cycle.sequence_no,
        status=cycle.status,
        created_at=cycle.created_at,
        updated_at=cycle.updated_at,
    )


def _select_balanced_questions(
    eligible_questions: list[Question],
    target_count: int = DEFAULT_SESSION_QUESTION_COUNT,
) -> list[Question]:
    """Select individualized questions balanced across topics and difficulty levels."""
    if len(eligible_questions) <= target_count:
        shuffled = list(eligible_questions)
        random.shuffle(shuffled)
        return shuffled

    by_topic: dict[str, dict[str, list[Question]]] = defaultdict(lambda: defaultdict(list))
    for q in eligible_questions:
        by_topic[q.topic][q.difficulty_level].append(q)

    topics = list(by_topic.keys())
    random.shuffle(topics)
    for topic in topics:
        for diff_list in by_topic[topic].values():
            random.shuffle(diff_list)

    selected: list[Question] = []
    used_ids: set[uuid.UUID] = set()
    difficulty_order = ["EASY", "MEDIUM", "HARD"]

    # Round-robin across topics while rotating through difficulty levels for comparability.
    round_idx = 0
    while len(selected) < target_count:
        progressed = False
        for topic in topics:
            if len(selected) >= target_count:
                break
            diff_map = by_topic[topic]
            available_diffs = [d for d in difficulty_order if diff_map.get(d)] + [
                d for d in diff_map if d not in difficulty_order and diff_map[d]
            ]
            if not available_diffs:
                continue
            chosen_diff = available_diffs[round_idx % len(available_diffs)]
            candidate = diff_map[chosen_diff].pop()
            if candidate.id not in used_ids:
                selected.append(candidate)
                used_ids.add(candidate.id)
                progressed = True
        if not progressed:
            break
        round_idx += 1

    return selected


def create_assessment_cycle(
    db: Session,
    operator_id: uuid.UUID,
    request: CreateCycleRequest,
) -> AssessmentCycleDto:
    """Validate operator scope and assignments, lock active bank version, and create a cycle."""
    verify_operator_anganwadi_access(db, operator_id, request.anganwadi_id)

    teacher = db.get(Teacher, request.teacher_id)
    if teacher is None or not teacher.is_active:
        raise AssessmentValidationError("Teacher not found or inactive.")

    child = db.get(Child, request.child_id)
    if child is None or not child.is_active:
        raise AssessmentValidationError("Child not found or inactive.")

    if teacher.anganwadi_id != request.anganwadi_id:
        raise AssessmentValidationError("Teacher is not assigned to the selected Anganwadi.")

    if child.teacher_id != request.teacher_id:
        raise AssessmentValidationError("Child is not assigned to the selected teacher.")

    current_seq = teacher.current_sequence_no
    existing = db.scalar(
        select(AssessmentCycle).where(
            AssessmentCycle.child_id == request.child_id,
            AssessmentCycle.teacher_id == request.teacher_id,
            AssessmentCycle.sequence_no == current_seq,
        )
    )
    if existing is not None:
        if existing.status in ("OPEN", "PRE_COMPLETED"):
            return _cycle_to_dto(db, existing)
        if existing.status == "COMPLETED":
            raise AssessmentConflictError(
                f"Child has already completed assessment sequence {current_seq}. "
                "Start a new assessment sequence before reassessing."
            )
        raise AssessmentConflictError(
            f"Assessment cycle for sequence {current_seq} is in status {existing.status}."
        )

    active_bank = get_active_question_bank_version(db)

    cycle = AssessmentCycle(
        child_id=request.child_id,
        teacher_id=request.teacher_id,
        anganwadi_id=request.anganwadi_id,
        bank_version_id=active_bank.id,
        operator_id=operator_id,
        sequence_no=current_seq,
        status="OPEN",
    )
    db.add(cycle)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raced = db.scalar(
            select(AssessmentCycle).where(
                AssessmentCycle.child_id == request.child_id,
                AssessmentCycle.teacher_id == request.teacher_id,
                AssessmentCycle.sequence_no == current_seq,
            )
        )
        if raced is not None and raced.status in ("OPEN", "PRE_COMPLETED"):
            return _cycle_to_dto(db, raced)
        raise AssessmentConflictError(
            f"Child already has an assessment cycle for sequence {current_seq}."
        ) from exc
    db.refresh(cycle)
    return _cycle_to_dto(db, cycle)


def list_assessment_cycles(
    db: Session,
    operator_id: uuid.UUID,
    anganwadi_id: uuid.UUID | None = None,
    teacher_id: uuid.UUID | None = None,
    child_id: uuid.UUID | None = None,
    current_sequence_only: bool = True,
) -> list[AssessmentCycleDto]:
    """List server-authoritative assessment cycles for state synchronization."""
    if anganwadi_id is not None:
        verify_operator_anganwadi_access(db, operator_id, anganwadi_id)

    stmt = select(AssessmentCycle)
    if current_sequence_only:
        stmt = stmt.join(Teacher, Teacher.id == AssessmentCycle.teacher_id).where(
            AssessmentCycle.sequence_no == Teacher.current_sequence_no,
            AssessmentCycle.status != "ABANDONED",
        )
    if anganwadi_id is not None:
        stmt = stmt.where(AssessmentCycle.anganwadi_id == anganwadi_id)
    if teacher_id is not None:
        stmt = stmt.where(AssessmentCycle.teacher_id == teacher_id)
    if child_id is not None:
        stmt = stmt.where(AssessmentCycle.child_id == child_id)

    stmt = stmt.order_by(AssessmentCycle.updated_at.desc(), AssessmentCycle.created_at.desc())
    cycles = list(db.scalars(stmt).all())
    if not cycles:
        return []

    bank_ids = {c.bank_version_id for c in cycles}
    banks = {
        b.id: b.version_label
        for b in db.scalars(
            select(QuestionBankVersion).where(QuestionBankVersion.id.in_(bank_ids))
        ).all()
    }
    return [
        AssessmentCycleDto(
            id=cycle.id,
            child_id=cycle.child_id,
            teacher_id=cycle.teacher_id,
            anganwadi_id=cycle.anganwadi_id,
            bank_version_id=cycle.bank_version_id,
            question_bank_version=banks.get(cycle.bank_version_id),
            operator_id=cycle.operator_id,
            sequence_no=cycle.sequence_no,
            status=cycle.status,
            created_at=cycle.created_at,
            updated_at=cycle.updated_at,
        )
        for cycle in cycles
    ]


def start_new_assessment_sequence(
    db: Session,
    operator_id: uuid.UUID,
    anganwadi_id: uuid.UUID | None = None,
    teacher_id: uuid.UUID | None = None,
) -> StartNewSequenceResponse:
    """Advance to a new PRE->POST assessment sequence at teacher, Anganwadi, or global level.

    - Preserves all COMPLETED cycles for historical reporting and teacher rankings.
    - Marks any incomplete (OPEN / PRE_COMPLETED) cycles and their IN_PROGRESS sessions as ABANDONED.
    - Increments current_sequence_no for teachers that have at least one cycle in the current sequence
      (making accidental double-taps idempotent).
    """
    if teacher_id is not None:
        teacher = db.get(Teacher, teacher_id)
        if teacher is None or not teacher.is_active:
            raise DirectoryNotFoundError("Teacher not found or inactive.")
        verify_operator_anganwadi_access(db, operator_id, teacher.anganwadi_id)
        if anganwadi_id is not None and teacher.anganwadi_id != anganwadi_id:
            raise AssessmentValidationError("Teacher is not assigned to the selected Anganwadi.")
        scope = "teacher"
        teachers = [teacher]
    elif anganwadi_id is not None:
        verify_operator_anganwadi_access(db, operator_id, anganwadi_id)
        scope = "anganwadi"
        teachers = list(
            db.scalars(
                select(Teacher).where(
                    Teacher.anganwadi_id == anganwadi_id,
                    Teacher.is_active.is_(True),
                )
            ).all()
        )
    else:
        scope = "all"
        teachers = list(
            db.scalars(
                select(Teacher)
                .join(Anganwadi, Anganwadi.id == Teacher.anganwadi_id)
                .where(
                    Anganwadi.is_active.is_(True),
                    Teacher.is_active.is_(True),
                )
            ).all()
        )

    now = datetime.now(timezone.utc)
    teachers_updated = 0
    abandoned_cycles_count = 0
    preserved_completed_cycles_count = 0
    new_sequence_numbers: dict[str, int] = {}

    for teacher in teachers:
        current_cycles = list(
            db.scalars(
                select(AssessmentCycle).where(
                    AssessmentCycle.teacher_id == teacher.id,
                    AssessmentCycle.sequence_no == teacher.current_sequence_no,
                )
            ).all()
        )
        if not current_cycles:
            new_sequence_numbers[str(teacher.id)] = teacher.current_sequence_no
            continue

        incomplete_cycle_ids: list[uuid.UUID] = []
        for cycle in current_cycles:
            if cycle.status == "COMPLETED":
                preserved_completed_cycles_count += 1
            elif cycle.status in ("OPEN", "PRE_COMPLETED"):
                cycle.status = "ABANDONED"
                cycle.updated_at = now
                incomplete_cycle_ids.append(cycle.id)
                abandoned_cycles_count += 1

        if incomplete_cycle_ids:
            open_sessions = db.scalars(
                select(AssessmentSession).where(
                    AssessmentSession.cycle_id.in_(incomplete_cycle_ids),
                    AssessmentSession.status == "IN_PROGRESS",
                )
            ).all()
            for session in open_sessions:
                session.status = "ABANDONED"
                session.completed_at = now

        teacher.current_sequence_no += 1
        teachers_updated += 1
        new_sequence_numbers[str(teacher.id)] = teacher.current_sequence_no

    db.commit()
    return StartNewSequenceResponse(
        scope=scope,
        teachers_updated=teachers_updated,
        abandoned_cycles_count=abandoned_cycles_count,
        preserved_completed_cycles_count=preserved_completed_cycles_count,
        new_sequence_numbers=new_sequence_numbers,
    )


def get_assessment_cycle(
    db: Session,
    operator_id: uuid.UUID,
    cycle_id: uuid.UUID,
) -> AssessmentCycleDto:
    """Retrieve a cycle after verifying operator scope."""
    cycle = db.get(AssessmentCycle, cycle_id)
    if cycle is None:
        raise AssessmentNotFoundError("Assessment cycle not found.")
    verify_operator_anganwadi_access(db, operator_id, cycle.anganwadi_id)
    return _cycle_to_dto(db, cycle)


def create_assessment_session(
    db: Session,
    operator_id: uuid.UUID,
    cycle_id: uuid.UUID,
    stage: str,
) -> AssessmentSessionDto:
    """Create a PRE or POST session with an individualized, balanced question set."""
    cycle = db.get(AssessmentCycle, cycle_id)
    if cycle is None:
        raise AssessmentNotFoundError("Assessment cycle not found.")
    verify_operator_anganwadi_access(db, operator_id, cycle.anganwadi_id)

    if cycle.status in ("COMPLETED", "ABANDONED"):
        raise AssessmentConflictError(f"Cannot create session for cycle in status {cycle.status}.")

    existing = db.scalar(
        select(AssessmentSession).where(
            AssessmentSession.cycle_id == cycle_id,
            AssessmentSession.stage == stage,
        )
    )
    if existing is not None:
        if existing.status == "IN_PROGRESS":
            return AssessmentSessionDto.model_validate(existing)
        raise AssessmentConflictError(
            f"{stage} session already exists for this cycle with status {existing.status}."
        )

    excluded_question_ids: set[uuid.UUID] = set()
    if stage == "POST":
        pre_session = db.scalar(
            select(AssessmentSession).where(
                AssessmentSession.cycle_id == cycle_id,
                AssessmentSession.stage == "PRE",
            )
        )
        if pre_session is None or pre_session.status != "COMPLETED":
            raise AssessmentConflictError("POST session requires a COMPLETED PRE session.")

        excluded_question_ids = set(
            db.scalars(
                select(AssessmentSessionQuestion.question_id).where(
                    AssessmentSessionQuestion.session_id == pre_session.id
                )
            ).all()
        )

    bank_questions = list(
        db.scalars(
            select(Question)
            .where(Question.bank_version_id == cycle.bank_version_id)
            .order_by(Question.sequence_no)
        ).all()
    )
    eligible = [q for q in bank_questions if q.id not in excluded_question_ids]
    if not eligible:
        raise AssessmentConflictError("No eligible questions available for this session.")

    selected = _select_balanced_questions(
        eligible,
        target_count=get_settings().session_question_count,
    )

    session = AssessmentSession(
        cycle_id=cycle_id,
        stage=stage,
        status="IN_PROGRESS",
        question_selection_version=SELECTION_ALGORITHM_VERSION,
    )
    db.add(session)
    db.flush()

    for idx, question in enumerate(selected, start=1):
        db.add(
            AssessmentSessionQuestion(
                session_id=session.id,
                question_id=question.id,
                sequence_no=idx,
                selection_metadata={
                    "topic": question.topic,
                    "difficulty_level": question.difficulty_level,
                    "selection_version": SELECTION_ALGORITHM_VERSION,
                },
            )
        )

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(
            select(AssessmentSession).where(
                AssessmentSession.cycle_id == cycle_id,
                AssessmentSession.stage == stage,
            )
        )
        if existing is not None and existing.status == "IN_PROGRESS":
            return AssessmentSessionDto.model_validate(existing)
        raise AssessmentConflictError(f"{stage} session already exists for this cycle.") from exc
    db.refresh(session)
    return AssessmentSessionDto.model_validate(session)


def get_session_questions(
    db: Session,
    operator_id: uuid.UUID,
    cycle_id: uuid.UUID,
    stage: str,
) -> list[SessionQuestionDto]:
    """Return ordered questions selected for a cycle's PRE or POST session."""
    cycle = db.get(AssessmentCycle, cycle_id)
    if cycle is None:
        raise AssessmentNotFoundError("Assessment cycle not found.")
    verify_operator_anganwadi_access(db, operator_id, cycle.anganwadi_id)

    session = db.scalar(
        select(AssessmentSession).where(
            AssessmentSession.cycle_id == cycle_id,
            AssessmentSession.stage == stage,
        )
    )
    if session is None:
        raise AssessmentNotFoundError(f"{stage} session not found for this cycle.")

    rows = db.execute(
        select(AssessmentSessionQuestion, Question)
        .join(Question, Question.id == AssessmentSessionQuestion.question_id)
        .where(AssessmentSessionQuestion.session_id == session.id)
        .order_by(AssessmentSessionQuestion.sequence_no)
    ).all()

    total = len(rows)
    return [
        SessionQuestionDto(
            question_id=question.id,
            sequence_no=sq.sequence_no,
            question_count=total,
            prompt_kn=question.prompt_kn,
            prompt_audio_url=_resolve_prompt_audio_url(question.prompt_audio_asset_key),
        )
        for sq, question in rows
    ]


def get_next_session_question(
    db: Session,
    operator_id: uuid.UUID,
    session_id: uuid.UUID,
) -> SessionQuestionDto:
    """Return the next ordered question in the session."""
    session = db.get(AssessmentSession, session_id)
    if session is None:
        raise AssessmentNotFoundError("Assessment session not found.")

    cycle = db.get(AssessmentCycle, session.cycle_id)
    if cycle is None:
        raise AssessmentNotFoundError("Assessment cycle not found.")
    verify_operator_anganwadi_access(db, operator_id, cycle.anganwadi_id)

    if session.status != "IN_PROGRESS":
        raise AssessmentConflictError(f"Session is not in progress (status={session.status}).")

    rows = db.execute(
        select(AssessmentSessionQuestion, Question)
        .join(Question, Question.id == AssessmentSessionQuestion.question_id)
        .where(AssessmentSessionQuestion.session_id == session.id)
        .order_by(AssessmentSessionQuestion.sequence_no)
    ).all()

    if not rows:
        raise AssessmentNotFoundError("No questions found for session.")

    answered_ids = set(
        db.scalars(
            select(AssessmentResponse.question_id).where(
                AssessmentResponse.session_id == session.id
            )
        ).all()
    )
    remaining = [(sq, q) for sq, q in rows if q.id not in answered_ids]
    if not remaining:
        raise AssessmentConflictError("All questions in this session already have saved responses.")

    sq, question = remaining[0]
    return SessionQuestionDto(
        question_id=question.id,
        sequence_no=sq.sequence_no,
        question_count=len(rows),
        prompt_kn=question.prompt_kn,
        prompt_audio_url=_resolve_prompt_audio_url(question.prompt_audio_asset_key),
    )


def complete_assessment_session(
    db: Session,
    operator_id: uuid.UUID,
    session_id: uuid.UUID,
    allow_exceptions: bool = True,
) -> AssessmentSessionDto:
    """Mark an IN_PROGRESS session as COMPLETED and advance the parent cycle status."""
    session = db.get(AssessmentSession, session_id)
    if session is None:
        raise AssessmentNotFoundError("Assessment session not found.")

    cycle = db.get(AssessmentCycle, session.cycle_id)
    if cycle is None:
        raise AssessmentNotFoundError("Assessment cycle not found.")
    verify_operator_anganwadi_access(db, operator_id, cycle.anganwadi_id)

    if session.status == "ABANDONED":
        raise AssessmentConflictError("Cannot complete an abandoned session.")

    if session.status != "COMPLETED":
        if not allow_exceptions:
            selected_ids = set(
                db.scalars(
                    select(AssessmentSessionQuestion.question_id).where(
                        AssessmentSessionQuestion.session_id == session.id
                    )
                ).all()
            )
            answered_ids = set(
                db.scalars(
                    select(AssessmentResponse.question_id).where(
                        AssessmentResponse.session_id == session.id
                    )
                ).all()
            )
            if selected_ids - answered_ids:
                raise AssessmentConflictError(
                    "Cannot complete session with unanswered questions when allow_exceptions is false."
                )
        session.status = "COMPLETED"
        session.completed_at = datetime.now(timezone.utc)
        if session.stage == "PRE" and cycle.status == "OPEN":
            cycle.status = "PRE_COMPLETED"
        elif session.stage == "POST":
            cycle.status = "COMPLETED"
        db.commit()
        db.refresh(session)

    return AssessmentSessionDto.model_validate(session)
