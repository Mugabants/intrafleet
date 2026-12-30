"""Create the app's tables if they don't exist yet, and add columns that newer code needs. Safe to run on
every start.

The project has no migration tool yet: create_all only adds missing tables, so columns added to existing
tables are listed in COLUMNS and added by upgrade(). Nothing is ever changed or dropped. Run:
    python -m app.init_db
"""
from sqlalchemy import Engine, inspect, text
from sqlalchemy.engine import Dialect

from app.db import engine
from app.models import Base

# (table, column, SQL type) added after the table first shipped
COLUMNS = [("vehicles", "tracker_assigned_at", "TIMESTAMPTZ"),
           ("users", "must_change_password", "BOOLEAN NOT NULL DEFAULT FALSE"),
           ("vehicles", "speed_limit_kmh", "FLOAT"), ("vehicles", "alert_emails", "JSON"),
           ("alerts", "started_at", "TIMESTAMPTZ"), ("alerts", "top_speed_kmh", "FLOAT"), ("alerts", "limit_kmh", "FLOAT"),
           ("alerts", "lat", "FLOAT"), ("alerts", "lon", "FLOAT"), ("alerts", "email_status", "VARCHAR(20)"),
           ("alerts", "zone_id", "UUID"), ("alerts", "place", "VARCHAR(160)"),
           ("vehicles", "sms_number", "VARCHAR(20)"), ("vehicles", "tracker_sms_status", "VARCHAR(20)"),
           ("vehicles", "tracker_sms_at", "TIMESTAMPTZ"), ("refresh_tokens", "family", "UUID"),
           ("users", "mfa_pending_secret", "VARCHAR(64)"), ("users", "mfa_last_step", "INTEGER"),
           ("users", "password_by_link", "BOOLEAN NOT NULL DEFAULT FALSE"),
           ("vehicles", "engine_cutoff_fitted", "BOOLEAN NOT NULL DEFAULT FALSE")]


def column_sql(kind: str, dialect: Dialect) -> str:
    """SQL type for a COLUMNS kind. Time-zone-aware timestamps must stay aware on Postgres."""
    if kind == "TIMESTAMPTZ":
        return "TIMESTAMP WITH TIME ZONE" if dialect.name == "postgresql" else "TIMESTAMP"
    if kind == "UUID":  # how SQLAlchemy stores uuid.UUID on each database
        return "UUID" if dialect.name == "postgresql" else "CHAR(32)"
    if kind == "FLOAT":
        return "DOUBLE PRECISION" if dialect.name == "postgresql" else "FLOAT"
    return kind


def upgrade(eng: Engine) -> list[str]:
    """Add any missing columns from COLUMNS; returns the ones added, as "table.column"."""
    insp = inspect(eng)
    tables = set(insp.get_table_names())
    added = []
    with eng.begin() as conn:
        for table, column, sql_type in COLUMNS:
            if table in tables and column not in {c["name"] for c in insp.get_columns(table)}:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {column_sql(sql_type, eng.dialect)}"))
                added.append(f"{table}.{column}")
    return added


def main() -> None:
    Base.metadata.create_all(engine)
    for name in upgrade(engine):
        print(f"Added column {name}.")
    print("Database tables ready.")


if __name__ == "__main__":
    main()
