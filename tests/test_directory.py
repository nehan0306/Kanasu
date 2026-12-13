import uuid
from collections.abc import Generator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.directory import (
    Anganwadi,
    Child,
    ChildTeacherAssignment,
    OperatorAnganwadiAssignment,
    Teacher,
    TeacherAnganwadiAssignment,
)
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


def test_directory_lookup_respects_operator_scope_and_active_assignments(
    client: TestClient,
    db_session: Session,
) -> None:
    today = date.today()
    op = Operator(email="op1@example.com", is_active=True)
    allowed_awc = Anganwadi(code="AWC-01", name="Allowed Centre", is_active=True)
    inactive_awc = Anganwadi(code="AWC-02", name="Inactive Centre", is_active=False)
    other_awc = Anganwadi(code="AWC-03", name="Other Centre", is_active=True)
    db_session.add_all([op, allowed_awc, inactive_awc, other_awc])
    db_session.flush()

    db_session.add_all(
        [
            OperatorAnganwadiAssignment(operator_id=op.id, anganwadi_id=allowed_awc.id),
            OperatorAnganwadiAssignment(operator_id=op.id, anganwadi_id=inactive_awc.id),
        ]
    )

    active_teacher = Teacher(external_code="T1", display_name="Active Teacher", is_active=True)
    former_teacher = Teacher(external_code="T2", display_name="Former Teacher", is_active=True)
    other_teacher = Teacher(external_code="T3", display_name="Other Teacher", is_active=True)
    db_session.add_all([active_teacher, former_teacher, other_teacher])
    db_session.flush()

    db_session.add_all(
        [
            TeacherAnganwadiAssignment(
                teacher_id=active_teacher.id,
                anganwadi_id=allowed_awc.id,
                start_date=today - timedelta(days=30),
                end_date=None,
            ),
            TeacherAnganwadiAssignment(
                teacher_id=former_teacher.id,
                anganwadi_id=allowed_awc.id,
                start_date=today - timedelta(days=60),
                end_date=today - timedelta(days=1),
            ),
            TeacherAnganwadiAssignment(
                teacher_id=other_teacher.id,
                anganwadi_id=other_awc.id,
                start_date=today - timedelta(days=10),
                end_date=None,
            ),
        ]
    )

    child_active = Child(external_code="C1", display_name="Child One", is_active=True)
    child_inactive = Child(external_code="C2", display_name="Child Two", is_active=False)
    db_session.add_all([child_active, child_inactive])
    db_session.flush()

    db_session.add_all(
        [
            ChildTeacherAssignment(
                child_id=child_active.id,
                teacher_id=active_teacher.id,
                start_date=today - timedelta(days=15),
                end_date=None,
            ),
            ChildTeacherAssignment(
                child_id=child_inactive.id,
                teacher_id=active_teacher.id,
                start_date=today - timedelta(days=15),
                end_date=None,
            ),
        ]
    )
    db_session.commit()

    headers = _auth_headers(op)

    awc_res = client.get("/api/v1/anganwadis", headers=headers)
    assert awc_res.status_code == 200
    assert [a["code"] for a in awc_res.json()] == ["AWC-01"]

    teachers_res = client.get(f"/api/v1/anganwadis/{allowed_awc.id}/teachers", headers=headers)
    assert teachers_res.status_code == 200
    assert [t["display_name"] for t in teachers_res.json()] == ["Active Teacher"]

    children_res = client.get(f"/api/v1/teachers/{active_teacher.id}/children", headers=headers)
    assert children_res.status_code == 200
    assert [c["display_name"] for c in children_res.json()] == ["Child One"]

    # Unauthorized centre and teacher return 403
    assert client.get(f"/api/v1/anganwadis/{other_awc.id}/teachers", headers=headers).status_code == 403
    assert client.get(f"/api/v1/teachers/{other_teacher.id}/children", headers=headers).status_code == 403

    # Missing IDs return 404
    assert client.get(f"/api/v1/anganwadis/{uuid.uuid4()}/teachers", headers=headers).status_code == 404
    assert client.get(f"/api/v1/teachers/{uuid.uuid4()}/children", headers=headers).status_code == 404
