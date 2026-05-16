from __future__ import annotations

from sqlalchemy import text

from .db import db


def ensure_schema_updated() -> None:
    """
    Lightweight schema updates for SQLite in-place deployments.
    This app uses db.create_all(); for new columns we apply ALTER TABLE
    to avoid data loss and keep upgrades simple.
    """
    _add_column_if_missing("service_history", "master_note", "TEXT")


def _add_column_if_missing(table: str, column: str, ddl_type: str) -> None:
    cols = db.session.execute(text(f"PRAGMA table_info({table})")).mappings().all()
    existing = {c["name"] for c in cols}
    if column in existing:
        return
    db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl_type}"))
    db.session.commit()

