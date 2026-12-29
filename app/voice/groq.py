import httpx

from app.core.config import Settings, get_settings
from app.voice.base import (
    TranscriptResult,
    VoiceConfigurationError,
    VoiceProviderError,
)


class GroqSpeechService:
    """Groq Whisper Kannada Speech-to-Text adapter (OpenAI-compatible endpoint)."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._transport = transport

    async def transcribe_kn(
        self,
        audio_bytes: bytes,
        filename: str = "recording.m4a",
        content_type: str = "audio/mp4",
    ) -> TranscriptResult:
        if not self._settings.groq_api_key:
            raise VoiceConfigurationError("GROQ_API_KEY is not configured.")
        if not audio_bytes:
            return TranscriptResult(transcript_kn="", confidence=0.0, provider="groq")

        url = f"{self._settings.groq_base_url.rstrip('/')}/audio/transcriptions"
        headers = {"Authorization": f"Bearer {self._settings.groq_api_key}"}
        data = {
            "model": self._settings.groq_stt_model,
            "language": self._settings.groq_language_code,
            "response_format": "json",
        }
        files = {"file": (filename, audio_bytes, content_type)}

        try:
            async with httpx.AsyncClient(
                timeout=self._settings.groq_timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(url, headers=headers, data=data, files=files)
        except httpx.HTTPError as exc:
            raise VoiceProviderError(f"Groq STT request failed: {type(exc).__name__}") from exc

        if response.status_code >= 400:
            raise VoiceProviderError(f"Groq STT returned HTTP {response.status_code}.")

        payload = response.json()
        transcript = str(payload.get("text", "")).strip()
        return TranscriptResult(
            transcript_kn=transcript,
            confidence=None,
            provider="groq",
        )
