import asyncio
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.question_bank import Question
from app.models.response import AssessmentResponse, MediaAsset, ProcessingJob
from app.services.storage_service import download_audio_bytes
from app.voice.factory import get_speech_service
from app.voice.stub import evaluate_transcript_against_expected

logger = logging.getLogger(__name__)


def _extension_for_mime(content_type: str) -> str:
    mime = content_type.split(";", 1)[0].strip().lower()
    return {
        "audio/mp4": "m4a",
        "audio/m4a": "m4a",
        "audio/mpeg": "mp3",
        "audio/wav": "wav",
        "audio/x-wav": "wav",
        "audio/ogg": "ogg",
        "audio/webm": "webm",
    }.get(mime, "bin")


def process_media_asset_sync(db: Session, media_asset_id: uuid.UUID) -> None:
    """Run Kannada STT and server-side evaluation for an uploaded MediaAsset."""
    media = db.get(MediaAsset, media_asset_id)
    if media is None or media.upload_status != "UPLOADED":
        return

    job = db.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.media_asset_id == media.id)
        .order_by(ProcessingJob.queued_at.desc())
    )
    if job is not None and job.status == "COMPLETED":
        return

    if job is not None:
        job.status = "PROCESSING"
        job.attempts += 1
        db.commit()

    response = db.get(AssessmentResponse, media.response_id) if media.response_id else None
    if response is None:
        response = db.scalar(
            select(AssessmentResponse).where(
                AssessmentResponse.session_id == media.session_id,
                AssessmentResponse.question_id == media.question_id,
            )
        )
        if response is not None:
            media.response_id = response.id
    if response is not None:
        response.evaluation_status = "PROCESSING"
    db.commit()

    try:
        audio_bytes = download_audio_bytes(media.object_key)
        speech_service = get_speech_service()
        ext = _extension_for_mime(media.format)
        transcript_result = asyncio.run(
            speech_service.transcribe_kn(
                audio_bytes,
                filename=f"recording.{ext}",
                content_type=media.format,
            )
        )

        question = db.get(Question, media.question_id)
        if response is not None and question is not None:
            eval_result = evaluate_transcript_against_expected(
                transcript=transcript_result.transcript_kn,
                expected_answers_json=question.expected_answers_json,
            )
            response.transcript_kn = transcript_result.transcript_kn
            response.confidence = transcript_result.confidence
            response.score = eval_result.score
            response.evaluation_status = eval_result.evaluation_status

        if job is not None:
            job.status = "COMPLETED"
            job.last_error_code = None
            job.completed_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        logger.exception("Voice processing failed for media_asset_id=%s", media_asset_id)
        if response is not None:
            response.evaluation_status = "FAILED"
        if job is not None:
            job.status = "FAILED"
            job.last_error_code = type(exc).__name__
        db.commit()
        raise


def process_media_asset_bg(media_asset_id: uuid.UUID) -> None:
    """FastAPI BackgroundTasks entrypoint for deferred Kannada STT and evaluation."""
    with SessionLocal() as db:
        try:
            process_media_asset_sync(db=db, media_asset_id=media_asset_id)
        except Exception:
            # Failure state and error code are already persisted on ProcessingJob/AssessmentResponse.
            pass


def find_retryable_media_ids(
    db: Session,
    max_retries: int | None = None,
    limit: int = 20,
) -> list[uuid.UUID]:
    """Return uploaded MediaAsset IDs with QUEUED or retryable FAILED ProcessingJobs."""
    limit_retries = max_retries if max_retries is not None else get_settings().job_max_retries
    stmt = (
        select(ProcessingJob.media_asset_id)
        .join(MediaAsset, MediaAsset.id == ProcessingJob.media_asset_id)
        .where(
            MediaAsset.upload_status == "UPLOADED",
            ProcessingJob.status.in_(["QUEUED", "FAILED"]),
            ProcessingJob.attempts < limit_retries,
        )
        .order_by(ProcessingJob.queued_at.asc())
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def retry_pending_jobs_sync(
    db: Session,
    max_retries: int | None = None,
    limit: int = 20,
) -> int:
    """Synchronously sweep and retry pending/failed voice processing jobs."""
    media_ids = find_retryable_media_ids(db=db, max_retries=max_retries, limit=limit)
    processed = 0
    for media_id in media_ids:
        try:
            process_media_asset_sync(db=db, media_asset_id=media_id)
            processed += 1
        except Exception:
            continue
    return processed
