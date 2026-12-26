from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    InvalidTokenError,
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
    verify_google_id_token,
)
from app.models.operator import Operator, RefreshToken
from app.schemas.auth import TokenResponse


class OperatorNotAuthorizedError(Exception):
    """Raised when an operator account has been deactivated."""


def _issue_token_pair(db: Session, operator: Operator) -> TokenResponse:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    raw_refresh = generate_refresh_token()
    refresh_row = RefreshToken(
        operator_id=operator.id,
        token_hash=hash_refresh_token(raw_refresh),
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(refresh_row)
    db.commit()

    access_token = create_access_token(subject=str(operator.id))
    return TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        token_type="Bearer",
        expires_in=settings.access_token_expire_minutes * 60,
    )


def authenticate_google_operator(db: Session, raw_id_token: str) -> TokenResponse:
    """Verify Google ID token, auto-provision operator if new, and issue access + refresh tokens."""
    identity = verify_google_id_token(raw_id_token)
    now = datetime.now(timezone.utc)

    operator = db.scalar(
        select(Operator).where(Operator.google_sub == identity.sub)
    )
    if operator is None:
        operator = db.scalar(
            select(Operator).where(Operator.email == identity.email)
        )

    if operator is None:
        operator = Operator(
            email=identity.email,
            google_sub=identity.sub,
            display_name=identity.name,
            is_active=True,
            last_login_at=now,
        )
        db.add(operator)
        db.commit()
        db.refresh(operator)
    else:
        if not operator.is_active:
            raise OperatorNotAuthorizedError("Operator account is inactive.")
        if operator.google_sub is None:
            operator.google_sub = identity.sub
        if operator.display_name is None and identity.name:
            operator.display_name = identity.name
        operator.last_login_at = now
        db.commit()

    return _issue_token_pair(db=db, operator=operator)


def refresh_operator_session(db: Session, raw_refresh_token: str) -> TokenResponse:
    """Validate and rotate a refresh token, returning a fresh access + refresh token pair."""
    token_hash = hash_refresh_token(raw_refresh_token)
    token_row = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    )
    if token_row is None:
        raise InvalidTokenError("Invalid refresh token.")

    now = datetime.now(timezone.utc)
    if token_row.revoked_at is not None:
        # Reuse of a revoked token indicates possible theft; revoke all active tokens for operator.
        db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.operator_id == token_row.operator_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        db.commit()
        raise InvalidTokenError("Refresh token has been revoked.")

    expires_at = token_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        token_row.revoked_at = now
        db.commit()
        raise InvalidTokenError("Refresh token has expired.")

    operator = db.get(Operator, token_row.operator_id)
    if operator is None or not operator.is_active:
        token_row.revoked_at = now
        db.commit()
        raise OperatorNotAuthorizedError("Operator account is inactive or not found.")

    token_row.revoked_at = now
    return _issue_token_pair(db=db, operator=operator)


def revoke_refresh_token(db: Session, raw_refresh_token: str) -> None:
    """Revoke a refresh token on operator logout (idempotent)."""
    token_hash = hash_refresh_token(raw_refresh_token)
    token_row = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    )
    if token_row is not None and token_row.revoked_at is None:
        token_row.revoked_at = datetime.now(timezone.utc)
        db.commit()
