from pydantic import BaseModel


class HealthStatus(BaseModel):
    """Health check response schema."""

    status: str
    environment: str
    database: str | None = None
