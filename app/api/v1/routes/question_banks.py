from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_operator
from app.db.session import get_db
from app.models.operator import Operator
from app.schemas.question_bank import ActiveQuestionBankDto
from app.services.question_bank_service import (
    ActiveQuestionBankNotFoundError,
    get_active_question_bank,
)

router = APIRouter(tags=["question-banks"])


@router.get("/question-banks/active", response_model=ActiveQuestionBankDto)
def read_active_question_bank(
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> ActiveQuestionBankDto:
    """Return the globally active published question bank without expected answers."""
    _ = current_operator
    try:
        return get_active_question_bank(db=db)
    except ActiveQuestionBankNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
