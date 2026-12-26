import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from passlib.context import CryptContext

from app.core.config import get_settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


@dataclass(frozen=True)
class GoogleIdentity:
    """Verified identity claims extracted from a Google ID token."""

    sub: str
    email: str
    name: str | None = None


class InvalidTokenError(Exception):
    """Raised when a Google ID token or backend JWT is invalid or expired."""


class AuthConfigurationError(Exception):
    """Raised when required authentication configuration is missing."""


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against its stored hash."""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Hash a password for secure storage."""
    return pwd_context.hash(password)


def create_access_token(subject: str, expires_delta: timedelta | None = None) -> str:
    """Create a signed, short-lived JWT access token."""
    settings = get_settings()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    payload: dict[str, Any] = {"sub": subject, "exp": expire}
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> str:
    """Decode and validate a backend JWT access token, returning its subject."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.algorithm],
            options={"require": ["sub", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError("Invalid or expired access token.") from exc

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise InvalidTokenError("Invalid token subject.")
    return subject


def verify_google_id_token(raw_id_token: str) -> GoogleIdentity:
    """Verify a Google Sign-In ID token against our configured Google OAuth client ID."""
    settings = get_settings()
    if not settings.google_client_id:
        raise AuthConfigurationError("GOOGLE_CLIENT_ID is not configured.")

    try:
        claims = google_id_token.verify_oauth2_token(
            raw_id_token,
            google_requests.Request(),
            audience=settings.google_client_id,
        )
    except Exception as exc:
        raise InvalidTokenError("Invalid or expired Google ID token.") from exc

    if not claims.get("email_verified"):
        raise InvalidTokenError("Google account email is not verified.")

    sub = claims.get("sub")
    email = claims.get("email")
    if not isinstance(sub, str) or not sub or not isinstance(email, str) or not email:
        raise InvalidTokenError("Google ID token is missing required identity claims.")

    name = claims.get("name")
    return GoogleIdentity(
        sub=sub,
        email=email.strip().lower(),
        name=name.strip() if isinstance(name, str) and name.strip() else None,
    )


def generate_refresh_token() -> str:
    """Generate a cryptographically random opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Hash a raw refresh token using SHA-256 for database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
