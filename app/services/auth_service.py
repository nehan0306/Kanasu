from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, verify_google_id_token
from app.models.operator import Operator
from app.schemas.auth import TokenResponse


class OperatorNotAuthorizedError(Exception):
    """Raised when a Google account is not an active allowlisted operator."""


def authenticate_google_operator(db: Session, raw_id_token: str) -> TokenResponse:
    """Verify Google ID token, check operator allowlist, and issue a Bearer JWT."""
    identity = verify_google_id_token(raw_id_token)

    operator = db.scalar(
        select(Operator).where(Operator.google_sub == identity.sub)
    )
    if operator is None:
        operator = db.scalar(
            select(Operator).where(Operator.email == identity.email)
        )

    if operator is None or not operator.is_active:
        raise OperatorNotAuthorizedError("Operator account is not authorized or is inactive.")

    if operator.google_sub is None:
        operator.google_sub = identity.sub
    if operator.display_name is None and identity.name:
        operator.display_name = identity.name
    operator.last_login_at = datetime.now(timezone.utc)
    db.commit()

    settings = get_settings()
    token = create_access_token(subject=str(operator.id))
    return TokenResponse(
        access_token=token,
        token_type="Bearer",
        expires_in=settings.access_token_expire_minutes * 60,
    )
