import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.directory import Anganwadi, Child, Teacher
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


def _auth_headers(operator: Operator) -> dict[str, str]:
    token = create_access_token(subject=str(operator.id))
    return {"Authorization": f"Bearer {token}"}


def test_directory_lookup_filters_active_records_and_handles_missing_ids(
    client: TestClient,
    db_session: Session,
) -> None:
    op = Operator(email="op1@example.com", is_active=True)
    active_awc = Anganwadi(code="AWC-01", name="Active Centre", is_active=True)
    inactive_awc = Anganwadi(code="AWC-02", name="Inactive Centre", is_active=False)
    db_session.add_all([op, active_awc, inactive_awc])
    db_session.flush()

    active_teacher = Teacher(
        anganwadi_id=active_awc.id,
        external_code="T1",
        display_name="Active Teacher",
        is_active=True,
    )
    inactive_teacher = Teacher(
        anganwadi_id=active_awc.id,
        external_code="T2",
        display_name="Inactive Teacher",
        is_active=False,
    )
    db_session.add_all([active_teacher, inactive_teacher])
    db_session.flush()

    child_active = Child(
        teacher_id=active_teacher.id,
        external_code="C1",
        display_name="Child One",
        is_active=True,
    )
    child_inactive = Child(
        teacher_id=active_teacher.id,
        external_code="C2",
        display_name="Child Two",
        is_active=False,
    )
    db_session.add_all([child_active, child_inactive])
    db_session.commit()

    headers = _auth_headers(op)

    awc_res = client.get("/api/v1/anganwadis", headers=headers)
    assert awc_res.status_code == 200
    assert [a["code"] for a in awc_res.json()] == ["AWC-01"]

    teachers_res = client.get(f"/api/v1/anganwadis/{active_awc.id}/teachers", headers=headers)
    assert teachers_res.status_code == 200
    assert [t["display_name"] for t in teachers_res.json()] == ["Active Teacher"]

    children_res = client.get(f"/api/v1/teachers/{active_teacher.id}/children", headers=headers)
    assert children_res.status_code == 200
    assert [c["display_name"] for c in children_res.json()] == ["Child One"]
    assert children_res.json()[0]["anganwadi_id"] == str(active_awc.id)

    # Missing IDs return 404
    assert client.get(f"/api/v1/anganwadis/{uuid.uuid4()}/teachers", headers=headers).status_code == 404
    assert client.get(f"/api/v1/teachers/{uuid.uuid4()}/children", headers=headers).status_code == 404
