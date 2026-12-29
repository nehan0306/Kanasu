"""CLI utility to seed synthetic Anganwadi, teacher, and child records for frontend testing."""

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.directory import Anganwadi, Child, Teacher

DEMO_DIRECTORY = [
    {
        "code": "AWC-DEMO-01",
        "name": "Demo Anganwadi Centre 01",
        "district": "Bengaluru Urban",
        "taluk": "Bengaluru South",
        "teachers": [
            {
                "external_code": "TCH-DEMO-01",
                "display_name": "Lakshmi Teacher",
                "children": [
                    ("CHD-DEMO-01", "Aarav"),
                    ("CHD-DEMO-02", "Ananya"),
                    ("CHD-DEMO-03", "Darshan"),
                    ("CHD-DEMO-04", "Divya"),
                    ("CHD-DEMO-05", "Karthik"),
                ],
            },
            {
                "external_code": "TCH-DEMO-02",
                "display_name": "Kavitha Teacher",
                "children": [
                    ("CHD-DEMO-06", "Meghana"),
                    ("CHD-DEMO-07", "Nikhil"),
                    ("CHD-DEMO-08", "Pavithra"),
                    ("CHD-DEMO-09", "Rohan"),
                    ("CHD-DEMO-10", "Spoorthi"),
                ],
            },
        ],
    },
    {
        "code": "AWC-DEMO-02",
        "name": "Malleshwaram Anganwadi Centre 02",
        "district": "Bengaluru Urban",
        "taluk": "Bengaluru North",
        "teachers": [
            {
                "external_code": "TCH-DEMO-03",
                "display_name": "Meena Teacher",
                "children": [
                    ("CHD-DEMO-11", "Aditi"),
                    ("CHD-DEMO-12", "Bhuvan"),
                    ("CHD-DEMO-13", "Chaitra"),
                    ("CHD-DEMO-14", "Gagan"),
                    ("CHD-DEMO-15", "Harshitha"),
                ],
            },
            {
                "external_code": "TCH-DEMO-04",
                "display_name": "Savitha Teacher",
                "children": [
                    ("CHD-DEMO-16", "Keerthi"),
                    ("CHD-DEMO-17", "Manoj"),
                    ("CHD-DEMO-18", "Nandini"),
                    ("CHD-DEMO-19", "Pranav"),
                    ("CHD-DEMO-20", "Shreya"),
                ],
            },
        ],
    },
    {
        "code": "AWC-DEMO-03",
        "name": "Mysuru Anganwadi Centre 03",
        "district": "Mysuru",
        "taluk": "Mysuru",
        "teachers": [
            {
                "external_code": "TCH-DEMO-05",
                "display_name": "Radha Teacher",
                "children": [
                    ("CHD-DEMO-21", "Surya"),
                    ("CHD-DEMO-22", "Tanvi"),
                    ("CHD-DEMO-23", "Varun"),
                ],
            },
        ],
    },
]


def main() -> None:
    added_awcs = 0
    added_teachers = 0
    added_children = 0

    with SessionLocal() as db:
        for awc_data in DEMO_DIRECTORY:
            anganwadi = db.scalar(select(Anganwadi).where(Anganwadi.code == awc_data["code"]))
            if anganwadi is None:
                anganwadi = Anganwadi(
                    code=awc_data["code"],
                    name=awc_data["name"],
                    district=awc_data["district"],
                    taluk=awc_data["taluk"],
                )
                db.add(anganwadi)
                db.flush()
                added_awcs += 1

            for t_data in awc_data["teachers"]:
                teacher = db.scalar(
                    select(Teacher).where(Teacher.external_code == t_data["external_code"])
                )
                if teacher is None:
                    teacher = Teacher(
                        anganwadi_id=anganwadi.id,
                        external_code=t_data["external_code"],
                        display_name=t_data["display_name"],
                    )
                    db.add(teacher)
                    db.flush()
                    added_teachers += 1

                for child_code, child_name in t_data["children"]:
                    child = db.scalar(select(Child).where(Child.external_code == child_code))
                    if child is None:
                        db.add(
                            Child(
                                teacher_id=teacher.id,
                                external_code=child_code,
                                display_name=child_name,
                            )
                        )
                        added_children += 1

        db.commit()
        print(
            f"Seeded directory data: +{added_awcs} Anganwadis, "
            f"+{added_teachers} teachers, +{added_children} children "
            "(totals: 3 Anganwadis, 5 teachers, 23 children)"
        )


if __name__ == "__main__":
    main()
