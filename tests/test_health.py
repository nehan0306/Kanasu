from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app

client = TestClient(app)


def test_neon_database_url_auto_normalizes_to_psycopg() -> None:
    neon_url = "postgresql://user:pass@ep-demo.aws.neon.tech/neondb?sslmode=require"
    cfg = Settings(database_url=neon_url)
    assert cfg.database_url == (
        "postgresql+psycopg://user:pass@ep-demo.aws.neon.tech/neondb?sslmode=require"
    )
    legacy_cfg = Settings(database_url="postgres://user:pass@host/db")
    assert legacy_cfg.database_url == "postgresql+psycopg://user:pass@host/db"


def test_liveness_returns_ok() -> None:
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"


def test_readiness_returns_503_when_db_unreachable(monkeypatch) -> None:
    def _fail() -> bool:
        raise RuntimeError("db unavailable")

    monkeypatch.setattr("app.api.v1.routes.health.check_db_connection", _fail)

    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "unavailable"
    assert payload["database"] == "unreachable"


def test_readiness_returns_200_when_db_reachable(monkeypatch) -> None:
    monkeypatch.setattr("app.api.v1.routes.health.check_db_connection", lambda: True)

    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "ok"
