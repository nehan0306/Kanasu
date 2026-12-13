import hashlib
import uuid

from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.assessment import (
    AssessmentCycle,
    AssessmentSession,
    AssessmentSessionQuestion,
)
from app.models.directory import OperatorAnganwadiAssignment
from app.models.question_bank import Question
from app.models.response import AssessmentResponse, MediaAsset, ProcessingJob
from app.schemas.response import (
    MediaStatusDto,
    MediaUploadCompleteRequest,
    MediaUploadInitRequest,
    MediaUploadInitResponse,
    ResponseEvaluationDto,
    RetryJobsResponse,
    SubmitResponseDto,
    SubmitResponseMetadataRequest,
)
from app.services.assessment_service import AssessmentConflictError, AssessmentNotFoundError
from app.services.directory_service import verify_operator_anganwadi_access
from app.services.storage_service import (
    create_presigned_upload_url,
    upload_audio_bytes,
    verify_uploaded_object,
)
from app.workers.tasks import process_media_asset_bg


class ResponseValidationError(Exception):
    """Raised when response or media payload fails domain validation."""


def _load_authorized_session(
    db: Session,
    operator_id: uuid.UUID,
    session_id: uuid.UUID,
) -> tuple[AssessmentSession, AssessmentCycle]:
    session = db.get(AssessmentSession, session_id)
    if session is None:
        raise AssessmentNotFoundError("Assessment session not found.")
    cycle = db.get(AssessmentCycle, session.cycle_id)
    if cycle is None:
        raise AssessmentNotFoundError("Assessment cycle not found.")
    verify_operator_anganwadi_access(db, operator_id, cycle.anganwadi_id)
    return session, cycle


def _validate_question_in_session(
    db: Session,
    session: AssessmentSession,
    cycle: AssessmentCycle,
    question_id: uuid.UUID,
) -> Question:
    question = db.get(Question, question_id)
    if question is None or question.bank_version_id != cycle.bank_version_id:
        raise ResponseValidationError("Question does not belong to the cycle's locked bank version.")

    selected = db.scalar(
        select(AssessmentSessionQuestion.id).where(
            AssessmentSessionQuestion.session_id == session.id,
            AssessmentSessionQuestion.question_id == question_id,
        )
    )
    if selected is None:
        raise ResponseValidationError("Question is not part of this session's selected set.")
    return question


def _enqueue_processing_job(db: Session, media: MediaAsset) -> ProcessingJob:
    existing_job = db.scalar(
        select(ProcessingJob).where(
            ProcessingJob.media_asset_id == media.id,
            ProcessingJob.job_type == "STT_AND_EVALUATE",
        )
    )
    if existing_job is not None:
        return existing_job

    job = ProcessingJob(
        media_asset_id=media.id,
        job_type="STT_AND_EVALUATE",
        status="QUEUED",
    )
    db.add(job)
    db.flush()
    return job


def _schedule_background_processing(
    background_tasks: BackgroundTasks | None,
    media_id: uuid.UUID,
) -> None:
    if background_tasks is not None:
        background_tasks.add_task(process_media_asset_bg, media_id)


