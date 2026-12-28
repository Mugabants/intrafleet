"""Make someone an Intrafleet admin. Run from the backend folder (on a server: dc exec backend ...):

    python scripts/make_admin.py you@example.com

If the email already has an account, it becomes an admin. If it doesn't (a fresh server has no users),
this prints a one-time invite link: open it, choose a password, and you're an admin.

Intrafleet admins see the Admin area: they create client accounts, add and assign trackers, and can view
the app as any client. Use this once for the first admin; after that, admins invite each other in the app.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `app` imports work from backend/


def invite_link(token: str) -> str:
    domain = os.environ.get("APP_DOMAIN", "").strip()
    return f"https://{domain}/invite/{token}" if domain else f"http://localhost:3000/invite/{token}"


def main(argv: list[str], engine=None) -> int:
    if len(argv) != 1:
        print("Usage: python scripts/make_admin.py you@example.com")
        return 2

    from datetime import datetime, timedelta, timezone

    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.api.team import INVITE_DAYS
    from app.core.password_reset import cancel_links
    from app.core.security import new_refresh_token
    from app.init_db import upgrade
    from app.models import Base, PlatformInvitation, User

    if engine is None:
        from app.db import engine
    Base.metadata.create_all(engine)
    upgrade(engine)
    email = argv[0].strip().lower()
    with Session(engine) as db:
        user = db.scalar(select(User).where(func.lower(User.email) == email))
        if user is None:
            raw, hashed = new_refresh_token()
            db.add(PlatformInvitation(email=email, token_hash=hashed,
                                      expires_at=datetime.now(timezone.utc) + timedelta(days=INVITE_DAYS)))
            db.commit()
            print(f"No account for {email} yet. Open this link within {INVITE_DAYS} days to set a password "
                  f"and become an Intrafleet admin (it works once):\n\n  {invite_link(raw)}\n")
            return 0
        user.is_super_admin = True
        cancel_links(db, user.id)  # their client's admin may have seen one
        db.commit()
    print(f"{email} is now an Intrafleet admin.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
