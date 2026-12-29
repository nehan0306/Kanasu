import asyncio
import base64
import json

import httpx
import pytest

from app.core.config import Settings
from app.voice.base import VoiceConfigurationError, VoiceProviderError
from app.voice.bhashini import BhashiniTTSService
from app.voice.factory import get_speech_service, get_tts_service
from app.voice.groq import GroqSpeechService
from app.voice.sarvam import SarvamSpeechService, SarvamTTSService
from app.voice.stub import StubSpeechService


def test_factory_supports_independent_stt_and_tts_providers() -> None:
    assert isinstance(get_speech_service(Settings(voice_provider="stub")), StubSpeechService)
    assert isinstance(get_speech_service(Settings(voice_provider="sarvam")), SarvamSpeechService)
    assert isinstance(get_speech_service(Settings(voice_provider="groq")), GroqSpeechService)

    # Mixed mode: Groq for STT + Sarvam for TTS by default
    mixed_cfg = Settings(voice_provider="groq", tts_provider="")
    assert isinstance(get_speech_service(mixed_cfg), GroqSpeechService)
    assert isinstance(get_tts_service(mixed_cfg), SarvamTTSService)

    # Explicit TTS override
    override_cfg = Settings(voice_provider="groq", tts_provider="bhashini")
    assert isinstance(get_tts_service(override_cfg), BhashiniTTSService)


def test_sarvam_stt_requires_api_key() -> None:
    service = SarvamSpeechService(settings=Settings(sarvam_api_key=""))
    with pytest.raises(VoiceConfigurationError):
        asyncio.run(service.transcribe_kn(b"audio-bytes"))


def test_sarvam_stt_transcribes_kannada_recording() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["api_key"] = request.headers.get("api-subscription-key")
        captured["body"] = request.content.decode("utf-8", errors="ignore")
        return httpx.Response(
            200,
            json={"transcript": "ಹಸಿರು", "language_probability": 0.96},
        )

    settings = Settings(
        sarvam_api_key="sarvam-test-key",
        sarvam_stt_model="saaras:v3",
        sarvam_language_code="kn-IN",
    )
    service = SarvamSpeechService(settings=settings, transport=httpx.MockTransport(handler))

    result = asyncio.run(service.transcribe_kn(b"RIFF-fake-wav"))
    assert result.transcript_kn == "ಹಸಿರು"
    assert result.confidence == 0.96
    assert result.provider == "sarvam"
    assert captured["url"] == "https://api.sarvam.ai/speech-to-text"
    assert captured["api_key"] == "sarvam-test-key"
    assert "saaras:v3" in str(captured["body"])
    assert "kn-IN" in str(captured["body"])


def test_sarvam_stt_raises_provider_error_on_http_failure() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"detail": "rate limit"})

    service = SarvamSpeechService(
        settings=Settings(sarvam_api_key="sarvam-test-key"),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(VoiceProviderError):
        asyncio.run(service.transcribe_kn(b"fake-audio"))


def test_sarvam_tts_decodes_base64_audio() -> None:
    expected_audio = b"RIFF-sarvam-wav"
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["api_key"] = request.headers.get("api-subscription-key")
        captured["payload"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"audios": [base64.b64encode(expected_audio).decode("ascii")]},
        )

    settings = Settings(
        sarvam_api_key="sarvam-test-key",
        sarvam_tts_model="bulbul:v3",
        sarvam_tts_speaker="shubh",
        sarvam_language_code="kn-IN",
    )
    service = SarvamTTSService(settings=settings, transport=httpx.MockTransport(handler))

    audio = asyncio.run(service.synthesize_kn("ಒಂದರ ನಂತರ ಬರುವ ಸಂಖ್ಯೆ ಯಾವುದು?"))
    assert audio == expected_audio
    assert captured["url"] == "https://api.sarvam.ai/text-to-speech"
    assert captured["api_key"] == "sarvam-test-key"
    assert captured["payload"] == {
        "text": "ಒಂದರ ನಂತರ ಬರುವ ಸಂಖ್ಯೆ ಯಾವುದು?",
        "target_language_code": "kn-IN",
        "model": "bulbul:v3",
        "speaker": "shubh",
    }


def test_groq_stt_requires_api_key() -> None:
    service = GroqSpeechService(settings=Settings(groq_api_key=""))
    with pytest.raises(VoiceConfigurationError):
        asyncio.run(service.transcribe_kn(b"audio-bytes"))


def test_groq_stt_transcribes_kannada_recording() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = request.content.decode("utf-8", errors="ignore")
        return httpx.Response(200, json={"text": "ಸೂರ್ಯ"})

    settings = Settings(
        groq_api_key="gsk_test_key",
        groq_stt_model="whisper-large-v3-turbo",
        groq_language_code="kn",
    )
    service = GroqSpeechService(settings=settings, transport=httpx.MockTransport(handler))

    result = asyncio.run(service.transcribe_kn(b"fake-m4a-bytes"))
    assert result.transcript_kn == "ಸೂರ್ಯ"
    assert result.provider == "groq"
    assert captured["url"] == "https://api.groq.com/openai/v1/audio/transcriptions"
    assert captured["auth"] == "Bearer gsk_test_key"
    assert "whisper-large-v3-turbo" in str(captured["body"])
    assert 'name="language"' in str(captured["body"])


def test_groq_stt_raises_provider_error_on_http_failure() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "rate_limit_exceeded"})

    service = GroqSpeechService(
        settings=Settings(groq_api_key="gsk_test_key"),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(VoiceProviderError):
        asyncio.run(service.transcribe_kn(b"fake-audio"))
