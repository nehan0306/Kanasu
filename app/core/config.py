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
    s3_bucket_name: str = "kanasu-audio-private"
    s3_region: str = "ap-south-1"

    # Voice Providers: STT (sarvam | groq | bhashini | stub), TTS (sarvam | bhashini)
    voice_provider: str = "stub"
    tts_provider: str = ""
    # Sarvam AI (Kannada STT + TTS, instant API key with free signup credits)
    sarvam_api_key: str = ""
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_stt_model: str = "saaras:v3"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_speaker: str = "shubh"
    sarvam_language_code: str = "kn-IN"
    sarvam_timeout_seconds: float = 30.0
    # Groq Whisper (Kannada STT, instant API key with recurring daily free quota)
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_stt_model: str = "whisper-large-v3-turbo"
    groq_language_code: str = "kn"
    groq_timeout_seconds: float = 30.0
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
