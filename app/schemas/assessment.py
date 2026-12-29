from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class CreateCycleRequest(BaseModel):
    """Request payload to start an assessment cycle."""

    anganwadi_id: UUID
    teacher_id: UUID
    child_id: UUID


class AssessmentCycleDto(BaseModel):
    """Assessment cycle schema matching frontend AssessmentCycleDto."""

    id: UUID
    child_id: UUID
    teacher_id: UUID
    anganwadi_id: UUID
    bank_version_id: UUID
    question_bank_version: str | None = None
    operator_id: UUID
    sequence_no: int = 1
    status: str
    created_at: datetime
    updated_at: datetime | None = None


class StartNewSequenceRequest(BaseModel):
    """Optional scope to start a new assessment sequence (omit both for all centres/teachers)."""

    anganwadi_id: UUID | None = None
    teacher_id: UUID | None = None


class StartNewSequenceResponse(BaseModel):
    """Summary of sequence advancement and abandoned incomplete cycles."""

    scope: Literal["teacher", "anganwadi", "all"]
    teachers_updated: int
    abandoned_cycles_count: int
    preserved_completed_cycles_count: int
    new_sequence_numbers: dict[str, int]


class CreateSessionRequest(BaseModel):
    """Request payload to create a PRE or POST session."""

    stage: Literal["PRE", "POST"]


class AssessmentSessionDto(BaseModel):
    """Assessment session schema matching frontend AssessmentSessionDto."""

    id: UUID
    cycle_id: UUID
    stage: str
    status: str
    question_selection_version: str = "v1"
    started_at: datetime
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}


class SessionQuestionDto(BaseModel):
    """Ordered question prompt returned for a session (never includes expected answers)."""

    question_id: UUID
    sequence_no: int
    question_count: int
    prompt_kn: str
    prompt_audio_url: str | None = None


class CompleteSessionRequest(BaseModel):
    """Request payload to mark a session complete."""

    allow_exceptions: bool = True
