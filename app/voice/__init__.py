"""Vendor-neutral Kannada speech transcription and evaluation interfaces."""

from app.voice.base import EvaluationResult, EvaluationService, SpeechService, TranscriptResult

__all__ = [
    "EvaluationResult",
    "EvaluationService",
    "SpeechService",
    "TranscriptResult",
]
