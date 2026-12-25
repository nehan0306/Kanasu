"""CLI utility to seed synthetic Anganwadi, teacher, and child records."""

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.directory import Anganwadi, Child, Teacher


def main() -> None:
    with SessionLocal() as db:
        anganwadi = db.scalar(select(Anganwadi).where(Anganwadi.code == "AWC-DEMO-01"))
        if anganwadi is None:
            anganwadi = Anganwadi(
                code="AWC-DEMO-01",
                name="Demo Anganwadi Centre 01",
                district="Bengaluru Urban",
                taluk="Bengaluru South",
            )
            db.add(anganwadi)
            db.flush()

        teacher = db.scalar(select(Teacher).where(Teacher.external_code == "TCH-DEMO-01"))
        if teacher is None:
            teacher = Teacher(
                anganwadi_id=anganwadi.id,
                external_code="TCH-DEMO-01",
                display_name="Lakshmi Teacher",
            )
            db.add(teacher)
            db.flush()

        for code, name in [("CHD-DEMO-01", "Aarav"), ("CHD-DEMO-02", "Ananya")]:
            child = db.scalar(select(Child).where(Child.external_code == code))
            if child is None:
                db.add(
                    Child(
                        teacher_id=teacher.id,
                        external_code=code,
                        display_name=name,
                    )
                )

        db.commit()
        print(f"Seeded directory data under {anganwadi.code}")


if __name__ == "__main__":
    main()
