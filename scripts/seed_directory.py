"""CLI utility to seed synthetic Anganwadi, teacher, and child records."""

import argparse
from datetime import date

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.directory import (
    Anganwadi,
    Child,
    ChildTeacherAssignment,
    OperatorAnganwadiAssignment,
    Teacher,
    TeacherAnganwadiAssignment,
)
from app.models.operator import Operator


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed synthetic directory records for development.")
    parser.add_argument(
        "--operator-email",
        required=True,
        help="Existing operator email to grant access to the seeded Anganwadi",
    )
    args = parser.parse_args()

    today = date.today()
    email = args.operator_email.strip().lower()

    with SessionLocal() as db:
        operator = db.scalar(select(Operator).where(Operator.email == email))
        if operator is None:
            raise SystemExit(f"Operator not found for email={email}. Run scripts.seed_operator first.")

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

        op_link = db.scalar(
            select(OperatorAnganwadiAssignment).where(
                OperatorAnganwadiAssignment.operator_id == operator.id,
                OperatorAnganwadiAssignment.anganwadi_id == anganwadi.id,
            )
        )
        if op_link is None:
            db.add(OperatorAnganwadiAssignment(operator_id=operator.id, anganwadi_id=anganwadi.id))

        teacher = db.scalar(select(Teacher).where(Teacher.external_code == "TCH-DEMO-01"))
        if teacher is None:
            teacher = Teacher(external_code="TCH-DEMO-01", display_name="Lakshmi Teacher")
            db.add(teacher)
            db.flush()

        t_link = db.scalar(
            select(TeacherAnganwadiAssignment).where(
                TeacherAnganwadiAssignment.teacher_id == teacher.id,
                TeacherAnganwadiAssignment.anganwadi_id == anganwadi.id,
                TeacherAnganwadiAssignment.end_date.is_(None),
            )
        )
        if t_link is None:
            db.add(
                TeacherAnganwadiAssignment(
                    teacher_id=teacher.id,
                    anganwadi_id=anganwadi.id,
                    start_date=today,
                )
            )

        for code, name in [("CHD-DEMO-01", "Aarav"), ("CHD-DEMO-02", "Ananya")]:
            child = db.scalar(select(Child).where(Child.external_code == code))
            if child is None:
                child = Child(external_code=code, display_name=name)
                db.add(child)
                db.flush()

            c_link = db.scalar(
                select(ChildTeacherAssignment).where(
                    ChildTeacherAssignment.child_id == child.id,
                    ChildTeacherAssignment.end_date.is_(None),
                )
            )
            if c_link is None:
                db.add(
                    ChildTeacherAssignment(
                        child_id=child.id,
                        teacher_id=teacher.id,
                        start_date=today,
                    )
                )

        db.commit()
        print(f"Seeded directory data for operator={email} under {anganwadi.code}")


if __name__ == "__main__":
    main()
