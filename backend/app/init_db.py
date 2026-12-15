"""Create the app's tables if they don't exist yet. Safe to run on every start.

The project has no migration tool yet, so this only adds missing tables; it never changes or drops
existing ones. Run:  python -m app.init_db
"""
from app.db import engine
from app.models import Base


def main() -> None:
    Base.metadata.create_all(engine)
    print("Database tables ready.")


if __name__ == "__main__":
    main()
