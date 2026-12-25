"""CLI utility to seed educational Kannada questions into the shared question bank."""

import argparse
from datetime import datetime, timezone

from sqlalchemy import delete, select

from app.db.session import SessionLocal
from app.models.assessment import AssessmentCycle
from app.models.question_bank import Question, QuestionBankVersion

EDUCATIONAL_QUESTIONS = [
    # Foundational Kannada letters & phonics
    (
        "Q-LET-01",
        1,
        "kannada_letters",
        "EASY",
        "ಕನ್ನಡ ವರ್ಣಮಾಲೆಯ ಮೊದಲ ಅಕ್ಷರ ಯಾವುದು?",
        "SPOKEN_WORD",
        ["ಅ", "a"],
        "prompts/v1/q_let_01.wav",
    ),
    (
        "Q-LET-02",
        2,
        "kannada_letters",
        "EASY",
        "'ಅ' ಅಕ್ಷರದ ನಂತರ ಬರುವ ಅಕ್ಷರ ಯಾವುದು?",
        "SPOKEN_WORD",
        ["ಆ", "aa"],
        "prompts/v1/q_let_02.wav",
    ),
    (
        "Q-LET-03",
        3,
        "kannada_letters",
        "MEDIUM",
        "'ಅಮ್ಮ' ಎಂಬ ಪದ ಯಾವ ಅಕ್ಷರದಿಂದ ಪ್ರಾರಂಭವಾಗುತ್ತದೆ?",
        "SPOKEN_WORD",
        ["ಅ", "a"],
        "prompts/v1/q_let_03.wav",
    ),
    (
        "Q-LET-04",
        4,
        "kannada_letters",
        "MEDIUM",
        "'ಕಮಲ' ಎಂಬ ಪದ ಯಾವ ಅಕ್ಷರದಿಂದ ಪ್ರಾರಂಭವಾಗುತ್ತದೆ?",
        "SPOKEN_WORD",
        ["ಕ", "ka"],
        "prompts/v1/q_let_04.wav",
    ),
    # Foundational numeracy
    (
        "Q-NUM-01",
        5,
        "numbers",
        "EASY",
        "ಒಂದರ ನಂತರ ಬರುವ ಸಂಖ್ಯೆ ಯಾವುದು?",
        "SPOKEN_WORD",
        ["ಎರಡು", "2", "two"],
        "prompts/v1/q_num_01.wav",
    ),
    (
        "Q-NUM-02",
        6,
        "numbers",
        "EASY",
        "ಮೂರರ ನಂತರ ಬರುವ ಸಂಖ್ಯೆ ಯಾವುದು?",
        "SPOKEN_WORD",
        ["ನಾಲ್ಕು", "4", "four"],
        "prompts/v1/q_num_02.wav",
    ),
    (
        "Q-NUM-03",
        7,
        "numbers",
        "MEDIUM",
        "ನಮ್ಮ ಒಂದು ಕೈಯಲ್ಲಿ ಎಷ್ಟು ಬೆರಳುಗಳು ಇರುತ್ತವೆ?",
        "SPOKEN_WORD",
        ["ಐದು", "5", "five"],
        "prompts/v1/q_num_03.wav",
    ),
    (
        "Q-NUM-04",
        8,
        "numbers",
        "MEDIUM",
        "ಎರಡು ಮತ್ತು ಒಂದು ಸೇರಿಸಿದರೆ ಎಷ್ಟು ಆಗುತ್ತದೆ?",
        "SPOKEN_WORD",
        ["ಮೂರು", "3", "three"],
        "prompts/v1/q_num_04.wav",
    ),
    # Early nature & environmental literacy
    (
        "Q-NAT-01",
        9,
        "nature_science",
        "EASY",
        "ಮರದ ಎಲೆಗಳು ಸಾಮಾನ್ಯವಾಗಿ ಯಾವ ಬಣ್ಣದಲ್ಲಿ ಇರುತ್ತವೆ?",
        "SPOKEN_WORD",
        ["ಹಸಿರು", "green"],
        "prompts/v1/q_nat_01.wav",
    ),
    (
        "Q-NAT-02",
        10,
        "nature_science",
        "EASY",
        "ಹಗಲಿನಲ್ಲಿ ಆಕಾಶದಲ್ಲಿ ಬೆಳಕು ನೀಡುವ ನಕ್ಷತ್ರ ಯಾವುದು?",
        "SPOKEN_WORD",
        ["ಸೂರ್ಯ", "sun"],
        "prompts/v1/q_nat_02.wav",
    ),
    (
        "Q-NAT-03",
        11,
        "nature_science",
        "MEDIUM",
        "ಮಳೆ ಬಂದಾಗ ಆಕಾಶದಲ್ಲಿ ಕಾಣುವ ಏಳು ಬಣ್ಣಗಳ ಕಮಾನು ಯಾವುದು?",
        "SPOKEN_WORD",
        ["ಕಾಮನಬಿಲ್ಲು", "ಇಂದ್ರಧನುಸ್ಸು", "rainbow"],
        "prompts/v1/q_nat_03.wav",
    ),
    (
        "Q-NAT-04",
        12,
        "nature_science",
        "MEDIUM",
        "ಸಸ್ಯಗಳು ಬೆಳೆಯಲು ಮಣ್ಣಿನ ಜೊತೆಗೆ ಏನು ಬೇಕು?",
        "SPOKEN_WORD",
        ["ನೀರು", "ಬೆಳಕು", "ಸೂರ್ಯನ ಬೆಳಕು", "water", "sunlight"],
        "prompts/v1/q_nat_04.wav",
    ),
    # Foundational vocabulary & concepts
    (
        "Q-VOC-01",
        13,
        "vocabulary_concepts",
        "EASY",
        "ನಾವು ಕೇಳಲು ದೇಹದ ಯಾವ ಅಂಗವನ್ನು ಬಳಸುತ್ತೇವೆ?",
        "SPOKEN_WORD",
        ["ಕಿವಿ", "ಕಿವಿಗಳು", "ear", "ears"],
        "prompts/v1/q_voc_01.wav",
    ),
    (
        "Q-VOC-02",
        14,
        "vocabulary_concepts",
        "EASY",
        "ನಾವು ನೋಡಲು ದೇಹದ ಯಾವ ಅಂಗವನ್ನು ಬಳಸುತ್ತೇವೆ?",
        "SPOKEN_WORD",
        ["ಕಣ್ಣು", "ಕಣ್ಣುಗಳು", "eye", "eyes"],
        "prompts/v1/q_voc_02.wav",
    ),
    (
        "Q-VOC-03",
        15,
        "vocabulary_concepts",
        "MEDIUM",
        "'ದೊಡ್ಡದು' ಎಂಬ ಪದದ ವಿರುದ್ಧ ಪದ ಯಾವುದು?",
        "SPOKEN_WORD",
        ["ಚಿಕ್ಕದು", "ಸಣ್ಣದು", "small"],
        "prompts/v1/q_voc_03.wav",
    ),
    (
        "Q-VOC-04",
        16,
        "vocabulary_concepts",
        "MEDIUM",
        "ಒಂದು ವಾರದಲ್ಲಿ ಎಷ್ಟು ದಿನಗಳು ಇರುತ್ತವೆ?",
        "SPOKEN_WORD",
        ["ಏಳು", "7", "seven"],
        "prompts/v1/q_voc_04.wav",
    ),
]


