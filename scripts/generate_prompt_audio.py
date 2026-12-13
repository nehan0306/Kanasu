"""CLI utility to pre-generate Kannada prompt audio via ElevenLabs TTS and upload to S3/MinIO."""

import argparse
import asyncio

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.question_bank import Question
from app.services.question_bank_service import get_active_question_bank_version
from app.services.storage_service import upload_audio_bytes
from app.voice.factory import get_tts_service


async def _generate_all(overwrite: bool = False) -> None:
    tts_service = get_tts_service()
    with SessionLocal() as db:
        bank = get_active_question_bank_version(db)
        questions = list(
            db.scalars(
                select(Question)
                .where(Question.bank_version_id == bank.id)
                .order_by(Question.sequence_no)
            ).all()
        )

        generated = 0
        for question in questions:
            asset_key = (
                question.prompt_audio_asset_key
                or f"prompts/{bank.version_label}/{question.question_code.lower()}.mp3"
            )
            if question.prompt_audio_asset_key and not overwrite:
                continue

            audio_bytes = await tts_service.synthesize_kn(question.prompt_kn)
            upload_audio_bytes(
                object_key=asset_key,
                data=audio_bytes,
                content_type="audio/mpeg",
            )
            question.prompt_audio_asset_key = asset_key
            generated += 1
            print(f"Generated and uploaded {asset_key} ({len(audio_bytes)} bytes)")

        db.commit()
        print(f"Completed prompt audio generation for {bank.version_label}: {generated} files.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pre-generate Kannada prompt audio for the active question bank using ElevenLabs."
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Regenerate audio even if prompt_audio_asset_key is already set",
    )
    args = parser.parse_args()
    asyncio.run(_generate_all(overwrite=args.overwrite))


if __name__ == "__main__":
    main()
