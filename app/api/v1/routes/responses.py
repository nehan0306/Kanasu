import logging
import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    status,
)
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session
from starlette.requests import ClientDisconnect

from app.api.deps import get_current_operator
from app.db.session import get_db
from app.models.operator import Operator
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
from app.services.directory_service import DirectoryAccessDeniedError
from app.services.response_service import (
    ResponseValidationError,
    complete_media_upload,
    get_media_status,
    get_response_evaluation,
    init_media_upload,
    retry_pending_operator_jobs,
    submit_response_metadata,
    submit_response_multipart,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["responses-and-media"])


@router.post("/sessions/{session_id}/responses", response_model=SubmitResponseDto)
async def post_session_response(
    session_id: uuid.UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> SubmitResponseDto:
    """Submit response metadata (JSON) or multipart audio idempotently."""
    content_type = request.headers.get("content-type", "")
    try:
        if "multipart/form-data" in content_type:
            form = await request.form()
            raw_question_id = form.get("question_id")
            audio_file = form.get("audio_file")
            if not isinstance(raw_question_id, str) or audio_file is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Multipart request requires question_id and audio_file.",
                )
            question_uuid = uuid.UUID(raw_question_id)
            audio_bytes = await audio_file.read()
            file_content_type = getattr(audio_file, "content_type", None) or "audio/mp4"
            return await run_in_threadpool(
                submit_response_multipart,
                db=db,
                operator_id=current_operator.id,
                session_id=session_id,
                question_id=question_uuid,
                audio_bytes=audio_bytes,
                content_type=file_content_type,
                idempotency_key=idempotency_key,
                background_tasks=background_tasks,
            )

        body = await request.json()
        payload = SubmitResponseMetadataRequest.model_validate(body)
        return await run_in_threadpool(
            submit_response_metadata,
            db=db,
            operator_id=current_operator.id,
            session_id=session_id,
            request=payload,
            idempotency_key=idempotency_key,
            background_tasks=background_tasks,
        )
    except ClientDisconnect as exc:
        logger.warning(
            "Client disconnected while submitting response for session_id=%s",
            session_id,
        )
        raise HTTPException(
            status_code=499,
            detail="Client disconnected before request body completed.",
        ) from exc
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except AssessmentConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except (ResponseValidationError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/media/upload-init", response_model=MediaUploadInitResponse)
def post_media_upload_init(
    payload: MediaUploadInitRequest,
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> MediaUploadInitResponse:
    """Initialize a private S3/MinIO audio upload and return media_id + upload_url."""
    try:
        return init_media_upload(db=db, operator_id=current_operator.id, request=payload)
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ResponseValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/media/{media_id}/upload-complete", response_model=MediaStatusDto)
def post_media_upload_complete(
    media_id: uuid.UUID,
    payload: MediaUploadCompleteRequest,
    background_tasks: BackgroundTasks,
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> MediaStatusDto:
    """Confirm audio upload checksum/size and schedule asynchronous STT/evaluation."""
    try:
        return complete_media_upload(
            db=db,
            operator_id=current_operator.id,
            media_id=media_id,
            request=payload,
            background_tasks=background_tasks,
        )
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ResponseValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/media/{media_id}/status", response_model=MediaStatusDto)
def get_media_upload_status(
    media_id: uuid.UUID,
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> MediaStatusDto:
    """Retrieve upload and evaluation statuses for a MediaAsset."""
    try:
        return get_media_status(db=db, operator_id=current_operator.id, media_id=media_id)
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get("/assessment-responses/{response_id}/evaluation", response_model=ResponseEvaluationDto)
def get_assessment_response_evaluation(
    response_id: uuid.UUID,
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> ResponseEvaluationDto:
    """Retrieve transcript, evaluation status, and score for an assessment response."""
    try:
        return get_response_evaluation(
            db=db,
            operator_id=current_operator.id,
            response_id=response_id,
        )
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DirectoryAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/jobs/retry-pending", response_model=RetryJobsResponse)
def post_retry_pending_jobs(
    background_tasks: BackgroundTasks,
    limit: int = Query(default=20, ge=1, le=100),
    current_operator: Operator = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> RetryJobsResponse:
    """Re-schedule pending or retryable failed voice jobs tracked in PostgreSQL."""
    return retry_pending_operator_jobs(
        db=db,
        operator_id=current_operator.id,
        background_tasks=background_tasks,
        limit=limit,
    )
