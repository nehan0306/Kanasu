from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

CaptureStatus = Literal[
    "CAPTURED",
    "UNCLEAR",
    "NO_RESPONSE",
    "SKIPPED_WITH_REASON",
    "TECHNICAL_ERROR",
]


class SubmitResponseMetadataRequest(BaseModel):
    """JSON request payload for idempotent response metadata sync."""

    question_id: UUID
    capture_status: CaptureStatus
    attempt_count: int = Field(default=1, ge=1)
    skip_reason: str | None = None
    media_asset_id: UUID | None = None
    duration_ms: int = Field(default=0, ge=0)
    checksum_sha256: str | None = None


class SubmitResponseDto(BaseModel):
    """Response returned after saving response metadata or multipart audio."""

    id: UUID
    question_id: UUID
    capture_status: str
    upload_status: str | None = None
    evaluation_status: str | None = None
    transcript_kn: str | None = None
    saved: bool = True


class MediaUploadInitRequest(BaseModel):
    """Request payload to initialize a private S3/MinIO audio upload."""

    session_id: UUID
    question_id: UUID
    format: str = "audio/mp4"
    size_bytes: int = Field(gt=0)
    checksum_sha256: str = Field(min_length=64, max_length=64)
    duration_ms: int = Field(ge=0)


class MediaUploadInitResponse(BaseModel):
    """Response returning media_id and presigned upload URL."""

    media_id: UUID
    upload_url: str | None = None


class MediaUploadCompleteRequest(BaseModel):
    """Request payload confirming audio upload completion and checksum."""

    checksum_sha256: str = Field(min_length=64, max_length=64)
    size_bytes: int = Field(gt=0)


class MediaStatusDto(BaseModel):
    """Separate upload and evaluation status for a MediaAsset."""

    media_id: UUID
    upload_status: str
    evaluation_status: str


class ResponseEvaluationDto(BaseModel):
    """Evaluation status, Kannada transcript, and score for a saved response."""

    id: UUID
    question_id: UUID
    transcript_kn: str | None = None
    evaluation_status: str
    score: float | None = None


class RetryJobsResponse(BaseModel):
    """Summary returned when triggering retry of pending/failed voice jobs."""

    queued_count: int
