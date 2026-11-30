"""Idempotent migration: ensure framework_articles.t1_approved exists.

WQ-ARCH-08 added the ``t1_approved`` authority marker to FrameworkArticleModel
(runtime/compliance/dynamic_frameworks/models.py:60). On a FRESH database
``Base.metadata.create_all()`` already creates the column, so no migration is
needed. On a PRE-EXISTING database whose ``framework_articles`` table predates
WQ-ARCH-08, ``create_all`` will NOT alter the table — this script adds the
column.

Behaviour:
  - No ``framework_articles`` table  -> nothing to do (create_all will build it
    correctly on next app start). Reports and exits 0.
  - Column already present           -> no-op. Reports and exits 0.
  - Column missing                   -> ADD COLUMN BOOLEAN NOT NULL DEFAULT false.
    Existing rows backfill to False (fail-closed: an unmarked high article is
    capped to T2 at resolve-time until re-approved). Exits 0 on success.

Safe to run repeatedly and against any backend (sqlite / postgres). Reads the
target from DATABASE_URL — the SAME var the app's factory uses
(runtime/compliance/dynamic_frameworks/factory.py:55).

Usage:
    DATABASE_URL=postgresql://user:pass@host:5432/dbname \\
        python tools/migrations/add_t1_approved_column.py

    # dry run (report what it WOULD do, change nothing):
    DATABASE_URL=... python tools/migrations/add_t1_approved_column.py --dry-run
"""
from __future__ import annotations

import sys
from os import environ

from sqlalchemy import create_engine, inspect, text


_TABLE = "framework_articles"
_COLUMN = "t1_approved"
# server_default false() so existing rows backfill to False on ADD COLUMN.
# Quote-free, ANSI-portable across sqlite + postgres.
_ALTER_SQL = (
    f"ALTER TABLE {_TABLE} ADD COLUMN {_COLUMN} BOOLEAN NOT NULL DEFAULT false"
)


def main() -> int:
    dry_run = "--dry-run" in sys.argv

    url = environ.get("DATABASE_URL")
    if not url:
        print("ERROR: DATABASE_URL not set. Refusing to run against an unknown DB.")
        return 2

    # Never silently hit an in-memory throwaway DB in prod ops.
    if url.strip() in ("sqlite:///:memory:", "sqlite://"):
        print(f"ERROR: DATABASE_URL is an in-memory DB ({url!r}); nothing to migrate.")
        return 2

    # Mask credentials in the echoed target.
    safe_url = url
    if "@" in url:
        safe_url = url.split("@", 1)[0].rsplit(":", 1)[0] + ":***@" + url.split("@", 1)[1]
    print(f"Target DATABASE_URL: {safe_url}")

    engine = create_engine(url)
    insp = inspect(engine)

    if _TABLE not in insp.get_table_names():
        print(
            f"No '{_TABLE}' table present. Nothing to migrate — "
            f"Base.metadata.create_all() will create it with '{_COLUMN}' on next app start."
        )
        return 0

    existing_cols = {c["name"] for c in insp.get_columns(_TABLE)}
    if _COLUMN in existing_cols:
        print(f"Column '{_TABLE}.{_COLUMN}' already present. No-op.")
        return 0

    print(f"Column '{_TABLE}.{_COLUMN}' MISSING.")
    print(f"  SQL: {_ALTER_SQL}")
    if dry_run:
        print("  --dry-run: not executing. Existing rows WOULD backfill to False (fail-closed).")
        return 0

    with engine.begin() as conn:
        conn.execute(text(_ALTER_SQL))

    # Verify the column now exists (independent re-inspect, fresh connection).
    insp2 = inspect(create_engine(url))
    if _COLUMN in {c["name"] for c in insp2.get_columns(_TABLE)}:
        print(f"  DONE: '{_TABLE}.{_COLUMN}' added. Existing rows backfilled to False (fail-closed).")
        return 0

    print(f"  ERROR: ALTER executed but '{_COLUMN}' not found on re-inspect. Investigate.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
