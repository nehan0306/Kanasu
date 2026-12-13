from collections.abc import Generator
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.security import create_access_token
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.assessment import (
    AssessmentCycle,
    AssessmentSession,
    AssessmentSessionQuestion,
)
from app.models.directory import (
    Anganwadi,
    Child,
    ChildTeacherAssignment,
    OperatorAnganwadiAssignment,
    Teacher,
    TeacherAnganwadiAssignment,
)
from app.models.operator import Operator
from app.models.question_bank import Question, QuestionBankVersion
from app.models.response import AssessmentResponse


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


def _create_evaluated_cycle(
    db: Session,
    op: Operator,
    awc: Anganwadi,
    teacher: Teacher,
    child: Child,
    bank: QuestionBankVersion,
    q_pre: Question,
    q_post: Question,
    pre_score: float,
    post_score: float,
) -> AssessmentCycle:
    cycle = AssessmentCycle(
        child_id=child.id,
        teacher_id=teacher.id,
        anganwadi_id=awc.id,
        bank_version_id=bank.id,
        operator_id=op.id,
        status="COMPLETED",
    )
    db.add(cycle)
    db.flush()

    pre_sess = AssessmentSession(cycle_id=cycle.id, stage="PRE", status="COMPLETED")
    post_sess = AssessmentSession(cycle_id=cycle.id, stage="POST", status="COMPLETED")
    db.add_all([pre_sess, post_sess])
    db.flush()

    db.add_all(
        [
            AssessmentSessionQuestion(session_id=pre_sess.id, question_id=q_pre.id, sequence_no=1),
            AssessmentSessionQuestion(session_id=post_sess.id, question_id=q_post.id, sequence_no=1),
            AssessmentResponse(
                session_id=pre_sess.id,
                question_id=q_pre.id,
                capture_status="CAPTURED",
                evaluation_status="COMPLETED",
                transcript_kn="ಉತ್ತರ",
                score=pre_score,
            ),
            AssessmentResponse(
                session_id=post_sess.id,
                question_id=q_post.id,
                capture_status="CAPTURED",
                evaluation_status="COMPLETED",
                transcript_kn="ಉತ್ತರ",
                score=post_score,
            ),
        ]
    )
    db.flush()
    return cycle


def test_child_results_and_teacher_rankings_eligibility(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    today = date.today()
    op = Operator(email="op@example.com", is_active=True)
    awc = Anganwadi(code="AWC-01", name="Centre 01", is_active=True)
    t_high = Teacher(external_code="T1", display_name="High Progress Teacher", is_active=True)
    t_low_sample = Teacher(external_code="T2", display_name="Low Sample Teacher", is_active=True)
    bank = QuestionBankVersion(
        bank_key="COMMON_LITERACY",
        version_label="v1",
        status="PUBLISHED",
        published_at=datetime.now(timezone.utc),
    )
    db_session.add_all([op, awc, t_high, t_low_sample, bank])
    db_session.flush()

    db_session.add_all(
        [
            OperatorAnganwadiAssignment(operator_id=op.id, anganwadi_id=awc.id),
            TeacherAnganwadiAssignment(teacher_id=t_high.id, anganwadi_id=awc.id, start_date=today),
            TeacherAnganwadiAssignment(teacher_id=t_low_sample.id, anganwadi_id=awc.id, start_date=today),
        ]
    )

    q_pre = Question(
        bank_version_id=bank.id,
        question_code="Q1",
        sequence_no=1,
        topic="colours",
        difficulty_level="EASY",
        prompt_kn="ಪ್ರಶ್ನೆ 1",
        answer_type="SPOKEN_WORD",
        expected_answers_json={"accepted": ["ಕೆಂಪು"]},
    )
    q_post = Question(
        bank_version_id=bank.id,
        question_code="Q2",
        sequence_no=2,
        topic="colours",
        difficulty_level="EASY",
        prompt_kn="ಪ್ರಶ್ನೆ 2",
        answer_type="SPOKEN_WORD",
        expected_answers_json={"accepted": ["ನೀಲಿ"]},
    )
    db_session.add_all([q_pre, q_post])
    db_session.flush()

    # Give t_high 2 eligible children, t_low_sample 1 child
    c1 = Child(external_code="C1", display_name="Child 1", is_active=True)
    c2 = Child(external_code="C2", display_name="Child 2", is_active=True)
    c3 = Child(external_code="C3", display_name="Child 3", is_active=True)
    db_session.add_all([c1, c2, c3])
    db_session.flush()
    db_session.add_all(
        [
            ChildTeacherAssignment(child_id=c1.id, teacher_id=t_high.id, start_date=today),
            ChildTeacherAssignment(child_id=c2.id, teacher_id=t_high.id, start_date=today),
            ChildTeacherAssignment(child_id=c3.id, teacher_id=t_low_sample.id, start_date=today),
        ]
    )

    cycle1 = _create_evaluated_cycle(db_session, op, awc, t_high, c1, bank, q_pre, q_post, 0.0, 1.0)
    _create_evaluated_cycle(db_session, op, awc, t_high, c2, bank, q_pre, q_post, 0.0, 1.0)
    _create_evaluated_cycle(db_session, op, awc, t_low_sample, c3, bank, q_pre, q_post, 0.0, 1.0)
    db_session.commit()

    # Override min_eligible_children=2 for test clarity
    monkeypatch.setattr(
        "app.services.report_service.get_settings",
        lambda: Settings(min_eligible_children=2, scoring_version="v1.0"),
    )

    headers = {"Authorization": f"Bearer {create_access_token(subject=str(op.id))}"}

    # Child cycle results
    res = client.get(f"/api/v1/assessment-cycles/{cycle1.id}/results", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["pre_score"] == 0.0
    assert body["post_score"] == 100.0
    assert body["improvement"] == 100.0
    assert body["correct_count"] == 1
    assert body["incorrect_count"] == 1
    assert len(body["outcomes"]) == 2

    # Teacher rankings: t_high is rank 1, t_low_sample is ineligible with rank=None
    rank_res = client.get("/api/v1/reports/teachers/rankings?period=quarterly", headers=headers)
    assert rank_res.status_code == 200
    rankings = rank_res.json()
    assert len(rankings) == 2

    ranked = rankings[0]
    assert ranked["teacher_id"] == str(t_high.id)
    assert ranked["eligible"] is True
    assert ranked["rank"] == 1
    assert ranked["overall_score"] == 100.0
    assert ranked["eligible_child_count"] == 2

    ineligible = rankings[1]
    assert ineligible["teacher_id"] == str(t_low_sample.id)
    assert ineligible["eligible"] is False
    assert ineligible["rank"] is None
    assert "Insufficient data" in ineligible["eligibility_reason"]

    # Teacher detail endpoint
    detail_res = client.get(f"/api/v1/reports/teachers/{t_high.id}", headers=headers)
    assert detail_res.status_code == 200
    assert detail_res.json()["rank"] == 1

    # Authorized teacher with zero cycles in period returns 200 (ineligible), not 403
    t_zero = Teacher(external_code="T3", display_name="Zero Cycle Teacher", is_active=True)
    db_session.add(t_zero)
    db_session.flush()
    db_session.add(
        TeacherAnganwadiAssignment(teacher_id=t_zero.id, anganwadi_id=awc.id, start_date=today)
    )
    db_session.commit()

    zero_res = client.get(f"/api/v1/reports/teachers/{t_zero.id}", headers=headers)
    assert zero_res.status_code == 200
    assert zero_res.json()["eligible"] is False
    assert zero_res.json()["rank"] is None
    assert zero_res.json()["eligible_child_count"] == 0
