from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_operator
from app.core.security import AuthConfigurationError, InvalidTokenError
from app.db.session import get_db
from app.models.operator import Operator
from app.schemas.auth import (
    GoogleLoginRequest,
    OperatorProfile,
    RefreshTokenRequest,
    TokenResponse,
)
from app.services.auth_service import (
    OperatorNotAuthorizedError,
    authenticate_google_operator,
    refresh_operator_session,
    revoke_refresh_token,
)

router = APIRouter(tags=["auth"])


@router.post("/auth/google", response_model=TokenResponse)
def google_login(
    payload: GoogleLoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate an allowlisted operator using a Google Sign-In ID token."""
    try:
        return authenticate_google_operator(db=db, raw_id_token=payload.id_token)
    except AuthConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google authentication is not configured.",
        ) from exc
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google ID token.",
        ) from exc
    except OperatorNotAuthorizedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not authorized for operator access.",
        ) from exc


@router.post("/auth/refresh", response_model=TokenResponse)
def refresh_access_token(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Exchange a valid refresh token for a fresh access token and rotated refresh token."""
    try:
        return refresh_operator_session(db=db, raw_refresh_token=payload.refresh_token)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    except OperatorNotAuthorizedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not authorized for operator access.",
        ) from exc


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout_operator(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
) -> Response:
    """Revoke a refresh token on operator sign-out."""
    revoke_refresh_token(db=db, raw_refresh_token=payload.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=OperatorProfile)
def read_current_operator(
    current_operator: Operator = Depends(get_current_operator),
) -> Operator:
    """Return the authenticated operator's profile."""
    return current_operator
