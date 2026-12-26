from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "Kannada Anganwadi Literacy Assessment API"
    app_env: str = "local"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    secret_key: str = "local-dev-secret-key-change-me-32bytes-min"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 30
    algorithm: str = "HS256"
    google_client_id: str = ""

    database_url: str = "postgresql+psycopg://anganwadi:anganwadi@localhost:5432/anganwadi_db"

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        """Ensure Neon/standard postgresql:// URLs use the psycopg v3 SQLAlchemy driver."""
        if isinstance(value, str):
            if value.startswith("postgres://"):
                return "postgresql+psycopg://" + value[len("postgres://") :]
            if value.startswith("postgresql://"):
                return "postgresql+psycopg://" + value[len("postgresql://") :]
        return value

    job_max_retries: int = 3

    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key_id: str = "minioadmin"
    s3_secret_access_key: str = "minioadmin"
    s3_bucket_name: str = "anganwadi-audio-private"
    s3_region: str = "ap-south-1"

    voice_provider: str = "stub"
    # AI4Bharat via Bhashini Dhruva Pipeline API (free Indian DPI tier)
    bhashini_inference_url: str = "https://dhruva-api.bhashini.gov.in/services/inference/pipeline"
    bhashini_inference_api_key: str = ""
    bhashini_asr_service_id: str = "ai4bharat/conformer-multilingual-dravidian-gpu--t4"
    bhashini_tts_service_id: str = "ai4bharat/indic-tts-coqui-dravidian-gpu--t4"
    bhashini_tts_gender: str = "female"
    bhashini_language_code: str = "kn"
    bhashini_sampling_rate: int = 16000
    bhashini_timeout_seconds: float = 30.0
    session_question_count: int = 2
    min_eligible_children: int = 5
    scoring_version: str = "v1.0"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
