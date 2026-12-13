from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import GoogleIdentity, InvalidTokenError
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.operator import Operator


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_google_login_succeeds_for_allowlisted_operator(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = Operator(email="operator@example.com", is_active=True)
    db_session.add(operator)
    db_session.commit()

    monkeypatch.setattr(
        "app.services.auth_service.verify_google_id_token",
        lambda _token: GoogleIdentity(
            sub="google-sub-123",
            email="operator@example.com",
            name="Asha Operator",
        ),
    )

    login_res = client.post("/api/v1/auth/google", json={"id_token": "valid-google-token"})
    assert login_res.status_code == 200
    body = login_res.json()
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 1800
    assert body["access_token"]

    me_res = client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me_res.status_code == 200
    me_body = me_res.json()
    assert me_body["email"] == "operator@example.com"
    assert me_body["display_name"] == "Asha Operator"
    assert me_body["last_login_at"] is not None

    db_session.refresh(operator)
    assert operator.google_sub == "google-sub-123"


def test_google_login_rejects_non_allowlisted_email(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.auth_service.verify_google_id_token",
        lambda _token: GoogleIdentity(sub="google-sub-999", email="stranger@example.com"),
    )

    response = client.post("/api/v1/auth/google", json={"id_token": "valid-google-token"})
    assert response.status_code == 403


def test_google_login_rejects_inactive_operator(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_session.add(Operator(email="inactive@example.com", is_active=False))
    db_session.commit()

    monkeypatch.setattr(
        "app.services.auth_service.verify_google_id_token",
        lambda _token: GoogleIdentity(sub="google-sub-456", email="inactive@example.com"),
    )

    response = client.post("/api/v1/auth/google", json={"id_token": "valid-google-token"})
    assert response.status_code == 403


def test_google_login_rejects_invalid_google_token(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _fail(_token: str) -> GoogleIdentity:
        raise InvalidTokenError("bad token")

    monkeypatch.setattr("app.services.auth_service.verify_google_id_token", _fail)

    response = client.post("/api/v1/auth/google", json={"id_token": "bad-token"})
    assert response.status_code == 401


def test_me_requires_valid_bearer_token(client: TestClient) -> None:
    missing_res = client.get("/api/v1/me")
    assert missing_res.status_code == 401

    bad_res = client.get("/api/v1/me", headers={"Authorization": "Bearer invalid.jwt.token"})
    assert bad_res.status_code == 401
