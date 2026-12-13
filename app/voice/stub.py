from app.voice.base import EvaluationResult, TranscriptResult


class StubSpeechService:
    """Development/CI stub for Kannada speech-to-text transcription."""

    async def transcribe_kn(
        self,
        audio_bytes: bytes,
        filename: str = "recording.m4a",
        content_type: str = "audio/mp4",
    ) -> TranscriptResult:
        _ = (filename, content_type)
        if not audio_bytes:
            return TranscriptResult(transcript_kn="", confidence=0.0, provider="stub")
        return TranscriptResult(
            transcript_kn="ಕೆಂಪು",
            confidence=0.95,
            provider="stub",
        )


def evaluate_transcript_against_expected(
    transcript: str,
    expected_answers_json: dict | list,
) -> EvaluationResult:
    """Evaluate a Kannada transcript server-side against expected answers."""
    normalized = transcript.strip().lower()
    if not normalized:
        return EvaluationResult(
            is_correct=False,
            score=0.0,
            evaluation_status="COMPLETED",
            notes="Empty transcript",
        )

    if isinstance(expected_answers_json, dict):
        accepted = expected_answers_json.get("accepted", [])
    elif isinstance(expected_answers_json, list):
        accepted = expected_answers_json
    else:
        accepted = []

    matched = any(
        isinstance(ans, str) and ans.strip().lower() in normalized
        for ans in accepted
    )
    return EvaluationResult(
        is_correct=matched,
        score=1.0 if matched else 0.0,
        evaluation_status="COMPLETED",
    )
