from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.question_bank import Question, QuestionBankVersion
from app.schemas.question_bank import ActiveQuestionBankDto, QuestionDto


class ActiveQuestionBankNotFoundError(Exception):
    """Raised when no published question bank version is available."""


def get_active_question_bank_version(
    db: Session,
    bank_key: str = "COMMON_LITERACY",
) -> QuestionBankVersion:
    """Return the active PUBLISHED question bank version or raise ActiveQuestionBankNotFoundError."""
    bank = db.scalar(
        select(QuestionBankVersion).where(
            QuestionBankVersion.bank_key == bank_key,
            QuestionBankVersion.status == "PUBLISHED",
        )
    )
    if bank is None:
        raise ActiveQuestionBankNotFoundError("No active published question bank version found.")
    return bank


def get_active_question_bank(
    db: Session,
    bank_key: str = "COMMON_LITERACY",
) -> ActiveQuestionBankDto:
    """Return the active published question bank and its ordered questions (without expected answers)."""
    bank = get_active_question_bank_version(db=db, bank_key=bank_key)
    questions = db.scalars(
        select(Question)
        .where(Question.bank_version_id == bank.id)
        .order_by(Question.sequence_no)
    ).all()
    return ActiveQuestionBankDto(
        id=bank.id,
        bank_key=bank.bank_key,
        version_label=bank.version_label,
        status=bank.status,
        published_at=bank.published_at,
        questions=[QuestionDto.model_validate(q) for q in questions],
    )
