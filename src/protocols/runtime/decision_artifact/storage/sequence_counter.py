"""Persistent monotonic sequence allocator.

WQ-UNI-3296 / 3272 §5. Backed by a ``sequence_counters`` row inside the
same SQLite database, so atomicity is shared with receipt writes.
"""
from __future__ import annotations

import sqlite3


_DEFAULT_COUNTER = "receipt_sequence"


class SequenceCounter:
    """Atomic allocator over a single counter row.

    Caller must hold an active SQLite ``connection`` and call ``next_value``
    inside a transaction containing the receipt insert; this preserves the
    invariant that allocated sequence numbers and persisted receipts move
    in lockstep.
    """

    def __init__(
        self,
        connection: sqlite3.Connection,
        *,
        counter_name: str = _DEFAULT_COUNTER,
    ) -> None:
        self._conn = connection
        self._counter_name = counter_name

    def initialize(self) -> None:
        """Insert counter row if absent. Idempotent."""
        cur = self._conn.execute(
            "SELECT counter_value FROM sequence_counters WHERE counter_name = ?",
            (self._counter_name,),
        )
        row = cur.fetchone()
        if row is None:
            self._conn.execute(
                "INSERT INTO sequence_counters (counter_name, counter_value) VALUES (?, ?)",
                (self._counter_name, 0),
            )

    def reconcile_with_max(self, max_sequence: int) -> int:
        """On startup: if MAX(sequence_number) > counter, advance counter.

        Returns the post-reconcile counter value.
        """
        cur = self._conn.execute(
            "SELECT counter_value FROM sequence_counters WHERE counter_name = ?",
            (self._counter_name,),
        )
        row = cur.fetchone()
        current = row[0] if row else 0
        if max_sequence > current:
            self._conn.execute(
                "UPDATE sequence_counters SET counter_value = ? WHERE counter_name = ?",
                (max_sequence, self._counter_name),
            )
            return max_sequence
        return current

    def next_value(self) -> int:
        """Atomically increment counter and return the new value."""
        self._conn.execute(
            "UPDATE sequence_counters SET counter_value = counter_value + 1 "
            "WHERE counter_name = ?",
            (self._counter_name,),
        )
        cur = self._conn.execute(
            "SELECT counter_value FROM sequence_counters WHERE counter_name = ?",
            (self._counter_name,),
        )
        row = cur.fetchone()
        if row is None:
            raise RuntimeError(
                f"sequence counter {self._counter_name!r} missing after increment"
            )
        return int(row[0])

    def current(self) -> int:
        """Return current counter value without incrementing."""
        cur = self._conn.execute(
            "SELECT counter_value FROM sequence_counters WHERE counter_name = ?",
            (self._counter_name,),
        )
        row = cur.fetchone()
        return int(row[0]) if row else 0
