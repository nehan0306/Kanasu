import asyncio
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.question_bank import Question
from app.models.response import AssessmentResponse, MediaAsset, ProcessingJob
from app.services.storage_service import download_audio_bytes
from app.voice.factory import get_speech_service
from app.voice.stub import evaluate_transcript_against_expected
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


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
    if response is not None:
        response.evaluation_status = "PROCESSING"
        db.commit()

    try:
        audio_bytes = download_audio_bytes(media.object_key)
        speech_service = get_speech_service()
        transcript_result = asyncio.run(speech_service.transcribe_kn(audio_bytes))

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


@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)
def process_media_asset(self, media_asset_id: str) -> None:
    """Celery task wrapper for deferred Kannada STT and evaluation."""
    with SessionLocal() as db:
        try:
            process_media_asset_sync(db=db, media_asset_id=uuid.UUID(media_asset_id))
        except Exception as exc:
            raise self.retry(exc=exc)
