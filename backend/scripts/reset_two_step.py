"""Turn off two-step sign-in for an Intrafleet admin who lost their phone and their recovery codes. Another admin can
do this in the app (Admin, Admins, Reset two-step); this is for when there is nobody else. Run from the backend folder
(on a server: dc exec backend ...):

    python scripts/reset_two_step.py you@example.com

They are signed out everywhere, and set it up again when they next sign in with their password.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `app` imports work from backend/


def main(argv: list[str], engine=None) -> int:
    if len(argv) != 1:
        print("Usage: python scripts/reset_two_step.py you@example.com")
        return 2

    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.api.deps import audit
    from app.core import two_step
    from app.core.sessions import end_all_sessions
    from app.models import User

    if engine is None:
        from app.db import engine
    with Session(engine) as db:
        user = db.scalar(select(User).where(func.lower(User.email) == argv[0].strip().lower()))
        if user is None:
            print("No account with that email.")
            return 1
        two_step.forget(db, user)
        end_all_sessions(db, user.id)
        audit(db, None, "two_step_reset", "user", str(user.id), {"from": "server"})
        db.commit()
    print("Two-step sign-in is off. They set it up again when they next sign in.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
