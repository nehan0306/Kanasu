from app.core.config import Settings, get_settings
from app.voice.base import SpeechService, TextToSpeechService
from app.voice.bhashini import BhashiniSpeechService, BhashiniTTSService
from app.voice.stub import StubSpeechService


def get_speech_service(settings: Settings | None = None) -> SpeechService:
    """Return the configured Kannada speech-to-text service adapter."""
    cfg = settings or get_settings()
    if cfg.voice_provider.strip().lower() == "bhashini":
        return BhashiniSpeechService(settings=cfg)
    return StubSpeechService()


def get_tts_service(settings: Settings | None = None) -> TextToSpeechService:
    """Return the AI4Bharat/Bhashini Kannada text-to-speech service adapter."""
    cfg = settings or get_settings()
    return BhashiniTTSService(settings=cfg)
