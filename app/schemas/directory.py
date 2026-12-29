from uuid import UUID

from pydantic import BaseModel


class AnganwadiDto(BaseModel):
    """Anganwadi centre response schema matching frontend AnganwadiDto."""

    id: UUID
    code: str
    name: str
    district: str | None = None
    taluk: str | None = None
    is_active: bool

    model_config = {"from_attributes": True}


class TeacherDto(BaseModel):
    """Teacher response schema matching frontend TeacherDto."""

    id: UUID
    anganwadi_id: UUID
    external_code: str | None = None
    display_name: str
    is_active: bool
    current_sequence_no: int = 1


class ChildDto(BaseModel):
    """Child response schema matching frontend ChildDto."""

    id: UUID
    teacher_id: UUID
    anganwadi_id: UUID | None = None
    external_code: str | None = None
    display_name: str
    is_active: bool
    current_sequence_no: int = 1
    current_cycle_id: UUID | None = None
    current_cycle_status: str = "NOT_STARTED"
