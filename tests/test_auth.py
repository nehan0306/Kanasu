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


def test_google_login_auto_provisions_new_operator(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.auth_service.verify_google_id_token",
        lambda _token: GoogleIdentity(
            sub="google-sub-999",
            email="newuser@example.com",
            name="New User",
        ),
    )

    response = client.post("/api/v1/auth/google", json={"id_token": "valid-google-token"})
    assert response.status_code == 200
    token = response.json()["access_token"]
    assert token

    me_res = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "newuser@example.com"
    assert me_res.json()["display_name"] == "New User"

    created = db_session.query(Operator).filter_by(email="newuser@example.com").one()
    assert created.google_sub == "google-sub-999"
    assert created.is_active is True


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


def test_dev_auth_test_page_loads(client: TestClient) -> None:
    res = client.get("/auth-test")
    assert res.status_code == 200
    assert "accounts.google.com/gsi/client" in res.text


def test_refresh_token_rotates_and_rejects_reuse(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.auth_service.verify_google_id_token",
        lambda _token: GoogleIdentity(
            sub="google-sub-refresh",
            email="refresh@example.com",
            name="Refresh Operator",
        ),
    )

    login_res = client.post("/api/v1/auth/google", json={"id_token": "valid-google-token"})
    assert login_res.status_code == 200
    first_refresh = login_res.json()["refresh_token"]
    assert first_refresh

    refresh_res = client.post("/api/v1/auth/refresh", json={"refresh_token": first_refresh})
    assert refresh_res.status_code == 200
    body = refresh_res.json()
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["refresh_token"] != first_refresh

    # Old refresh token cannot be reused, and reuse revokes the rotated token too
    reuse_res = client.post("/api/v1/auth/refresh", json={"refresh_token": first_refresh})
    assert reuse_res.status_code == 401

    revoked_res = client.post("/api/v1/auth/refresh", json={"refresh_token": body["refresh_token"]})
    assert revoked_res.status_code == 401


def test_refresh_rejects_inactive_operator_and_logout_revokes(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.auth_service.verify_google_id_token",
        lambda _token: GoogleIdentity(
            sub="google-sub-logout",
            email="logout@example.com",
            name="Logout Operator",
        ),
    )

    login_res = client.post("/api/v1/auth/google", json={"id_token": "valid-google-token"})
    refresh_token = login_res.json()["refresh_token"]

    logout_res = client.post("/api/v1/auth/logout", json={"refresh_token": refresh_token})
    assert logout_res.status_code == 204

    after_logout = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert after_logout.status_code == 401

    # Re-login then deactivate operator
    login_res2 = client.post("/api/v1/auth/google", json={"id_token": "valid-google-token"})
    refresh_token2 = login_res2.json()["refresh_token"]
    operator = db_session.query(Operator).filter_by(email="logout@example.com").one()
    operator.is_active = False
    db_session.commit()

    inactive_res = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token2})
    assert inactive_res.status_code == 403
