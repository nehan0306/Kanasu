import asyncio
import base64
import json

import httpx
import pytest

from app.core.config import Settings
from app.voice.base import VoiceConfigurationError, VoiceProviderError
from app.voice.bhashini import BhashiniSpeechService, BhashiniTTSService
from app.voice.factory import get_speech_service, get_tts_service


def test_factory_selects_bhashini_for_stt_and_tts() -> None:
    cfg = Settings(voice_provider="bhashini", tts_provider="")
    assert isinstance(get_speech_service(cfg), BhashiniSpeechService)
    assert isinstance(get_tts_service(cfg), BhashiniTTSService)


def test_bhashini_asr_requires_api_key() -> None:
    service = BhashiniSpeechService(settings=Settings(bhashini_inference_api_key=""))
    with pytest.raises(VoiceConfigurationError):
        asyncio.run(service.transcribe_kn(b"audio-bytes"))


def test_bhashini_asr_transcribes_kannada_recording() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["payload"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "pipelineResponse": [
                    {
                        "taskType": "asr",
                        "output": [{"source": "ಕೆಂಪು"}],
                    }
                ]
            },
        )

    settings = Settings(
        bhashini_inference_api_key="raw-dhruva-key",
        bhashini_language_code="kn",
        bhashini_asr_service_id="ai4bharat/conformer-multilingual-dravidian-gpu--t4",
    )
    service = BhashiniSpeechService(
        settings=settings,
        transport=httpx.MockTransport(handler),
    )

    audio_bytes = b"RIFF-fake-wav"
    result = asyncio.run(
        service.transcribe_kn(audio_bytes, filename="child.wav", content_type="audio/wav")
    )
    assert result.transcript_kn == "ಕೆಂಪು"
    assert result.provider == "bhashini"
    assert captured["url"] == "https://dhruva-api.bhashini.gov.in/services/inference/pipeline"
    assert captured["auth"] == "raw-dhruva-key"
    payload = captured["payload"]
    assert isinstance(payload, dict)
    task = payload["pipelineTasks"][0]
    assert task["taskType"] == "asr"
    assert task["config"]["language"]["sourceLanguage"] == "kn"
    assert task["config"]["audioFormat"] == "wav"
    assert payload["inputData"]["audio"][0]["audioContent"] == base64.b64encode(audio_bytes).decode(
        "ascii"
    )


def test_bhashini_asr_raises_provider_error_on_http_failure() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"detail": "service unavailable"})

    service = BhashiniSpeechService(
        settings=Settings(bhashini_inference_api_key="raw-dhruva-key"),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(VoiceProviderError):
        asyncio.run(service.transcribe_kn(b"fake-audio"))


def test_bhashini_tts_synthesizes_kannada_prompt() -> None:
    expected_audio = b"RIFF-synthesized-wav-bytes"
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("Authorization")
        captured["payload"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "pipelineResponse": [
                    {
                        "taskType": "tts",
                        "audio": [
                            {"audioContent": base64.b64encode(expected_audio).decode("ascii")}
                        ],
                    }
                ]
            },
        )

    settings = Settings(
        bhashini_inference_api_key="raw-dhruva-key",
        bhashini_tts_service_id="ai4bharat/indic-tts-coqui-dravidian-gpu--t4",
        bhashini_tts_gender="female",
    )
    service = BhashiniTTSService(
        settings=settings,
        transport=httpx.MockTransport(handler),
    )

    audio = asyncio.run(service.synthesize_kn("ಈ ಬಣ್ಣ ಯಾವುದು?"))
    assert audio == expected_audio
    assert captured["auth"] == "raw-dhruva-key"
    payload = captured["payload"]
    assert isinstance(payload, dict)
    assert payload["pipelineTasks"][0]["taskType"] == "tts"
    assert payload["pipelineTasks"][0]["config"]["gender"] == "female"
    assert payload["inputData"]["input"][0]["source"] == "ಈ ಬಣ್ಣ ಯಾವುದು?"
