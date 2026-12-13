from uuid import UUID

from pydantic import BaseModel


class QuestionOutcomeDto(BaseModel):
    """Per-question outcome for a child's PRE or POST session."""

    question_id: UUID
    prompt_kn: str
    stage: str
    capture_status: str
    evaluation_status: str
    transcript_kn: str | None = None
    score: float | None = None


class ChildCycleResultDto(BaseModel):
    """Child-level PRE/POST results matching frontend ChildCycleResultDto."""

    cycle_id: UUID
    child_id: UUID
    child_name: str | None = None
    bank_version: str | None = None
    pre_score: float | None = None
    post_score: float | None = None
    improvement: float | None = None
    correct_count: int = 0
    incorrect_count: int = 0
    unanswered_count: int = 0
    unclear_count: int = 0
    outcomes: list[QuestionOutcomeDto] = []


class TeacherComponentScoresDto(BaseModel):
    """Normalized (0-100) weighted component scores for teacher evaluation."""

    average_improvement_score: float = 0.0
    share_improved_score: float = 0.0
    post_performance_score: float = 0.0
    completion_rate_score: float = 0.0
    consistency_score: float = 0.0


class TeacherDataQualityDto(BaseModel):
    """Data-quality indicators accompanying teacher metrics."""

    missing_response_rate: float = 0.0
    unclear_response_rate: float = 0.0


class TeacherRankingDto(BaseModel):
    """Teacher evaluation and ranking schema matching frontend TeacherRankingDto."""

    teacher_id: UUID
    teacher_name: str
    anganwadi_id: UUID
    anganwadi_name: str
    rank: int | None = None
    eligible: bool = False
    eligibility_reason: str | None = None
    overall_score: float | None = None
    component_scores: TeacherComponentScoresDto | None = None
    eligible_child_count: int = 0
    average_pre_score: float | None = None
    average_post_score: float | None = None
    average_improvement: float | None = None
    improved_count: int = 0
    unchanged_count: int = 0
    declined_count: int = 0
    completion_rate: float = 0.0
    data_quality: TeacherDataQualityDto | None = None
    period: str = "quarterly"
    scoring_version: str = "v1.0"
