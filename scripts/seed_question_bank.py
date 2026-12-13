"""CLI utility to seed the initial shared Kannada question bank (v1)."""

from datetime import datetime, timezone

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.question_bank import Question, QuestionBankVersion

SAMPLE_QUESTIONS = [
    ("Q-COL-01", 1, "colours", "EASY", "ಈ ಚಿತ್ರದಲ್ಲಿ ಕಾಣುವ ಬಣ್ಣ ಯಾವುದು? (ಕೆಂಪು)", "SPOKEN_WORD", ["ಕೆಂಪು", "red"], "prompts/v1/q_col_01.m4a"),
    ("Q-COL-02", 2, "colours", "EASY", "ಈ ಚಿತ್ರದಲ್ಲಿ ಕಾಣುವ ಬಣ್ಣ ಯಾವುದು? (ನೀಲಿ)", "SPOKEN_WORD", ["ನೀಲಿ", "blue"], "prompts/v1/q_col_02.m4a"),
    ("Q-COL-03", 3, "colours", "MEDIUM", "ಆಕಾಶದ ಬಣ್ಣ ಯಾವುದು?", "SPOKEN_WORD", ["ನೀಲಿ", "blue"], "prompts/v1/q_col_03.m4a"),
    ("Q-COL-04", 4, "colours", "MEDIUM", "ಎಲೆಯ ಬಣ್ಣ ಯಾವುದು?", "SPOKEN_WORD", ["ಹಸಿರು", "green"], "prompts/v1/q_col_04.m4a"),
    ("Q-SHP-01", 5, "shapes", "EASY", "ಈ ಆಕಾರದ ಹೆಸರು ಏನು? (ವೃತ್ತ)", "SPOKEN_WORD", ["ವೃತ್ತ", "ಗೋಳ", "circle"], "prompts/v1/q_shp_01.m4a"),
    ("Q-SHP-02", 6, "shapes", "EASY", "ಈ ಆಕಾರದ ಹೆಸರು ಏನು? (ತ್ರಿಭುಜ)", "SPOKEN_WORD", ["ತ್ರಿಭುಜ", "triangle"], "prompts/v1/q_shp_02.m4a"),
    ("Q-SHP-03", 7, "shapes", "MEDIUM", "ನಾಲ್ಕು ಸಮನಾದ ಬದಿಗಳಿರುವ ಆಕಾರ ಯಾವುದು?", "SPOKEN_WORD", ["ಚೌಕ", "square"], "prompts/v1/q_shp_03.m4a"),
    ("Q-SHP-04", 8, "shapes", "MEDIUM", "ಚಕ್ರದ ಆಕಾರ ಯಾವುದು?", "SPOKEN_WORD", ["ವೃತ್ತ", "ಗೋಳ", "circle"], "prompts/v1/q_shp_04.m4a"),
    ("Q-ANI-01", 9, "animals", "EASY", "ಈ ಪ್ರಾಣಿಯ ಹೆಸರು ಏನು? (ನಾಯಿ)", "SPOKEN_WORD", ["ನಾಯಿ", "dog"], "prompts/v1/q_ani_01.m4a"),
    ("Q-ANI-02", 10, "animals", "EASY", "ಈ ಪ್ರಾಣಿಯ ಹೆಸರು ಏನು? (ಬೆಕ್ಕು)", "SPOKEN_WORD", ["ಬೆಕ್ಕು", "cat"], "prompts/v1/q_ani_02.m4a"),
    ("Q-ANI-03", 11, "animals", "MEDIUM", "ಹಾಲು ಕೊಡುವ ಪ್ರಾಣಿ ಯಾವುದು?", "SPOKEN_WORD", ["ಹಸು", "ಆಕಳು", "ಎಮ್ಮೆ", "cow"], "prompts/v1/q_ani_03.m4a"),
    ("Q-ANI-04", 12, "animals", "MEDIUM", "ಕಾಡಿನ ರಾಜ ಎಂದು ಯಾವ ಪ್ರಾಣಿಯನ್ನು ಕರೆಯುತ್ತಾರೆ?", "SPOKEN_WORD", ["ಸಿಂಹ", "lion"], "prompts/v1/q_ani_04.m4a"),
    ("Q-OBJ-01", 13, "common_objects", "EASY", "ನಾವು ನೀರು ಕುಡಿಯಲು ಏನನ್ನು ಬಳಸುತ್ತೇವೆ?", "SPOKEN_WORD", ["ಲೋಟ", "ಗ್ಲಾಸ್", "glass", "cup"], "prompts/v1/q_obj_01.m4a"),
    ("Q-OBJ-02", 14, "common_objects", "EASY", "ನಾವು ಬರೆಯಲು ಏನನ್ನು ಬಳಸುತ್ತೇವೆ?", "SPOKEN_WORD", ["ಪೆನ್ಸಿಲ್", "ಪೆನ್ನು", "pencil", "pen"], "prompts/v1/q_obj_02.m4a"),
    ("Q-OBJ-03", 15, "common_objects", "MEDIUM", "ಮಳೆಯಿಂದ ರಕ್ಷಣೆ ಪಡೆಯಲು ಏನನ್ನು ಹಿಡಿಯುತ್ತೇವೆ?", "SPOKEN_WORD", ["ಛತ್ರಿ", "ಕೊಡೆ", "umbrella"], "prompts/v1/q_obj_03.m4a"),
    ("Q-OBJ-04", 16, "common_objects", "MEDIUM", "ರಾತ್ರಿ ಬೆಳಕು ನೀಡುವ ವಸ್ತು ಯಾವುದು?", "SPOKEN_WORD", ["ದೀಪ", "ಬಲ್ಬ್", "lamp", "bulb"], "prompts/v1/q_obj_04.m4a"),
]


def main() -> None:
    with SessionLocal() as db:
        bank = db.scalar(
            select(QuestionBankVersion).where(
                QuestionBankVersion.bank_key == "COMMON_LITERACY",
                QuestionBankVersion.version_label == "v1",
            )
        )
        if bank is None:
            bank = QuestionBankVersion(
                bank_key="COMMON_LITERACY",
                version_label="v1",
                status="PUBLISHED",
                published_at=datetime.now(timezone.utc),
            )
            db.add(bank)
            db.flush()

        existing_codes = set(
            db.scalars(select(Question.question_code).where(Question.bank_version_id == bank.id)).all()
        )
        added = 0
        for code, seq, topic, diff, prompt_kn, ans_type, expected, audio_key in SAMPLE_QUESTIONS:
            if code in existing_codes:
                continue
            db.add(
                Question(
                    bank_version_id=bank.id,
                    question_code=code,
                    sequence_no=seq,
                    topic=topic,
                    difficulty_level=diff,
                    prompt_kn=prompt_kn,
                    answer_type=ans_type,
                    expected_answers_json={"accepted": expected},
                    prompt_audio_asset_key=audio_key,
                )
            )
            added += 1

        db.commit()
        print(f"Seeded question bank {bank.bank_key} {bank.version_label} (added {added} questions)")


if __name__ == "__main__":
    main()
