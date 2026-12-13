from dataclasses import dataclass
from typing import Protocol


class VoiceConfigurationError(Exception):
    """Raised when required voice provider configuration (API key, voice ID) is missing."""


class VoiceProviderError(Exception):
    """Raised when the external voice provider fails or times out."""


@dataclass(frozen=True)
class TranscriptResult:
    """Result returned by a Kannada speech-to-text provider."""

    transcript_kn: str
    confidence: float | None = None
    provider: str = ""


@dataclass(frozen=True)
class EvaluationResult:
    """Result returned by the server-side answer evaluation service."""

    is_correct: bool | None
    score: float
    evaluation_status: str
    notes: str | None = None


class SpeechService(Protocol):
    """Provider-neutral interface for Kannada speech-to-text transcription."""

    async def transcribe_kn(
        self,
        audio_bytes: bytes,
        filename: str = "recording.m4a",
        content_type: str = "audio/mp4",
    ) -> TranscriptResult:
        """Transcribe a saved Kannada recording in a background worker."""
        ...


class TextToSpeechService(Protocol):
    """Provider-neutral interface for pre-generating Kannada prompt audio."""

    async def synthesize_kn(self, text_kn: str) -> bytes:
        """Generate Kannada prompt audio bytes for offline caching."""
        ...


class EvaluationService(Protocol):
    """Interface for server-side answer evaluation after transcription."""

    async def evaluate(self, question_id: str, transcript: str) -> EvaluationResult:
        """Evaluate a response using server-side criteria after transcription."""
        ...
