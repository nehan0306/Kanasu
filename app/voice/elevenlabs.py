import httpx

from app.core.config import Settings, get_settings
from app.voice.base import (
    TranscriptResult,
    VoiceConfigurationError,
    VoiceProviderError,
)


class ElevenLabsSpeechService:
    """ElevenLabs Speech-to-Text (Scribe) adapter for Kannada child recordings."""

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
        if not self._settings.elevenlabs_api_key:
            raise VoiceConfigurationError("ELEVENLABS_API_KEY is not configured.")
        if not audio_bytes:
            return TranscriptResult(transcript_kn="", confidence=0.0, provider="elevenlabs")

        url = f"{self._settings.elevenlabs_base_url.rstrip('/')}/speech-to-text"
        headers = {"xi-api-key": self._settings.elevenlabs_api_key}
        data = {
            "model_id": self._settings.elevenlabs_stt_model_id,
            "language_code": self._settings.elevenlabs_language_code,
        }
        files = {"file": (filename, audio_bytes, content_type)}

        try:
            async with httpx.AsyncClient(
                timeout=self._settings.elevenlabs_timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(url, headers=headers, data=data, files=files)
        except httpx.HTTPError as exc:
            raise VoiceProviderError(f"ElevenLabs STT request failed: {type(exc).__name__}") from exc

        if response.status_code >= 400:
            raise VoiceProviderError(
                f"ElevenLabs STT returned HTTP {response.status_code}."
            )

        payload = response.json()
        transcript = str(payload.get("text", "")).strip()
        lang_prob = payload.get("language_probability")
        confidence = float(lang_prob) if isinstance(lang_prob, (int, float)) else None
        return TranscriptResult(
            transcript_kn=transcript,
            confidence=confidence,
            provider="elevenlabs",
        )


class ElevenLabsTTSService:
    """ElevenLabs Text-to-Speech adapter for pre-generating Kannada prompt audio."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._transport = transport

    async def synthesize_kn(
        self,
        text_kn: str,
        output_format: str = "mp3_44100_128",
    ) -> bytes:
        if not self._settings.elevenlabs_api_key:
            raise VoiceConfigurationError("ELEVENLABS_API_KEY is not configured.")
        if not self._settings.elevenlabs_voice_id:
            raise VoiceConfigurationError("ELEVENLABS_VOICE_ID is not configured.")

        base = self._settings.elevenlabs_base_url.rstrip("/")
        url = f"{base}/text-to-speech/{self._settings.elevenlabs_voice_id}"
        headers = {
            "xi-api-key": self._settings.elevenlabs_api_key,
            "Accept": "audio/mpeg",
        }
        body = {
            "text": text_kn,
            "model_id": self._settings.elevenlabs_tts_model_id,
        }

        try:
            async with httpx.AsyncClient(
                timeout=self._settings.elevenlabs_timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    url,
                    headers=headers,
                    params={"output_format": output_format},
                    json=body,
                )
        except httpx.HTTPError as exc:
            raise VoiceProviderError(f"ElevenLabs TTS request failed: {type(exc).__name__}") from exc

        if response.status_code >= 400:
            raise VoiceProviderError(
                f"ElevenLabs TTS returned HTTP {response.status_code}."
            )

        return response.content
