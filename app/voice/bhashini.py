import base64

import httpx

from app.core.config import Settings, get_settings
from app.voice.base import (
    TranscriptResult,
    VoiceConfigurationError,
    VoiceProviderError,
)


def _audio_format_from_mime(content_type: str, filename: str) -> str:
    mime = content_type.split(";", 1)[0].strip().lower()
    mapping = {
        "audio/wav": "wav",
        "audio/x-wav": "wav",
        "audio/mpeg": "mp3",
        "audio/mp3": "mp3",
        "audio/mp4": "m4a",
        "audio/m4a": "m4a",
        "audio/ogg": "ogg",
        "audio/flac": "flac",
    }
    if mime in mapping:
        return mapping[mime]
    if "." in filename:
        return filename.rsplit(".", 1)[-1].lower()
    return "wav"


class BhashiniSpeechService:
    """AI4Bharat IndicConformer Kannada STT via Bhashini Dhruva Pipeline API."""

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
        if not self._settings.bhashini_inference_api_key:
            raise VoiceConfigurationError("BHASHINI_INFERENCE_API_KEY is not configured.")
        if not audio_bytes:
            return TranscriptResult(transcript_kn="", confidence=0.0, provider="bhashini")

        encoded_audio = base64.b64encode(audio_bytes).decode("ascii")
        audio_format = _audio_format_from_mime(content_type, filename)

        payload = {
            "pipelineTasks": [
                {
                    "taskType": "asr",
                    "config": {
                        "language": {"sourceLanguage": self._settings.bhashini_language_code},
                        "serviceId": self._settings.bhashini_asr_service_id,
                        "audioFormat": audio_format,
                        "samplingRate": self._settings.bhashini_sampling_rate,
                    },
                }
            ],
            "inputData": {
                "audio": [{"audioContent": encoded_audio}],
            },
        }
        headers = {
            "Authorization": self._settings.bhashini_inference_api_key,
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(
                timeout=self._settings.bhashini_timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    self._settings.bhashini_inference_url,
                    headers=headers,
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise VoiceProviderError(f"Bhashini ASR request failed: {type(exc).__name__}") from exc

        if response.status_code >= 400:
            raise VoiceProviderError(f"Bhashini ASR returned HTTP {response.status_code}.")

        data = response.json()
        pipeline_responses = data.get("pipelineResponse") or []
        transcript = ""
        if pipeline_responses:
            outputs = pipeline_responses[0].get("output") or []
            if outputs and isinstance(outputs[0], dict):
                transcript = str(outputs[0].get("source", "")).strip()

        return TranscriptResult(
            transcript_kn=transcript,
            confidence=None,
            provider="bhashini",
        )


class BhashiniTTSService:
    """AI4Bharat Indic-TTS Kannada prompt synthesis via Bhashini Dhruva Pipeline API."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._transport = transport

    async def synthesize_kn(self, text_kn: str) -> bytes:
        if not self._settings.bhashini_inference_api_key:
            raise VoiceConfigurationError("BHASHINI_INFERENCE_API_KEY is not configured.")

        payload = {
            "pipelineTasks": [
                {
                    "taskType": "tts",
                    "config": {
                        "language": {"sourceLanguage": self._settings.bhashini_language_code},
                        "serviceId": self._settings.bhashini_tts_service_id,
                        "gender": self._settings.bhashini_tts_gender,
                        "samplingRate": self._settings.bhashini_sampling_rate,
                    },
                }
            ],
            "inputData": {
                "input": [{"source": text_kn}],
            },
        }
        headers = {
            "Authorization": self._settings.bhashini_inference_api_key,
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(
                timeout=self._settings.bhashini_timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    self._settings.bhashini_inference_url,
                    headers=headers,
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise VoiceProviderError(f"Bhashini TTS request failed: {type(exc).__name__}") from exc

        if response.status_code >= 400:
            raise VoiceProviderError(f"Bhashini TTS returned HTTP {response.status_code}.")

        data = response.json()
        pipeline_responses = data.get("pipelineResponse") or []
        audio_b64 = ""
        if pipeline_responses:
            audio_items = pipeline_responses[0].get("audio") or []
            if audio_items and isinstance(audio_items[0], dict):
                audio_b64 = str(audio_items[0].get("audioContent", ""))

        if not audio_b64:
            raise VoiceProviderError("Bhashini TTS response contained no audioContent.")

        return base64.b64decode(audio_b64)
