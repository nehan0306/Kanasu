import hashlib
import uuid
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
from app.models.response import MediaAsset
from app.voice.stub import StubSpeechService
from app.workers.tasks import process_media_asset_sync, retry_pending_jobs_sync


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
def client(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    monkeypatch.setattr("app.workers.tasks.get_speech_service", lambda: StubSpeechService())
    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _setup_session(client: TestClient, db_session: Session):
    op = Operator(email="op@example.com", is_active=True)
    awc = Anganwadi(code="AWC-01", name="Centre 01", is_active=True)
    bank = QuestionBankVersion(
        bank_key="COMMON_LITERACY",
        version_label="v1",
        status="PUBLISHED",
        published_at=datetime.now(timezone.utc),
    )
    db_session.add_all([op, awc, bank])
    db_session.flush()

    teacher = Teacher(
        anganwadi_id=awc.id, external_code="T1", display_name="Teacher One", is_active=True
    )
    db_session.add(teacher)
    db_session.flush()

    child = Child(teacher_id=teacher.id, external_code="C1", display_name="Child One", is_active=True)
    db_session.add(child)
    db_session.flush()

    db_session.add_all(
        [
            Question(
                bank_version_id=bank.id,
                question_code="Q-1",
                sequence_no=1,
                topic="colours",
                difficulty_level="EASY",
                prompt_kn="ಬಣ್ಣ ಯಾವುದು?",
                answer_type="SPOKEN_WORD",
                expected_answers_json={"accepted": ["ಕೆಂಪು"]},
                prompt_audio_asset_key="prompts/v1/q_1.m4a",
            ),
            Question(
                bank_version_id=bank.id,
                question_code="Q-2",
                sequence_no=2,
                topic="shapes",
                difficulty_level="EASY",
                prompt_kn="ಆಕಾರ ಯಾವುದು?",
                answer_type="SPOKEN_WORD",
                expected_answers_json={"accepted": ["ವೃತ್ತ"]},
                prompt_audio_asset_key="prompts/v1/q_2.m4a",
            ),
        ]
    )
    db_session.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=str(op.id))}"}
    cycle = client.post(
        "/api/v1/assessment-cycles",
        headers=headers,
        json={"anganwadi_id": str(awc.id), "teacher_id": str(teacher.id), "child_id": str(child.id)},
    ).json()
    session = client.post(
        f"/api/v1/assessment-cycles/{cycle['id']}/sessions",
        headers=headers,
        json={"stage": "PRE"},
    ).json()
    questions = client.get(
        f"/api/v1/assessment-cycles/{cycle['id']}/sessions/PRE/questions",
        headers=headers,
    ).json()
    return headers, session, questions


