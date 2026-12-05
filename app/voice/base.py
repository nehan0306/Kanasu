from dataclasses import dataclass
from typing import Protocol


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

    async def transcribe_kn(self, audio_bytes: bytes) -> TranscriptResult:
        """Transcribe a saved Kannada recording in a background worker."""
        ...


class EvaluationService(Protocol):
    """Interface for server-side answer evaluation after transcription."""

    async def evaluate(self, question_id: str, transcript: str) -> EvaluationResult:
        """Evaluate a response using server-side criteria after transcription."""
        ...
