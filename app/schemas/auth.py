from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class GoogleLoginRequest(BaseModel):
    """Request payload containing the Google Sign-In ID token from Android."""

    id_token: str = Field(min_length=1)


class RefreshTokenRequest(BaseModel):
    """Request payload containing a refresh token for rotation or revocation."""

    refresh_token: str = Field(min_length=1)


class TokenResponse(BaseModel):
    """Bearer access token and refresh token returned after authentication."""

    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int


class OperatorProfile(BaseModel):
    """Authenticated operator profile returned by /api/v1/me."""

    id: UUID
    email: str
    display_name: str | None = None
    is_active: bool
    last_login_at: datetime | None = None

    model_config = {"from_attributes": True}
