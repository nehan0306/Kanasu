from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class QuestionDto(BaseModel):
    """Public question schema (excludes expected_answers_json)."""

    id: UUID
    question_code: str
    topic: str
    difficulty_level: str
    prompt_kn: str
    answer_type: str
    prompt_audio_asset_key: str | None = None

    model_config = {"from_attributes": True}


class ActiveQuestionBankDto(BaseModel):
    """Active published question bank schema matching frontend ActiveQuestionBankDto."""

    id: UUID
    bank_key: str
    version_label: str
    status: str
    published_at: datetime | None = None
    questions: list[QuestionDto] = []
