import base64

import httpx

from app.core.config import Settings, get_settings
from app.voice.base import (
    TranscriptResult,
    VoiceConfigurationError,
    VoiceProviderError,
)


class SarvamSpeechService:
    """Sarvam AI (Saaras/Saarika) Kannada STT adapter."""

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
        filename: str = "recording.wav",
        content_type: str = "audio/wav",
    ) -> TranscriptResult:
        if not self._settings.sarvam_api_key:
            raise VoiceConfigurationError("SARVAM_API_KEY is not configured.")
        if not audio_bytes:
            return TranscriptResult(transcript_kn="", confidence=0.0, provider="sarvam")

        url = f"{self._settings.sarvam_base_url.rstrip('/')}/speech-to-text"
        headers = {"api-subscription-key": self._settings.sarvam_api_key}
        data: dict[str, str] = {
            "model": self._settings.sarvam_stt_model,
            "language_code": self._settings.sarvam_language_code,
        }
        if self._settings.sarvam_stt_model.startswith("saaras"):
            data["mode"] = "transcribe"

        files = {"file": (filename, audio_bytes, content_type)}

        try:
            async with httpx.AsyncClient(
                timeout=self._settings.sarvam_timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(url, headers=headers, data=data, files=files)
        except httpx.HTTPError as exc:
            raise VoiceProviderError(f"Sarvam STT request failed: {type(exc).__name__}") from exc

        if response.status_code >= 400:
            raise VoiceProviderError(f"Sarvam STT returned HTTP {response.status_code}.")

        payload = response.json()
        transcript = str(payload.get("transcript", "")).strip()
        lang_prob = payload.get("language_probability")
        confidence = float(lang_prob) if isinstance(lang_prob, (int, float)) else None
        return TranscriptResult(
            transcript_kn=transcript,
            confidence=confidence,
            provider="sarvam",
        )


class SarvamTTSService:
    """Sarvam AI (Bulbul) Kannada Text-to-Speech adapter."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._transport = transport

    async def synthesize_kn(self, text_kn: str) -> bytes:
        if not self._settings.sarvam_api_key:
            raise VoiceConfigurationError("SARVAM_API_KEY is not configured.")

        url = f"{self._settings.sarvam_base_url.rstrip('/')}/text-to-speech"
        headers = {
            "api-subscription-key": self._settings.sarvam_api_key,
            "Content-Type": "application/json",
        }
        body: dict[str, object] = {
            "text": text_kn,
            "target_language_code": self._settings.sarvam_language_code,
            "model": self._settings.sarvam_tts_model,
            "speaker": self._settings.sarvam_tts_speaker,
        }

        try:
            async with httpx.AsyncClient(
                timeout=self._settings.sarvam_timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(url, headers=headers, json=body)
        except httpx.HTTPError as exc:
            raise VoiceProviderError(f"Sarvam TTS request failed: {type(exc).__name__}") from exc

        if response.status_code >= 400:
            raise VoiceProviderError(f"Sarvam TTS returned HTTP {response.status_code}.")

        content_type = response.headers.get("content-type", "").lower()
        if content_type.startswith("audio/"):
            return response.content

        payload = response.json()
        audios = payload.get("audios") or []
        if not audios or not isinstance(audios[0], str):
            raise VoiceProviderError("Sarvam TTS response contained no audio data.")

        return base64.b64decode(audios[0])