def test_idempotent_metadata_presigned_upload_and_async_evaluation(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers, session, questions = _setup_session(client, db_session)
    q1_id = questions[0]["question_id"]
    audio_bytes = b"fake-m4a-audio-bytes"
    checksum = hashlib.sha256(audio_bytes).hexdigest()

    monkeypatch.setattr(
        "app.services.response_service.create_presigned_upload_url",
        lambda object_key, content_type: f"https://s3.local/{object_key}",
    )
    monkeypatch.setattr(
        "app.services.response_service.verify_uploaded_object",
        lambda object_key, expected_size_bytes: True,
    )
    monkeypatch.setattr(
        "app.services.response_service._schedule_background_processing",
        lambda _bg, _media_id: None,
    )
    monkeypatch.setattr(
        "app.workers.tasks.download_audio_bytes",
        lambda _object_key: audio_bytes,
    )

    init_res = client.post(
        "/api/v1/media/upload-init",
        headers=headers,
        json={
            "session_id": session["id"],
            "question_id": q1_id,
            "format": "audio/mp4",
            "size_bytes": len(audio_bytes),
            "checksum_sha256": checksum,
            "duration_ms": 1500,
        },
    )
    assert init_res.status_code == 200
    media_id = init_res.json()["media_id"]
    assert init_res.json()["upload_url"].startswith("https://s3.local/")

    # Idempotent response metadata submission
    idem_headers = {**headers, "Idempotency-Key": "req-001"}
    r1 = client.post(
        f"/api/v1/sessions/{session['id']}/responses",
        headers=idem_headers,
        json={
            "question_id": q1_id,
            "capture_status": "CAPTURED",
            "attempt_count": 1,
            "media_asset_id": media_id,
            "duration_ms": 1500,
            "checksum_sha256": checksum,
        },
    )
    r2 = client.post(
        f"/api/v1/sessions/{session['id']}/responses",
        headers=idem_headers,
        json={
            "question_id": q1_id,
            "capture_status": "CAPTURED",
            "attempt_count": 1,
            "media_asset_id": media_id,
            "duration_ms": 1500,
            "checksum_sha256": checksum,
        },
    )
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]

    # Reusing the same Idempotency-Key for a different question returns 409 Conflict
    conflict_res = client.post(
        f"/api/v1/sessions/{session['id']}/responses",
        headers=idem_headers,
        json={
            "question_id": questions[1]["question_id"],
            "capture_status": "CAPTURED",
            "attempt_count": 1,
        },
    )
    assert conflict_res.status_code == 409

    # Checksum mismatch is rejected on upload-complete
    bad_complete = client.post(
        f"/api/v1/media/{media_id}/upload-complete",
        headers=headers,
        json={"checksum_sha256": "0" * 64, "size_bytes": len(audio_bytes)},
    )
    assert bad_complete.status_code == 400

    # Valid upload-complete marks UPLOADED while evaluation remains PENDING
    ok_complete = client.post(
        f"/api/v1/media/{media_id}/upload-complete",
        headers=headers,
        json={"checksum_sha256": checksum, "size_bytes": len(audio_bytes)},
    )
    assert ok_complete.status_code == 200
    assert ok_complete.json()["upload_status"] == "UPLOADED"
    assert ok_complete.json()["evaluation_status"] == "PENDING"

    # Run background worker task synchronously to verify STT + evaluation
    process_media_asset_sync(db=db_session, media_asset_id=uuid.UUID(media_id))

    status_res = client.get(f"/api/v1/media/{media_id}/status", headers=headers)
    assert status_res.status_code == 200
    assert status_res.json()["upload_status"] == "UPLOADED"
    assert status_res.json()["evaluation_status"] == "COMPLETED"

    eval_res = client.get(
        f"/api/v1/assessment-responses/{r1.json()['id']}/evaluation",
        headers=headers,
    )
    assert eval_res.status_code == 200
    assert eval_res.json()["evaluation_status"] == "COMPLETED"
    assert eval_res.json()["transcript_kn"] == "ಕೆಂಪು"

    # Strict completion fails while Q2 is unanswered and allow_exceptions=False
    strict_complete = client.post(
        f"/api/v1/sessions/{session['id']}/complete",
        headers=headers,
        json={"allow_exceptions": False},
    )
    assert strict_complete.status_code == 409

    # Next question advances to Q2
    next_q = client.get(f"/api/v1/sessions/{session['id']}/questions/next", headers=headers)
    assert next_q.status_code == 200
    assert next_q.json()["question_id"] == questions[1]["question_id"]


