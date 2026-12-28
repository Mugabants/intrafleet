"""Set a new password for an existing user. Run from the backend folder:

    python scripts/reset_password.py you@example.com

Asks for the new password (it isn't shown while you type) and signs the user out everywhere.
"""
from __future__ import annotations

import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `app` imports work from backend/


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Usage: python scripts/reset_password.py you@example.com")
        return 2

    from sqlalchemy import func, select, update

    from app.core.password_reset import cancel_links
    from app.core.security import hash_password
    from app.db import SessionLocal
    from app.models import RefreshToken, User

    email = argv[0].strip().lower()
    with SessionLocal() as db:
        user_id = db.scalar(select(User.id).where(func.lower(User.email) == email))
    if user_id is None:
        print(f"No user with the email {email}.")
        return 1
    # Ask with no database session open, so SQLite isn't locked while waiting for typing.
    pw = getpass.getpass(f"New password for {email} (min 10 characters): ")
    if len(pw) < 10 or pw != getpass.getpass("Repeat password: "):
        print("Passwords must match and be at least 10 characters. Nothing was changed.")
        return 1
    with SessionLocal() as db:
        db.get(User, user_id).password_hash = hash_password(pw)
        cancel_links(db, user_id)
        db.execute(update(RefreshToken).where(RefreshToken.user_id == user_id).values(revoked=True))
        db.commit()
    print(f"Password changed for {email}. Sign in with the new one.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
