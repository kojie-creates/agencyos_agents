"""
MeteringStore -- WQ-UNI-3178 (Items 1+3)
========================================
PG-backed distributed counter for metering events.

Replaces the in-memory dict in MeteringService with a Postgres-backed
atomic upsert. Survives process restart. Concurrent-safe across N nodes.

Governing Rule:
  OBEXGATE metering records what the system does, not what the system decides.
  MeteringStore is a counter store only -- it does not compute billing amounts,
  enforce tier limits, or expose payload content.

Table schema (metering_counts):
    tenant_id       TEXT NOT NULL
    period_start    TEXT NOT NULL  -- ISO8601, e.g. "2026-05-01T00:00:00Z"
    event_category  TEXT NOT NULL  -- admission|enforcement|violation|verification|egress
    count           INTEGER NOT NULL DEFAULT 0
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
    PRIMARY KEY (tenant_id, period_start, event_category)

Write path: INSERT ... ON CONFLICT DO UPDATE SET count = count + 1
Read path:  SELECT by tenant_id + period_start
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from src.protocols.runtime.metering.metering_models import (
    METERING_CATEGORIES,
    MeteringExport,
    MeteringCaptureError,
    METERING_CAPTURE_FAILURE,
)

if TYPE_CHECKING:
    from src.protocols.runtime.persistence.backend import Backend


class MeteringStoreError(RuntimeError):
    """
    Raised when MeteringStore encounters a persistent failure.

    Base: RuntimeError (per MeteringCaptureError precedent).
    """


class MeteringStore:
    """
    PG-backed distributed metering counter store.

    Wraps a Backend instance (PostgresBackend) to provide atomic
    increment and query operations on the metering_counts table.

    Thread-safe by virtue of Postgres transaction isolation.
    Concurrent-safe across N nodes via atomic upsert.
    """

    TABLE = "metering_counts"

    def __init__(self, db_backend: Backend) -> None:
        """
        Parameters
        ----------
        db_backend:
            A Backend instance (expected: PostgresBackend).
        """
        self._db = db_backend

    # ------------------------------------------------------------------
    # Write path
    # ------------------------------------------------------------------

    def increment(
        self,
        tenant_id: str,
        period_start: str,
        event_category: str,
    ) -> None:
        """
        Atomically increment the counter for a tenant/period/category.

        Uses INSERT ... ON CONFLICT DO UPDATE to increment the count
        in a single atomic statement. No locking needed.

        Parameters
        ----------
        tenant_id: Tenant identity.
        period_start: ISO8601 UTC billing period start.
        event_category: One of the five metering categories.

        Raises
        ------
        MeteringStoreError
            If the PG upsert fails.
        ValueError
            If event_category is not a recognised category.
        """
        if event_category not in METERING_CATEGORIES:
            raise ValueError(
                f"event_category must be one of {sorted(METERING_CATEGORIES)}, "
                f"got {event_category!r}"
            )

        sql_str = (
            "INSERT INTO metering_counts "
            "(tenant_id, period_start, event_category, count) "
            "VALUES (%s, %s, %s, 1) "
            "ON CONFLICT (tenant_id, period_start, event_category) "
            "DO UPDATE SET count = metering_counts.count + 1, "
            "updated_at = NOW()"
        )

        try:
            self._db.execute_raw(
                sql_str,
                [tenant_id, period_start, event_category],
                fetch=False,
            )
        except Exception as exc:
            raise MeteringStoreError(
                f"Failed to increment metering count: {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # Read path
    # ------------------------------------------------------------------

    def get_counts(
        self,
        tenant_id: str,
        period_start: str,
    ) -> dict[str, int]:
        """
        Return all event_category counts for a tenant/period.

        Parameters
        ----------
        tenant_id: Tenant identity.
        period_start: ISO8601 UTC billing period start.

        Returns
        -------
        dict[str, int]
            Mapping of event_category -> count. Categories with no
            events for this period are omitted.
        """
        sql_str = (
            "SELECT event_category, count FROM metering_counts "
            "WHERE tenant_id = %s AND period_start = %s"
        )

        try:
            rows = self._db.execute_raw(
                sql_str,
                [tenant_id, period_start],
                fetch=True,
            )
        except Exception as exc:
            raise MeteringStoreError(
                f"Failed to query metering counts: {exc}"
            ) from exc

        return {row["event_category"]: row["count"] for row in rows}

    def get_period_total(
        self,
        tenant_id: str,
        period_start: str,
    ) -> int:
        """
        Return the sum of all category counts for a tenant/period.

        Parameters
        ----------
        tenant_id: Tenant identity.
        period_start: ISO8601 UTC billing period start.

        Returns
        -------
        int
            Total event count across all categories for this period.
        """
        sql_str = (
            "SELECT COALESCE(SUM(count), 0) AS total FROM metering_counts "
            "WHERE tenant_id = %s AND period_start = %s"
        )

        try:
            rows = self._db.execute_raw(
                sql_str,
                [tenant_id, period_start],
                fetch=True,
            )
        except Exception as exc:
            raise MeteringStoreError(
                f"Failed to query metering period total: {exc}"
            ) from exc

        return int(rows[0]["total"]) if rows else 0