def submit_response_metadata(
    db: Session,
    operator_id: uuid.UUID,
    session_id: uuid.UUID,
    request: SubmitResponseMetadataRequest,
    idempotency_key: str | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> SubmitResponseDto:
    """Idempotently save response metadata for a question in an assessment session."""
    session, cycle = _load_authorized_session(db, operator_id, session_id)
    if session.status == "ABANDONED":
        raise AssessmentConflictError("Cannot submit response to an abandoned session.")

    _validate_question_in_session(db, session, cycle, request.question_id)

    if idempotency_key:
        existing_by_key = db.scalar(
            select(AssessmentResponse).where(
                AssessmentResponse.session_id == session.id,
                AssessmentResponse.idempotency_key == idempotency_key,
            )
        )
        if existing_by_key is not None:
            if existing_by_key.question_id != request.question_id:
                raise AssessmentConflictError(
                    "Idempotency-Key was already used for a different question in this session."
                )
            linked_media = db.scalar(
                select(MediaAsset).where(MediaAsset.response_id == existing_by_key.id)
            )
            return SubmitResponseDto(
                id=existing_by_key.id,
                question_id=existing_by_key.question_id,
                capture_status=existing_by_key.capture_status,
                upload_status=linked_media.upload_status if linked_media else None,
                evaluation_status=existing_by_key.evaluation_status,
                transcript_kn=existing_by_key.transcript_kn,
                saved=True,
            )

    response = db.scalar(
        select(AssessmentResponse).where(
            AssessmentResponse.session_id == session.id,
            AssessmentResponse.question_id == request.question_id,
        )
    )
    if response is None:
        response = AssessmentResponse(
            session_id=session.id,
            question_id=request.question_id,
            capture_status=request.capture_status,
            evaluation_status="PENDING",
            attempt_count=request.attempt_count,
            skip_reason=request.skip_reason,
            idempotency_key=idempotency_key,
        )
        db.add(response)
        db.flush()
    else:
        response.capture_status = request.capture_status
        response.attempt_count = request.attempt_count
        response.skip_reason = request.skip_reason
        if idempotency_key and response.idempotency_key is None:
            response.idempotency_key = idempotency_key

    upload_status: str | None = None
    media_to_dispatch: uuid.UUID | None = None
    if request.media_asset_id is not None:
        media = db.get(MediaAsset, request.media_asset_id)
        if media is None or media.session_id != session.id or media.question_id != request.question_id:
            raise ResponseValidationError("Referenced media_asset_id does not match session/question.")
        media.response_id = response.id
        upload_status = media.upload_status
        if media.upload_status == "UPLOADED" and response.evaluation_status == "PENDING":
            job = _enqueue_processing_job(db, media)
            if job.status == "COMPLETED":
                job.status = "QUEUED"
                job.completed_at = None
            media_to_dispatch = media.id

    db.commit()
    if media_to_dispatch is not None:
        _schedule_background_processing(background_tasks, media_to_dispatch)
    db.refresh(response)
    return SubmitResponseDto(
        id=response.id,
        question_id=response.question_id,
        capture_status=response.capture_status,
        upload_status=upload_status,
        evaluation_status=response.evaluation_status,
        transcript_kn=response.transcript_kn,
        saved=True,
    )


def submit_response_multipart(
    db: Session,
    operator_id: uuid.UUID,
    session_id: uuid.UUID,
    question_id: uuid.UUID,
    audio_bytes: bytes,
    content_type: str,
    idempotency_key: str | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> SubmitResponseDto:
    """Save response metadata and upload original audio bytes in one multipart request."""
    session, cycle = _load_authorized_session(db, operator_id, session_id)
    if session.status == "ABANDONED":
        raise AssessmentConflictError("Cannot submit response to an abandoned session.")

    _validate_question_in_session(db, session, cycle, question_id)

    if idempotency_key:
        existing_by_key = db.scalar(
            select(AssessmentResponse).where(
                AssessmentResponse.session_id == session.id,
                AssessmentResponse.idempotency_key == idempotency_key,
            )
        )
        if existing_by_key is not None:
            if existing_by_key.question_id != question_id:
                raise AssessmentConflictError(
                    "Idempotency-Key was already used for a different question in this session."
                )
            linked_media = db.scalar(
                select(MediaAsset).where(MediaAsset.response_id == existing_by_key.id)
            )
            return SubmitResponseDto(
                id=existing_by_key.id,
                question_id=existing_by_key.question_id,
                capture_status=existing_by_key.capture_status,
                upload_status=linked_media.upload_status if linked_media else None,
                evaluation_status=existing_by_key.evaluation_status,
                transcript_kn=existing_by_key.transcript_kn,
                saved=True,
            )

    if not audio_bytes:
        raise ResponseValidationError("Uploaded audio file is empty.")

    checksum = hashlib.sha256(audio_bytes).hexdigest()
    media_id = uuid.uuid4()
    object_key = f"cycles/{cycle.id}/sessions/{session.id}/{question_id}/{media_id}.bin"
    upload_audio_bytes(object_key=object_key, data=audio_bytes, content_type=content_type)

    response = db.scalar(
        select(AssessmentResponse).where(
            AssessmentResponse.session_id == session.id,
            AssessmentResponse.question_id == question_id,
        )
    )
    if response is None:
        response = AssessmentResponse(
            session_id=session.id,
            question_id=question_id,
            capture_status="CAPTURED",
            evaluation_status="PENDING",
            attempt_count=1,
            idempotency_key=idempotency_key,
        )
        db.add(response)
        db.flush()

    media = MediaAsset(
        id=media_id,
        session_id=session.id,
        question_id=question_id,
        response_id=response.id,
        object_key=object_key,
        format=content_type,
        duration_ms=0,
        size_bytes=len(audio_bytes),
        checksum_sha256=checksum,
        upload_status="UPLOADED",
        retention_state="RETAINED",
    )
    db.add(media)
    db.flush()
    _enqueue_processing_job(db, media)
    db.commit()
    _schedule_background_processing(background_tasks, media.id)

    return SubmitResponseDto(
        id=response.id,
        question_id=response.question_id,
        capture_status=response.capture_status,
        upload_status=media.upload_status,
        evaluation_status=response.evaluation_status,
        transcript_kn=response.transcript_kn,
        saved=True,
    )


def init_media_upload(
    db: Session,
    operator_id: uuid.UUID,
    request: MediaUploadInitRequest,
) -> MediaUploadInitResponse:
    """Create a MediaAsset record and return a short-lived presigned S3 upload URL."""
    session, cycle = _load_authorized_session(db, operator_id, request.session_id)
    _validate_question_in_session(db, session, cycle, request.question_id)

    existing_response = db.scalar(
        select(AssessmentResponse).where(
            AssessmentResponse.session_id == session.id,
            AssessmentResponse.question_id == request.question_id,
        )
    )

    media_id = uuid.uuid4()
    object_key = f"cycles/{cycle.id}/sessions/{session.id}/{request.question_id}/{media_id}.m4a"
    upload_url = create_presigned_upload_url(object_key=object_key, content_type=request.format)

    media = MediaAsset(
        id=media_id,
        session_id=session.id,
        question_id=request.question_id,
        response_id=existing_response.id if existing_response else None,
        object_key=object_key,
        format=request.format,
        duration_ms=request.duration_ms,
        size_bytes=request.size_bytes,
        checksum_sha256=request.checksum_sha256.lower(),
        upload_status="PENDING",
        retention_state="RETAINED",
    )
    db.add(media)
    db.commit()
    return MediaUploadInitResponse(media_id=media.id, upload_url=upload_url)


def complete_media_upload(
    db: Session,
    operator_id: uuid.UUID,
    media_id: uuid.UUID,
    request: MediaUploadCompleteRequest,
    background_tasks: BackgroundTasks | None = None,
) -> MediaStatusDto:
    """Verify checksum/size on upload completion, mark UPLOADED, and enqueue STT/evaluation."""
    media = db.get(MediaAsset, media_id)
    if media is None:
        raise AssessmentNotFoundError("Media asset not found.")
    _load_authorized_session(db, operator_id, media.session_id)

    if (
        media.checksum_sha256 != request.checksum_sha256.lower()
        or media.size_bytes != request.size_bytes
    ):
        raise ResponseValidationError("Uploaded media checksum or size does not match initialized metadata.")

    if not verify_uploaded_object(media.object_key, request.size_bytes):
        raise ResponseValidationError("Uploaded audio object not found in storage or size mismatch.")

    if media.upload_status != "UPLOADED":
        media.upload_status = "UPLOADED"
        _enqueue_processing_job(db, media)
        db.commit()
        _schedule_background_processing(background_tasks, media.id)

    eval_status = "PENDING"
    if media.response_id:
        resp = db.get(AssessmentResponse, media.response_id)
        if resp is not None:
            eval_status = resp.evaluation_status

    return MediaStatusDto(
        media_id=media.id,
        upload_status=media.upload_status,
        evaluation_status=eval_status,
    )


def get_media_status(
    db: Session,
    operator_id: uuid.UUID,
    media_id: uuid.UUID,
) -> MediaStatusDto:
    """Return independent upload and evaluation statuses for a MediaAsset."""
    media = db.get(MediaAsset, media_id)
    if media is None:
        raise AssessmentNotFoundError("Media asset not found.")
    _load_authorized_session(db, operator_id, media.session_id)

    eval_status = "PENDING"
    if media.response_id:
        resp = db.get(AssessmentResponse, media.response_id)
        if resp is not None:
            eval_status = resp.evaluation_status

    return MediaStatusDto(
        media_id=media.id,
        upload_status=media.upload_status,
        evaluation_status=eval_status,
    )


def get_response_evaluation(
    db: Session,
    operator_id: uuid.UUID,
    response_id: uuid.UUID,
) -> ResponseEvaluationDto:
    """Return Kannada transcript, evaluation status, and score for a response."""
    response = db.get(AssessmentResponse, response_id)
    if response is None:
        raise AssessmentNotFoundError("Assessment response not found.")
    _load_authorized_session(db, operator_id, response.session_id)

    return ResponseEvaluationDto(
        id=response.id,
        question_id=response.question_id,
        transcript_kn=response.transcript_kn,
        evaluation_status=response.evaluation_status,
        score=response.score,
    )


def retry_pending_operator_jobs(
    db: Session,
    operator_id: uuid.UUID,
    background_tasks: BackgroundTasks | None = None,
    limit: int = 20,
) -> RetryJobsResponse:
    """Schedule retries for QUEUED or FAILED voice jobs within the operator's authorized centres."""
    max_retries = get_settings().job_max_retries
    stmt = (
        select(ProcessingJob.media_asset_id)
        .join(MediaAsset, MediaAsset.id == ProcessingJob.media_asset_id)
        .join(AssessmentSession, AssessmentSession.id == MediaAsset.session_id)
        .join(AssessmentCycle, AssessmentCycle.id == AssessmentSession.cycle_id)
        .join(
            OperatorAnganwadiAssignment,
            OperatorAnganwadiAssignment.anganwadi_id == AssessmentCycle.anganwadi_id,
        )
        .where(
            OperatorAnganwadiAssignment.operator_id == operator_id,
            MediaAsset.upload_status == "UPLOADED",
            ProcessingJob.status.in_(["QUEUED", "FAILED"]),
            ProcessingJob.attempts < max_retries,
        )
        .order_by(ProcessingJob.queued_at.asc())
        .limit(limit)
    )
    media_ids = list(db.scalars(stmt).all())
    for media_id in media_ids:
        _schedule_background_processing(background_tasks, media_id)
    return RetryJobsResponse(queued_count=len(media_ids))
