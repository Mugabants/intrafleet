"""Make an existing user an Intrafleet admin. Run from the backend folder:

    python scripts/make_admin.py you@example.com

Intrafleet admins see the Admin area: they create client accounts, add and assign trackers, and can view
the app as any client. Use this once for the first admin; after that, admins invite each other in the app.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `app` imports work from backend/


def main(argv: list[str], engine=None) -> int:
    if len(argv) != 1:
        print("Usage: python scripts/make_admin.py you@example.com")
        return 2

    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.init_db import upgrade
    from app.models import Base, User

    if engine is None:
        from app.db import engine
    Base.metadata.create_all(engine)
    upgrade(engine)
    email = argv[0].strip().lower()
    with Session(engine) as db:
        user = db.scalar(select(User).where(func.lower(User.email) == email))
        if user is None:
            print(f"No user with the email {email}. They need an account first.")
            return 1
        user.is_super_admin = True
        db.commit()
    print(f"{email} is now an Intrafleet admin.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
