from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    if settings.app_env == "production" and (
        len(settings.secret_key) < 32 or "change-me" in settings.secret_key
    ):
        raise RuntimeError(
            "SECRET_KEY must be at least 32 characters and not a default placeholder in production."
        )
    configure_logging(debug=settings.debug)

    docs_url = None if settings.app_env == "production" else "/docs"
    redoc_url = None if settings.app_env == "production" else "/redoc"
    openapi_url = None if settings.app_env == "production" else "/openapi.json"

    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
    )
    application.include_router(api_router, prefix=settings.api_v1_prefix)
    return application


app = create_app()