def _insert_questions(db, bank: QuestionBankVersion) -> int:
    existing_codes = set(
        db.scalars(select(Question.question_code).where(Question.bank_version_id == bank.id)).all()
    )
    added = 0
    for code, seq, topic, diff, prompt_kn, ans_type, expected, audio_key in EDUCATIONAL_QUESTIONS:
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
                prompt_audio_asset_key=audio_key.replace("/v1/", f"/{bank.version_label}/"),
            )
        )
        added += 1
    return added


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed educational Kannada question bank.")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Replace unreferenced v1 questions or publish a new version if v1 is already in use.",
    )
    args = parser.parse_args()

    with SessionLocal() as db:
        active = db.scalar(
            select(QuestionBankVersion).where(
                QuestionBankVersion.bank_key == "COMMON_LITERACY",
                QuestionBankVersion.status == "PUBLISHED",
            )
        )

        if active is None:
            bank = QuestionBankVersion(
                bank_key="COMMON_LITERACY",
                version_label="v1",
                status="PUBLISHED",
                published_at=datetime.now(timezone.utc),
            )
            db.add(bank)
            db.flush()
            added = _insert_questions(db, bank)
            db.commit()
            print(f"Seeded {bank.bank_key} {bank.version_label} (added {added} questions)")
            return

        if args.refresh:
            has_cycles = db.scalar(
                select(AssessmentCycle.id).where(AssessmentCycle.bank_version_id == active.id).limit(1)
            )
            if has_cycles is None:
                db.execute(delete(Question).where(Question.bank_version_id == active.id))
                db.flush()
                added = _insert_questions(db, active)
                db.commit()
                print(
                    f"Refreshed {active.bank_key} {active.version_label} with {added} educational questions"
                )
                return

            # Active bank already has cycles: retire it and publish the next immutable version
            active.status = "RETIRED"
            db.flush()
            existing_count = len(
                db.scalars(
                    select(QuestionBankVersion.id).where(
                        QuestionBankVersion.bank_key == "COMMON_LITERACY"
                    )
                ).all()
            )
            next_label = f"v{existing_count + 1}"
            new_bank = QuestionBankVersion(
                bank_key="COMMON_LITERACY",
                version_label=next_label,
                status="PUBLISHED",
                published_at=datetime.now(timezone.utc),
            )
            db.add(new_bank)
            db.flush()
            added = _insert_questions(db, new_bank)
            db.commit()
            print(
                f"Retired {active.version_label} and published {new_bank.bank_key} "
                f"{new_bank.version_label} ({added} educational questions)"
            )
            return

        added = _insert_questions(db, active)
        db.commit()
        print(f"Updated {active.bank_key} {active.version_label} (added {added} questions)")


if __name__ == "__main__":
    main()
