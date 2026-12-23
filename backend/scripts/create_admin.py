"""Create an Intrafleet admin with a temporary password. Run from the backend folder:

    python scripts/create_admin.py person@example.com "Their Name"

Prints a random temporary password to pass on to them. They sign in with it and must choose their own
password before they can use the app. For a new admin who can set their own password straight away,
make_admin.py's invite link is the alternative.
"""
from __future__ import annotations

import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `app` imports work from backend/


def main(argv: list[str], engine=None) -> int:
    if len(argv) != 2:
        print('Usage: python scripts/create_admin.py person@example.com "Their Name"')
        return 2

    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.core.security import hash_password
    from app.init_db import upgrade
    from app.models import Base, User

    if engine is None:
        from app.db import engine
    Base.metadata.create_all(engine)
    upgrade(engine)
    email, name = argv[0].strip().lower(), argv[1].strip()
    with Session(engine) as db:
        if db.scalar(select(User.id).where(func.lower(User.email) == email)):
            print(f"{email} already has an account. Nothing was changed (use make_admin.py to make it an admin).")
            return 1
        temp = secrets.token_urlsafe(9)  # 12 characters
        db.add(User(email=email, full_name=name or email, password_hash=hash_password(temp),
                    is_super_admin=True, must_change_password=True))
        db.commit()
    print(f"{email} is now an Intrafleet admin.\nTemporary password: {temp}\n"
          "They must choose their own password the first time they sign in.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