def test_upload_before_metadata_still_evaluates_after_linking(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers, session, questions = _setup_session(client, db_session)
    q1_id = questions[0]["question_id"]
    audio_bytes = b"audio-uploaded-first"
    checksum = hashlib.sha256(audio_bytes).hexdigest()

    scheduled: list[uuid.UUID] = []
    stt_calls: list[str] = []
    stub_speech = StubSpeechService()

    class _CountingSpeechService:
        async def transcribe_kn(self, audio_bytes: bytes, **kwargs):
            stt_calls.append(kwargs.get("filename", ""))
            return await stub_speech.transcribe_kn(audio_bytes, **kwargs)

    monkeypatch.setattr(
        "app.services.response_service.create_presigned_upload_url",
        lambda object_key, content_type: f"https://s3.local/{object_key}",
    )
    monkeypatch.setattr(
        "app.services.response_service.verify_uploaded_object",
        lambda object_key, expected_size_bytes: True,
    )
    monkeypatch.setattr(
        "app.services.response_service._schedule_background_processing",
        lambda _bg, media_id: scheduled.append(media_id),
    )
    monkeypatch.setattr(
        "app.workers.tasks.download_audio_bytes",
        lambda _object_key: audio_bytes,
    )
    monkeypatch.setattr(
        "app.workers.tasks.get_speech_service",
        lambda: _CountingSpeechService(),
    )

    init_res = client.post(
        "/api/v1/media/upload-init",
        headers=headers,
        json={
            "session_id": session["id"],
            "question_id": q1_id,
            "format": "audio/wav",
            "size_bytes": len(audio_bytes),
            "checksum_sha256": checksum,
            "duration_ms": 1000,
        },
    )
    media_id = init_res.json()["media_id"]

    # Complete upload BEFORE submitting response metadata: must NOT schedule STT yet
    assert (
        client.post(
            f"/api/v1/media/{media_id}/upload-complete",
            headers=headers,
            json={"checksum_sha256": checksum, "size_bytes": len(audio_bytes)},
        ).status_code
        == 200
    )
    assert scheduled == []

    # Even if worker is invoked before metadata exists, it defers without calling STT
    process_media_asset_sync(db=db_session, media_asset_id=uuid.UUID(media_id))
    assert stt_calls == []
    media_before = db_session.get(MediaAsset, uuid.UUID(media_id))
    assert media_before is not None
    assert media_before.job_status == "PENDING"
    assert media_before.job_attempts == 0

    # Metadata arrives and links media -> schedules STT exactly once
    resp = client.post(
        f"/api/v1/sessions/{session['id']}/responses",
        headers={**headers, "Idempotency-Key": "req-after-upload"},
        json={
            "question_id": q1_id,
            "capture_status": "CAPTURED",
            "attempt_count": 1,
            "media_asset_id": media_id,
        },
    )
    assert resp.status_code == 200
    response_id = resp.json()["id"]
    assert scheduled == [uuid.UUID(media_id)]

    # Worker runs once and updates the newly linked AssessmentResponse
    process_media_asset_sync(db=db_session, media_asset_id=uuid.UUID(media_id))
    # Subsequent invocation is a no-op (no duplicate STT call)
    process_media_asset_sync(db=db_session, media_asset_id=uuid.UUID(media_id))
    assert len(stt_calls) == 1

    eval_res = client.get(
        f"/api/v1/assessment-responses/{response_id}/evaluation",
        headers=headers,
    )
    assert eval_res.status_code == 200
    assert eval_res.json()["evaluation_status"] == "COMPLETED"
    assert eval_res.json()["transcript_kn"] == "ಕೆಂಪು"


def test_processing_guard_and_client_disconnect_handling(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from starlette.requests import ClientDisconnect, Request

    headers, session, questions = _setup_session(client, db_session)
    q1_id = questions[0]["question_id"]
    audio_bytes = b"audio-in-progress"
    checksum = hashlib.sha256(audio_bytes).hexdigest()

    scheduled: list[uuid.UUID] = []
    stt_calls: list[str] = []
    stub_speech = StubSpeechService()

    class _CountingSpeechService:
        async def transcribe_kn(self, audio_bytes: bytes, **kwargs):
            stt_calls.append(kwargs.get("filename", ""))
            return await stub_speech.transcribe_kn(audio_bytes, **kwargs)

    monkeypatch.setattr(
        "app.services.response_service.create_presigned_upload_url",
        lambda object_key, content_type: f"https://s3.local/{object_key}",
    )
    monkeypatch.setattr(
        "app.services.response_service.verify_uploaded_object",
        lambda object_key, expected_size_bytes: True,
    )
    monkeypatch.setattr(
        "app.services.response_service._schedule_background_processing",
        lambda _bg, media_id: scheduled.append(media_id),
    )
    monkeypatch.setattr(
        "app.workers.tasks.download_audio_bytes",
        lambda _object_key: audio_bytes,
    )
    monkeypatch.setattr(
        "app.workers.tasks.get_speech_service",
        lambda: _CountingSpeechService(),
    )

    init_res = client.post(
        "/api/v1/media/upload-init",
        headers=headers,
        json={
            "session_id": session["id"],
            "question_id": q1_id,
            "format": "audio/mp4",
            "size_bytes": len(audio_bytes),
            "checksum_sha256": checksum,
            "duration_ms": 1000,
        },
    )
    media_id = uuid.UUID(init_res.json()["media_id"])

    # Simulate media already actively PROCESSING when metadata arrives / second worker fires
    media = db_session.get(MediaAsset, media_id)
    assert media is not None
    media.upload_status = "UPLOADED"
    media.job_status = "PROCESSING"
    db_session.commit()

    resp = client.post(
        f"/api/v1/sessions/{session['id']}/responses",
        headers={**headers, "Idempotency-Key": "req-while-processing"},
        json={
            "question_id": q1_id,
            "capture_status": "CAPTURED",
            "attempt_count": 1,
            "media_asset_id": str(media_id),
        },
    )
    assert resp.status_code == 200
    assert scheduled == []

    # Second concurrent worker attempt must skip while job_status == PROCESSING
    process_media_asset_sync(db=db_session, media_asset_id=media_id)
    assert stt_calls == []

    # ClientDisconnect mid-body returns 499 cleanly without ASGI traceback
    async def _raise_disconnect(self: Request) -> bytes:
        raise ClientDisconnect()

    monkeypatch.setattr(Request, "body", _raise_disconnect)
    disconnect_res = client.post(
        f"/api/v1/sessions/{session['id']}/responses",
        headers=headers,
        json={"question_id": q1_id, "capture_status": "CAPTURED"},
    )
    assert disconnect_res.status_code == 499


def test_retry_pending_jobs_recovers_failed_job_and_respects_max_retries(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers, session, questions = _setup_session(client, db_session)
    q1_id = questions[0]["question_id"]
    audio_bytes = b"audio-for-retry"
    checksum = hashlib.sha256(audio_bytes).hexdigest()

    scheduled: list[uuid.UUID] = []
    monkeypatch.setattr(
        "app.services.response_service.create_presigned_upload_url",
        lambda object_key, content_type: f"https://s3.local/{object_key}",
    )
    monkeypatch.setattr(
        "app.services.response_service.verify_uploaded_object",
        lambda object_key, expected_size_bytes: True,
    )
    monkeypatch.setattr(
        "app.services.response_service._schedule_background_processing",
        lambda _bg, media_id: scheduled.append(media_id),
    )

    init_res = client.post(
        "/api/v1/media/upload-init",
        headers=headers,
        json={
            "session_id": session["id"],
            "question_id": q1_id,
            "format": "audio/mp4",
            "size_bytes": len(audio_bytes),
            "checksum_sha256": checksum,
            "duration_ms": 1200,
        },
    )
    media_id = init_res.json()["media_id"]

    resp = client.post(
        f"/api/v1/sessions/{session['id']}/responses",
        headers={**headers, "Idempotency-Key": "req-retry-1"},
        json={
            "question_id": q1_id,
            "capture_status": "CAPTURED",
            "attempt_count": 1,
            "media_asset_id": media_id,
        },
    )
    response_id = resp.json()["id"]

    assert (
        client.post(
            f"/api/v1/media/{media_id}/upload-complete",
            headers=headers,
            json={"checksum_sha256": checksum, "size_bytes": len(audio_bytes)},
        ).status_code
        == 200
    )

    # Simulate transient provider failure on attempt 1
    def _fail_download(_object_key: str) -> bytes:
        raise RuntimeError("transient S3 error")

    monkeypatch.setattr("app.workers.tasks.download_audio_bytes", _fail_download)
    with pytest.raises(RuntimeError):
        process_media_asset_sync(db=db_session, media_asset_id=uuid.UUID(media_id))

    media = db_session.get(MediaAsset, uuid.UUID(media_id))
    assert media is not None
    assert media.job_status == "FAILED"
    assert media.job_attempts == 1

    # Endpoint finds and schedules the retryable failed job
    scheduled.clear()
    retry_res = client.post("/api/v1/jobs/retry-pending", headers=headers)
    assert retry_res.status_code == 200
    assert retry_res.json()["queued_count"] == 1
    assert scheduled == [uuid.UUID(media_id)]

    # Synchronous retry succeeds once storage recovers
    monkeypatch.setattr("app.workers.tasks.download_audio_bytes", lambda _key: audio_bytes)
    retried = retry_pending_jobs_sync(db=db_session)
    assert retried == 1

    eval_res = client.get(
        f"/api/v1/assessment-responses/{response_id}/evaluation",
        headers=headers,
    )
    assert eval_res.status_code == 200
    assert eval_res.json()["evaluation_status"] == "COMPLETED"
    assert eval_res.json()["transcript_kn"] == "ಕೆಂಪು"

    # Completed jobs are no longer queued for retry
    assert client.post("/api/v1/jobs/retry-pending", headers=headers).json()["queued_count"] == 0
