"""CLI utility to allowlist or update an authorized operator email."""

import argparse

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.operator import Operator


def main() -> None:
    parser = argparse.ArgumentParser(description="Allowlist a Google Sign-In operator.")
    parser.add_argument("--email", required=True, help="Operator Google email address")
    parser.add_argument("--name", default=None, help="Optional operator display name")
    parser.add_argument(
        "--inactive",
        action="store_true",
        help="Create or update the operator as inactive",
    )
    args = parser.parse_args()

    normalized_email = args.email.strip().lower()
    with SessionLocal() as db:
        operator = db.scalar(select(Operator).where(Operator.email == normalized_email))
        if operator is None:
            operator = Operator(
                email=normalized_email,
                display_name=args.name,
                is_active=not args.inactive,
            )
            db.add(operator)
            action = "Created"
        else:
            if args.name is not None:
                operator.display_name = args.name
            operator.is_active = not args.inactive
            action = "Updated"

        db.commit()
        db.refresh(operator)
        print(f"{action} operator id={operator.id} email={operator.email} active={operator.is_active}")


if __name__ == "__main__":
    main()
