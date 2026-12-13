from app.core.config import Settings, get_settings
from app.voice.base import SpeechService, TextToSpeechService
from app.voice.elevenlabs import ElevenLabsSpeechService, ElevenLabsTTSService
from app.voice.stub import StubSpeechService


def get_speech_service(settings: Settings | None = None) -> SpeechService:
    """Return the configured Kannada speech-to-text service adapter."""
    cfg = settings or get_settings()
    provider = cfg.voice_provider.strip().lower()
    if provider == "elevenlabs":
        return ElevenLabsSpeechService(settings=cfg)
    return StubSpeechService()


def get_tts_service(settings: Settings | None = None) -> TextToSpeechService:
    """Return the configured Kannada text-to-speech service adapter."""
    cfg = settings or get_settings()
    return ElevenLabsTTSService(settings=cfg)
