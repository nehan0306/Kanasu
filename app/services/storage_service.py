import boto3
from botocore.client import BaseClient
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import get_settings


def _get_s3_client() -> BaseClient:
    settings = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key_id,
        aws_secret_access_key=settings.s3_secret_access_key,
        region_name=settings.s3_region,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
        ),
    )


def create_presigned_upload_url(
    object_key: str,
    content_type: str,
    expires_in: int = 900,
) -> str:
    """Generate a short-lived presigned PUT URL for private S3/MinIO audio upload."""
    settings = get_settings()
    client = _get_s3_client()
    return client.generate_presigned_url(
        ClientMethod="put_object",
        Params={
            "Bucket": settings.s3_bucket_name,
            "Key": object_key,
            "ContentType": content_type,
        },
        ExpiresIn=expires_in,
    )


def create_presigned_download_url(
    object_key: str,
    expires_in: int = 3600,
) -> str:
    """Generate a short-lived presigned GET URL for private prompt audio download."""
    settings = get_settings()
    client = _get_s3_client()
    return client.generate_presigned_url(
        ClientMethod="get_object",
        Params={
            "Bucket": settings.s3_bucket_name,
            "Key": object_key,
        },
        ExpiresIn=expires_in,
    )


def verify_uploaded_object(object_key: str, expected_size_bytes: int) -> bool:
    """Verify via S3 head_object that the uploaded recording exists with expected size."""
    settings = get_settings()
    client = _get_s3_client()
    try:
        head = client.head_object(Bucket=settings.s3_bucket_name, Key=object_key)
    except ClientError:
        return False
    return int(head.get("ContentLength", -1)) == expected_size_bytes


def upload_audio_bytes(object_key: str, data: bytes, content_type: str) -> None:
    """Upload audio bytes directly to private S3/MinIO object storage."""
    settings = get_settings()
    client = _get_s3_client()
    client.put_object(
        Bucket=settings.s3_bucket_name,
        Key=object_key,
        Body=data,
        ContentType=content_type,
    )


def download_audio_bytes(object_key: str) -> bytes:
    """Download original audio bytes from private S3/MinIO for STT processing."""
    settings = get_settings()
    client = _get_s3_client()
    response = client.get_object(Bucket=settings.s3_bucket_name, Key=object_key)
    return response["Body"].read()
