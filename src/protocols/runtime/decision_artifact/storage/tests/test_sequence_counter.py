"""SequenceCounter tests (WQ-UNI-3296)."""
from __future__ import annotations

import sqlite3

import pytest

from src.protocols.runtime.decision_artifact.storage.sequence_counter import SequenceCounter


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:", isolation_level=None)
    c.execute("CREATE TABLE sequence_counters (counter_name TEXT PRIMARY KEY, counter_value INTEGER NOT NULL)")
    yield c
    c.close()


def test_initialize_inserts_row(conn):
    SequenceCounter(conn).initialize()
    cur = conn.execute("SELECT counter_value FROM sequence_counters WHERE counter_name = 'receipt_sequence'")
    assert cur.fetchone()[0] == 0


def test_initialize_idempotent(conn):
    sc = SequenceCounter(conn)
    sc.initialize()
    sc.initialize()  # second call must not raise
    cur = conn.execute("SELECT COUNT(*) FROM sequence_counters")
    assert cur.fetchone()[0] == 1


def test_next_value_monotonic(conn):
    sc = SequenceCounter(conn)
    sc.initialize()
    seq = [sc.next_value() for _ in range(5)]
    assert seq == [1, 2, 3, 4, 5]


def test_current_does_not_increment(conn):
    sc = SequenceCounter(conn)
    sc.initialize()
    sc.next_value()
    sc.next_value()
    assert sc.current() == 2
    assert sc.current() == 2


def test_current_returns_zero_when_missing(conn):
    sc = SequenceCounter(conn, counter_name="absent")
    assert sc.current() == 0


def test_reconcile_with_max_advances(conn):
    sc = SequenceCounter(conn)
    sc.initialize()
    sc.next_value()  # counter == 1
    new_value = sc.reconcile_with_max(50)
    assert new_value == 50
    assert sc.current() == 50


def test_reconcile_no_op_when_counter_ahead(conn):
    sc = SequenceCounter(conn)
    sc.initialize()
    for _ in range(10):
        sc.next_value()  # counter == 10
    value = sc.reconcile_with_max(5)
    assert value == 10
    assert sc.current() == 10


def test_reconcile_zero_state(conn):
    sc = SequenceCounter(conn, counter_name="fresh")
    # No initialize -> reconcile on empty
    value = sc.reconcile_with_max(0)
    assert value == 0


def test_next_value_raises_if_row_vanishes(conn):
    sc = SequenceCounter(conn, counter_name="ghost")
    # No initialize. UPDATE affects 0 rows; SELECT returns no row.
    with pytest.raises(RuntimeError, match="missing"):
        sc.next_value()
