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
from app.voice.elevenlabs import ElevenLabsSpeechService, ElevenLabsTTSService
from app.voice.factory import get_speech_service, get_tts_service

__all__ = [
    "ElevenLabsSpeechService",
    "ElevenLabsTTSService",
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
