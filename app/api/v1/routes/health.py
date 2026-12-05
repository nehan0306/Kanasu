from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.db.session import check_db_connection
from app.schemas.health import HealthStatus

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", response_model=HealthStatus)
def liveness() -> HealthStatus:
    """Liveness probe confirming the API process is running."""
    settings = get_settings()
    return HealthStatus(status="ok", environment=settings.app_env)


@router.get("/ready", response_model=HealthStatus)
def readiness() -> HealthStatus | JSONResponse:
    """Readiness probe verifying PostgreSQL connectivity."""
    settings = get_settings()
    try:
        check_db_connection()
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=HealthStatus(
                status="unavailable",
                environment=settings.app_env,
                database="unreachable",
            ).model_dump(),
        )
    return HealthStatus(
        status="ok",
        environment=settings.app_env,
        database="ok",
    )
