"""Operations commands: python -m dealerdefense.cli <seed | make-admin EMAIL | openapi PATH | generate-keys>"""

from __future__ import annotations

import json
import secrets
import sys
from pathlib import Path

from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from .core.db import session_factory
from .models import FeatureFlag, Plan, User
from .services.audit import security_event
from .services.usage import DEFAULT_FLAGS, DEFAULT_PLANS


def seed() -> None:
    """Adds missing plans and flags. Never overwrites what an administrator changed."""
    with session_factory()() as db:
        for p in DEFAULT_PLANS:
            db.execute(insert(Plan).values(**p).on_conflict_do_nothing())
        for key, text in DEFAULT_FLAGS.items():
            db.execute(insert(FeatureFlag).values(key=key, enabled=True, description=text).on_conflict_do_nothing())
        db.commit()


def make_admin(email: str) -> None:
    with session_factory()() as db:
        user = db.scalar(select(User).where(User.email == email.strip().lower()))
        if user is None:
            sys.exit("No account has that email. Register it first.")
        user.role = "admin"
        security_event(db, "admin_granted_by_cli", "warning", user_id=user.id)
        db.commit()
    print("Done")


def main() -> None:
    match sys.argv[1:]:
        case ["seed"]:
            seed()
        case ["make-admin", email]:
            make_admin(email)
        case ["openapi", path]:
            from .api.app import app

            Path(path).write_text(json.dumps(app.openapi(), indent=1))
        case ["generate-keys"]:
            print(f"DD_SECRET_KEY={secrets.token_urlsafe(48)}\nDD_ENCRYPTION_KEYS={Fernet.generate_key().decode()}")
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
