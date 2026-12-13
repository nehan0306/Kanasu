import asyncio
import json

import httpx
import pytest

from app.core.config import Settings
from app.voice.base import VoiceConfigurationError, VoiceProviderError
from app.voice.elevenlabs import ElevenLabsSpeechService, ElevenLabsTTSService
from app.voice.factory import get_speech_service
from app.voice.stub import StubSpeechService


def test_speech_service_factory_selects_provider() -> None:
    assert isinstance(get_speech_service(Settings(voice_provider="stub")), StubSpeechService)
    assert isinstance(
        get_speech_service(Settings(voice_provider="elevenlabs")),
        ElevenLabsSpeechService,
    )


def test_elevenlabs_stt_requires_api_key() -> None:
    service = ElevenLabsSpeechService(settings=Settings(elevenlabs_api_key=""))
    with pytest.raises(VoiceConfigurationError):
        asyncio.run(service.transcribe_kn(b"audio-bytes"))


def test_elevenlabs_stt_transcribes_kannada_recording() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["api_key"] = request.headers.get("xi-api-key")
        captured["body"] = request.content.decode("utf-8", errors="ignore")
        return httpx.Response(
            200,
            json={"text": "ಕೆಂಪು", "language_code": "kn", "language_probability": 0.98},
        )

    settings = Settings(
        elevenlabs_api_key="test-key",
        elevenlabs_stt_model_id="scribe_v2",
        elevenlabs_language_code="kn",
    )
    service = ElevenLabsSpeechService(
        settings=settings,
        transport=httpx.MockTransport(handler),
    )

    result = asyncio.run(service.transcribe_kn(b"fake-audio-data"))
    assert result.transcript_kn == "ಕೆಂಪು"
    assert result.confidence == 0.98
    assert result.provider == "elevenlabs"
    assert captured["url"] == "https://api.elevenlabs.io/v1/speech-to-text"
    assert captured["api_key"] == "test-key"
    assert "scribe_v2" in str(captured["body"])
    assert 'name="language_code"' in str(captured["body"])


def test_elevenlabs_stt_raises_provider_error_on_http_failure() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"detail": "rate limited"})

    service = ElevenLabsSpeechService(
        settings=Settings(elevenlabs_api_key="test-key"),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(VoiceProviderError):
        asyncio.run(service.transcribe_kn(b"fake-audio-data"))


def test_elevenlabs_tts_synthesizes_kannada_prompt() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["api_key"] = request.headers.get("xi-api-key")
        captured["payload"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, content=b"ID3-fake-mp3-bytes")

    settings = Settings(
        elevenlabs_api_key="test-key",
        elevenlabs_voice_id="voice-123",
        elevenlabs_tts_model_id="eleven_multilingual_v2",
    )
    service = ElevenLabsTTSService(
        settings=settings,
        transport=httpx.MockTransport(handler),
    )

    audio = asyncio.run(service.synthesize_kn("ಈ ಬಣ್ಣ ಯಾವುದು?"))
    assert audio == b"ID3-fake-mp3-bytes"
    assert str(captured["url"]).startswith("https://api.elevenlabs.io/v1/text-to-speech/voice-123")
    assert captured["api_key"] == "test-key"
    assert captured["payload"] == {
        "text": "ಈ ಬಣ್ಣ ಯಾವುದು?",
        "model_id": "eleven_multilingual_v2",
    }
