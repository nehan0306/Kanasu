from app.core.config import Settings, get_settings
from app.voice.base import SpeechService, TextToSpeechService
from app.voice.bhashini import BhashiniSpeechService, BhashiniTTSService
from app.voice.groq import GroqSpeechService
from app.voice.sarvam import SarvamSpeechService, SarvamTTSService
from app.voice.stub import StubSpeechService


def get_speech_service(settings: Settings | None = None) -> SpeechService:
    """Return the configured Kannada speech-to-text service adapter."""
    cfg = settings or get_settings()
    provider = cfg.voice_provider.strip().lower()
    if provider == "sarvam":
        return SarvamSpeechService(settings=cfg)
    if provider == "groq":
        return GroqSpeechService(settings=cfg)
    if provider == "bhashini":
        return BhashiniSpeechService(settings=cfg)
    return StubSpeechService()


def get_tts_service(settings: Settings | None = None) -> TextToSpeechService:
    """Return the configured Kannada text-to-speech service adapter."""
    cfg = settings or get_settings()
    provider = cfg.tts_provider.strip().lower() or cfg.voice_provider.strip().lower()
    if provider == "bhashini":
        return BhashiniTTSService(settings=cfg)
    return SarvamTTSService(settings=cfg)
