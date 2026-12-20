"""Vendor-neutral Kannada speech transcription, TTS, and evaluation interfaces."""

from app.voice.base import (
    EvaluationResult,
    EvaluationService,
    SpeechService,
    TextToSpeechService,
    TranscriptResult,
    VoiceConfigurationError,
    VoiceProviderError,
)
from app.voice.bhashini import BhashiniSpeechService, BhashiniTTSService
from app.voice.factory import get_speech_service, get_tts_service

__all__ = [
    "BhashiniSpeechService",
    "BhashiniTTSService",
    "EvaluationResult",
    "EvaluationService",
    "SpeechService",
    "TextToSpeechService",
    "TranscriptResult",
    "VoiceConfigurationError",
    "VoiceProviderError",
    "get_speech_service",
    "get_tts_service",
]
