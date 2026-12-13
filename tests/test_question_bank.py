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


def _auth_headers(operator: Operator) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(subject=str(operator.id))}"}


def test_active_question_bank_requires_auth(client: TestClient) -> None:
    assert client.get("/api/v1/question-banks/active").status_code == 401


def test_active_question_bank_returns_404_when_none_published(
    client: TestClient,
    db_session: Session,
) -> None:
    op = Operator(email="op@example.com", is_active=True)
    db_session.add(op)
    db_session.add(
        QuestionBankVersion(bank_key="COMMON_LITERACY", version_label="v1", status="DRAFT")
    )
    db_session.commit()

    response = client.get("/api/v1/question-banks/active", headers=_auth_headers(op))
    assert response.status_code == 404


def test_active_question_bank_returns_published_questions_without_expected_answers(
    client: TestClient,
    db_session: Session,
) -> None:
    op = Operator(email="op@example.com", is_active=True)
    retired_bank = QuestionBankVersion(
        bank_key="COMMON_LITERACY",
        version_label="v1",
        status="RETIRED",
    )
    published_bank = QuestionBankVersion(
        bank_key="COMMON_LITERACY",
        version_label="v2",
        status="PUBLISHED",
        published_at=datetime.now(timezone.utc),
    )
    db_session.add_all([op, retired_bank, published_bank])
    db_session.flush()

    db_session.add_all(
        [
            Question(
                bank_version_id=published_bank.id,
                question_code="Q2",
                sequence_no=2,
                topic="shapes",
                difficulty_level="MEDIUM",
                prompt_kn="ಪ್ರಶ್ನೆ 2",
                answer_type="SPOKEN_WORD",
                expected_answers_json={"accepted": ["ವೃತ್ತ"]},
                prompt_audio_asset_key="prompts/v2/q2.m4a",
            ),
            Question(
                bank_version_id=published_bank.id,
                question_code="Q1",
                sequence_no=1,
                topic="colours",
                difficulty_level="EASY",
                prompt_kn="ಪ್ರಶ್ನೆ 1",
                answer_type="SPOKEN_WORD",
                expected_answers_json={"accepted": ["ಕೆಂಪು"]},
                prompt_audio_asset_key="prompts/v2/q1.m4a",
            ),
        ]
    )
    db_session.commit()

    response = client.get("/api/v1/question-banks/active", headers=_auth_headers(op))
    assert response.status_code == 200
    body = response.json()
    assert body["version_label"] == "v2"
    assert body["status"] == "PUBLISHED"
    assert [q["question_code"] for q in body["questions"]] == ["Q1", "Q2"]
    for question in body["questions"]:
        assert "expected_answers_json" not in question
        assert "expected_answers" not in question
