from collections.abc import Generator
from datetime import datetime, timezone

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
from app.models.question_bank import Question, QuestionBankVersion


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


def _seed_assessment_context(db_session: Session):
    op = Operator(email="op@example.com", is_active=True)
    awc = Anganwadi(code="AWC-01", name="Centre 01", is_active=True)
    other_awc = Anganwadi(code="AWC-02", name="Centre 02", is_active=True)
    bank = QuestionBankVersion(
        bank_key="COMMON_LITERACY",
        version_label="v1",
        status="PUBLISHED",
        published_at=datetime.now(timezone.utc),
    )
    db_session.add_all([op, awc, other_awc, bank])
    db_session.flush()

    teacher = Teacher(
        anganwadi_id=awc.id, external_code="T1", display_name="Teacher One", is_active=True
    )
    other_teacher = Teacher(
        anganwadi_id=other_awc.id,
        external_code="T2",
        display_name="Other Centre Teacher",
        is_active=True,
    )
    db_session.add_all([teacher, other_teacher])
    db_session.flush()

    child = Child(teacher_id=teacher.id, external_code="C1", display_name="Child One", is_active=True)
    db_session.add(child)
    db_session.flush()

    topics = ["colours", "shapes", "animals", "common_objects"]
    seq = 1
    for topic in topics:
        for idx, diff in enumerate(["EASY", "EASY", "MEDIUM", "MEDIUM"], start=1):
            db_session.add(
                Question(
                    bank_version_id=bank.id,
                    question_code=f"{topic[:3].upper()}-{idx}",
                    sequence_no=seq,
                    topic=topic,
                    difficulty_level=diff,
                    prompt_kn=f"ಪ್ರಶ್ನೆ {seq}",
                    answer_type="SPOKEN_WORD",
                    expected_answers_json={"accepted": ["ಉತ್ತರ"]},
                    prompt_audio_asset_key=f"prompts/v1/q_{seq}.m4a",
                )
            )
            seq += 1

    db_session.commit()
    return op, awc, teacher, other_teacher, child, bank


def _auth_headers(operator: Operator) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(subject=str(operator.id))}"}


def test_cycle_validates_assignments_and_pre_post_use_disjoint_questions(
    client: TestClient,
    db_session: Session,
) -> None:
    op, awc, teacher, other_teacher, child, bank = _seed_assessment_context(db_session)
    headers = _auth_headers(op)

    # Mismatched teacher assignment is rejected
    bad_cycle = client.post(
        "/api/v1/assessment-cycles",
        headers=headers,
        json={
            "anganwadi_id": str(awc.id),
            "teacher_id": str(other_teacher.id),
            "child_id": str(child.id),
        },
    )
    assert bad_cycle.status_code == 400

    # Valid cycle locks active bank version
    cycle_res = client.post(
        "/api/v1/assessment-cycles",
        headers=headers,
        json={
            "anganwadi_id": str(awc.id),
            "teacher_id": str(teacher.id),
            "child_id": str(child.id),
        },
    )
    assert cycle_res.status_code == 201
    cycle = cycle_res.json()
    assert cycle["bank_version_id"] == str(bank.id)
    assert cycle["question_bank_version"] == "v1"
    assert cycle["status"] == "OPEN"

    # Cannot start POST before PRE is completed
    post_early = client.post(
        f"/api/v1/assessment-cycles/{cycle['id']}/sessions",
        headers=headers,
        json={"stage": "POST"},
    )
    assert post_early.status_code == 409

    # Create PRE session
    pre_res = client.post(
        f"/api/v1/assessment-cycles/{cycle['id']}/sessions",
        headers=headers,
        json={"stage": "PRE"},
    )
    assert pre_res.status_code == 201
    pre_session = pre_res.json()
    assert pre_session["stage"] == "PRE"
    assert pre_session["status"] == "IN_PROGRESS"

    # Duplicate PRE session returns 409
    assert (
        client.post(
            f"/api/v1/assessment-cycles/{cycle['id']}/sessions",
            headers=headers,
            json={"stage": "PRE"},
        ).status_code
        == 409
    )

    pre_questions = client.get(
        f"/api/v1/assessment-cycles/{cycle['id']}/sessions/PRE/questions",
        headers=headers,
    )
    assert pre_questions.status_code == 200
    pre_q_list = pre_questions.json()
    assert len(pre_q_list) == 2
    assert [q["sequence_no"] for q in pre_q_list] == [1, 2]
    assert pre_q_list[0]["prompt_audio_url"].startswith(("http://", "https://"))

    next_q = client.get(f"/api/v1/sessions/{pre_session['id']}/questions/next", headers=headers)
    assert next_q.status_code == 200
    assert next_q.json()["question_id"] == pre_q_list[0]["question_id"]

    # Complete PRE session -> cycle becomes PRE_COMPLETED
    comp_pre = client.post(f"/api/v1/sessions/{pre_session['id']}/complete", headers=headers)
    assert comp_pre.status_code == 200
    assert comp_pre.json()["status"] == "COMPLETED"
    assert (
        client.get(f"/api/v1/assessment-cycles/{cycle['id']}", headers=headers).json()["status"]
        == "PRE_COMPLETED"
    )

    # Create POST session -> receives completely different questions from PRE
    post_res = client.post(
        f"/api/v1/assessment-cycles/{cycle['id']}/sessions",
        headers=headers,
        json={"stage": "POST"},
    )
    assert post_res.status_code == 201
    post_session = post_res.json()

    post_questions = client.get(
        f"/api/v1/assessment-cycles/{cycle['id']}/sessions/POST/questions",
        headers=headers,
    )
    assert post_questions.status_code == 200
    post_q_list = post_questions.json()
    assert len(post_q_list) == 2

    pre_ids = {q["question_id"] for q in pre_q_list}
    post_ids = {q["question_id"] for q in post_q_list}
    assert pre_ids.isdisjoint(post_ids)

    # Complete POST session -> cycle becomes COMPLETED
    comp_post = client.post(f"/api/v1/sessions/{post_session['id']}/complete", headers=headers)
    assert comp_post.status_code == 200
    assert (
        client.get(f"/api/v1/assessment-cycles/{cycle['id']}", headers=headers).json()["status"]
        == "COMPLETED"
    )
