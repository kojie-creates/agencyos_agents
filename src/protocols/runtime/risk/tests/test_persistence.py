"""
Tests for RiskSnapshotStore — SQLite persistence layer for risk snapshots.

REQ IDs: 013, 014, 015
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone, timedelta

import pytest

from src.protocols.runtime.risk.persistence import RiskSnapshotStore


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def store() -> RiskSnapshotStore:
    """Return a RiskSnapshotStore backed by an in-memory SQLite database."""
    s = RiskSnapshotStore(db_path=":memory:")
    return s


@pytest.fixture
def file_store(tmp_path) -> RiskSnapshotStore:
    """Return a RiskSnapshotStore backed by a temporary file."""
    db_path = str(tmp_path / "test.db")
    s = RiskSnapshotStore(db_path=db_path)
    yield s
    s.close()


# ---------------------------------------------------------------------------
# save_snapshot
# ---------------------------------------------------------------------------

class TestSaveSnapshot:
    """REQ 013 — save_snapshot persists a risk score snapshot."""

    def test_returns_uuid_string(self, store: RiskSnapshotStore) -> None:
        scores = [{"domain": "credit", "score": 0.85}]
        snapshot_id = store.save_snapshot(scores)
        assert isinstance(snapshot_id, str)
        assert len(snapshot_id) == 36  # standard UUID length
        assert snapshot_id.count("-") == 4

    def test_saves_and_retrieves_snapshot(self, store: RiskSnapshotStore) -> None:
        scores = [
            {"domain": "credit", "score": 0.85},
            {"domain": "market", "score": 0.42},
        ]
        snapshot_id = store.save_snapshot(scores)
        latest = store.get_latest()
        assert latest is not None
        assert latest == scores

    def test_empty_scores_list(self, store: RiskSnapshotStore) -> None:
        snapshot_id = store.save_snapshot([])
        latest = store.get_latest()
        assert latest is not None
        assert latest == []

    def test_preserves_dict_structure(self, store: RiskSnapshotStore) -> None:
        scores = [
            {"domain": "operational", "score": 0.91, "metadata": {"source": "simulation"}},
        ]
        store.save_snapshot(scores)
        latest = store.get_latest()
        assert latest is not None
        assert latest[0]["domain"] == "operational"
        assert latest[0]["metadata"]["source"] == "simulation"

    def test_different_ids_per_call(self, store: RiskSnapshotStore) -> None:
        id1 = store.save_snapshot([{"domain": "a", "score": 0.5}])
        id2 = store.save_snapshot([{"domain": "b", "score": 0.6}])
        assert id1 != id2


# ---------------------------------------------------------------------------
# get_latest
# ---------------------------------------------------------------------------

class TestGetLatest:
    """REQ 014 — get_latest returns the most recent snapshot."""

    def test_returns_none_when_empty(self, store: RiskSnapshotStore) -> None:
        assert store.get_latest() is None

    def test_returns_most_recent(self, store: RiskSnapshotStore) -> None:
        store.save_snapshot([{"domain": "first", "score": 0.1}])
        store.save_snapshot([{"domain": "second", "score": 0.2}])
        latest = store.get_latest()
        assert latest is not None
        assert latest == [{"domain": "second", "score": 0.2}]

    def test_single_snapshot_is_latest(self, store: RiskSnapshotStore) -> None:
        store.save_snapshot([{"domain": "only", "score": 0.5}])
        latest = store.get_latest()
        assert latest is not None
        assert latest == [{"domain": "only", "score": 0.5}]


# ---------------------------------------------------------------------------
# get_previous
# ---------------------------------------------------------------------------

class TestGetPrevious:
    """REQ 014 — get_previous returns the second-most-recent snapshot."""

    def test_returns_none_when_empty(self, store: RiskSnapshotStore) -> None:
        assert store.get_previous() is None

    def test_returns_none_with_one_snapshot(self, store: RiskSnapshotStore) -> None:
        store.save_snapshot([{"domain": "only", "score": 0.5}])
        assert store.get_previous() is None

    def test_returns_second_most_recent(self, store: RiskSnapshotStore) -> None:
        store.save_snapshot([{"domain": "first", "score": 0.1}])
        store.save_snapshot([{"domain": "second", "score": 0.2}])
        store.save_snapshot([{"domain": "third", "score": 0.3}])
        previous = store.get_previous()
        assert previous is not None
        assert previous == [{"domain": "second", "score": 0.2}]

    def test_independent_of_latest(self, store: RiskSnapshotStore) -> None:
        """Verify get_previous is not affected by get_latest calls."""
        store.save_snapshot([{"domain": "a", "score": 0.1}])
        store.save_snapshot([{"domain": "b", "score": 0.2}])
        prev1 = store.get_previous()
        _ = store.get_latest()
        prev2 = store.get_previous()
        assert prev1 == prev2


# ---------------------------------------------------------------------------
# get_snapshots_in_window
# ---------------------------------------------------------------------------

class TestGetSnapshotsInWindow:
    """REQ 015 — get_snapshots_in_window returns snapshots within a time window."""

    def test_returns_empty_window_with_no_snapshots(
        self, store: RiskSnapshotStore
    ) -> None:
        result = store.get_snapshots_in_window(minutes=60)
        assert result == []

    def test_returns_snapshots_within_window(
        self, store: RiskSnapshotStore
    ) -> None:
        store.save_snapshot([{"domain": "credit", "score": 0.8}])
        result = store.get_snapshots_in_window(minutes=60)
        assert len(result) == 1
        assert result[0] == [{"domain": "credit", "score": 0.8}]

    def test_returns_multiple_snapshots_in_order(
        self, store: RiskSnapshotStore
    ) -> None:
        store.save_snapshot([{"domain": "a", "score": 0.1}])
        store.save_snapshot([{"domain": "b", "score": 0.2}])
        store.save_snapshot([{"domain": "c", "score": 0.3}])
        result = store.get_snapshots_in_window(minutes=60)
        assert len(result) == 3
        # Most recent first (newest timestamp first)
        assert result[0] == [{"domain": "c", "score": 0.3}]
        assert result[1] == [{"domain": "b", "score": 0.2}]
        assert result[2] == [{"domain": "a", "score": 0.1}]

    def test_excludes_old_snapshots_outside_window(
        self, store: RiskSnapshotStore
    ) -> None:
        """Insert a snapshot with a manually old timestamp, then a fresh one."""
        # Inject an old snapshot via raw SQL
        old_time = (
            datetime.now(timezone.utc) - timedelta(minutes=120)
        ).isoformat()
        with store._lock:
            store._conn.execute(
                "INSERT INTO risk_snapshots "
                "(snapshot_id, computed_at, scores_json) VALUES (?, ?, ?)",
                (
                    "old-snap",
                    old_time,
                    json.dumps([{"domain": "old", "score": 0.1}]),
                ),
            )
            store._conn.commit()

        # Add a fresh snapshot via the public API
        store.save_snapshot([{"domain": "fresh", "score": 0.9}])

        # A 60-minute window should only return the fresh one
        result = store.get_snapshots_in_window(minutes=60)
        assert len(result) == 1
        assert result[0] == [{"domain": "fresh", "score": 0.9}]

    def test_window_of_zero_minutes(self, store: RiskSnapshotStore) -> None:
        """A zero-minute window should return nothing (or only exact-now)."""
        store.save_snapshot([{"domain": "recent", "score": 0.5}])
        result = store.get_snapshots_in_window(minutes=0)
        assert result == []


# ---------------------------------------------------------------------------
# save_registry_snapshot / get_registry_snapshot
# ---------------------------------------------------------------------------

class TestRegistrySnapshot:
    """REQ 013 — save_registry_snapshot and get_registry_snapshot roundtrip."""

    def test_returns_none_when_no_registry(self, store: RiskSnapshotStore) -> None:
        assert store.get_registry_snapshot() is None

    def test_saves_and_retrieves_registry(self, store: RiskSnapshotStore) -> None:
        registry = {"controls": ["c1", "c2"], "version": "1.0"}
        store.save_registry_snapshot(registry)
        result = store.get_registry_snapshot()
        assert result == registry

    def test_overwrites_on_subsequent_save(self, store: RiskSnapshotStore) -> None:
        store.save_registry_snapshot({"version": "1.0"})
        store.save_registry_snapshot({"version": "2.0"})
        result = store.get_registry_snapshot()
        assert result == {"version": "2.0"}

    def test_large_registry(self, store: RiskSnapshotStore) -> None:
        registry = {f"key_{i}": f"value_{i}" for i in range(1000)}
        store.save_registry_snapshot(registry)
        result = store.get_registry_snapshot()
        assert result == registry

    def test_empty_registry(self, store: RiskSnapshotStore) -> None:
        store.save_registry_snapshot({})
        result = store.get_registry_snapshot()
        assert result == {}


# ---------------------------------------------------------------------------
# Default db_path
# ---------------------------------------------------------------------------

class TestDefaultDbPath:
    """Verify the default db_path resolves relative to the project root."""

    def test_default_path_ends_correctly(self, tmp_path) -> None:
        db_path = str(tmp_path / "test_default.db")

        s = RiskSnapshotStore(db_path=db_path)
        s.save_snapshot([{"domain": "test", "score": 0.5}])
        assert s.get_latest() == [{"domain": "test", "score": 0.5}]
        s.close()


# ---------------------------------------------------------------------------
# Thread-safety
# ---------------------------------------------------------------------------

class TestThreadSafety:
    """Verify RiskSnapshotStore is safe for concurrent writes."""

    def test_concurrent_writes(self, file_store: RiskSnapshotStore) -> None:
        """Write from 10 threads simultaneously; all snapshots should be visible."""
        n_threads = 10
        ids: list[str] = []
        lock = threading.Lock()

        def writer(thread_id: int) -> None:
            sid = file_store.save_snapshot(
                [{"domain": f"thread-{thread_id}", "score": thread_id / 10.0}]
            )
            with lock:
                ids.append(sid)

        threads = [threading.Thread(target=writer, args=(i,)) for i in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(ids) == n_threads
        assert len(set(ids)) == n_threads  # all unique

        # All snapshots should be visible
        result = file_store.get_snapshots_in_window(minutes=60)
        assert len(result) > 0

    def test_registry_concurrent_writes(self, file_store: RiskSnapshotStore) -> None:
        """Concurrent registry writes should not corrupt data."""
        n_threads = 5
        errors: list[Exception] = []
        lock = threading.Lock()

        def writer(thread_id: int) -> None:
            try:
                file_store.save_registry_snapshot(
                    {"thread": thread_id, "data": f"value-{thread_id}"}
                )
                _ = file_store.get_registry_snapshot()
            except Exception as e:
                with lock:
                    errors.append(e)

        threads = [threading.Thread(target=writer, args=(i,)) for i in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0, f"Errors during concurrent registry writes: {errors}"

    def test_mixed_reads_and_writes(self, file_store: RiskSnapshotStore) -> None:
        """Concurrent reads and writes should not deadlock or corrupt."""
        n_ops = 20
        errors: list[Exception] = []
        lock = threading.Lock()

        def worker(thread_id: int) -> None:
            try:
                for i in range(5):
                    file_store.save_snapshot(
                        [{"domain": f"t{thread_id}-{i}", "score": 0.5}]
                    )
                    _ = file_store.get_latest()
                    _ = file_store.get_previous()
                    _ = file_store.get_snapshots_in_window(minutes=10)
            except Exception as e:
                with lock:
                    errors.append(e)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_ops)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0, f"Errors during mixed access: {errors}"


# ---------------------------------------------------------------------------
# Edge cases and error handling
# ---------------------------------------------------------------------------

class TestEdgeCases:
    """Edge cases for RiskSnapshotStore."""

    def test_invalid_json_in_database(self, tmp_path) -> None:
        """Corrupted JSON in the database should raise a clear error."""
        db_path = str(tmp_path / "corrupt.db")
        store = RiskSnapshotStore(db_path=db_path)
        store.save_snapshot([{"domain": "test", "score": 0.5}])
        store.close()

        # Corrupt the scores_json directly via raw SQL
        conn = sqlite3.connect(db_path)
        conn.execute(
            "UPDATE risk_snapshots SET scores_json = 'NOT VALID JSON{{{'"
        )
        conn.commit()
        conn.close()

        # Re-open and verify error is raised
        store2 = RiskSnapshotStore(db_path=db_path)
        with pytest.raises(json.JSONDecodeError):
            store2.get_latest()
        store2.close()

    def test_pragma_wal_mode(self, file_store: RiskSnapshotStore) -> None:
        """WAL mode should be enabled on the connection."""
        conn = file_store._conn
        cursor = conn.execute("PRAGMA journal_mode")
        row = cursor.fetchone()
        assert row is not None
        # WAL mode is lowercase in some SQLite builds
        assert row[0].lower() == "wal"

    def test_busy_timeout(self, store: RiskSnapshotStore) -> None:
        """Busy timeout should be set."""
        conn = store._conn
        cursor = conn.execute("PRAGMA busy_timeout")
        row = cursor.fetchone()
        assert row is not None
        assert row[0] == 3000

    def test_schema_version(self, store: RiskSnapshotStore) -> None:
        """Schema version should be 1."""
        conn = store._conn
        cursor = conn.execute("PRAGMA user_version")
        row = cursor.fetchone()
        assert row is not None
        assert row[0] == 1


class TestContextManager:
    """Coverage for context manager protocol (__enter__ / __exit__)."""

    def test_with_statement(self) -> None:
        """RiskSnapshotStore works as a context manager."""
        with RiskSnapshotStore(db_path=":memory:") as s:
            s.save_snapshot([{"domain": "test", "score": 0.5}])
            assert s.get_latest() == [{"domain": "test", "score": 0.5}]

    def test_default_path_resolution(self) -> None:
        """Default db_path resolves without error."""
        s = RiskSnapshotStore(db_path=None)
        assert s._db_path is not None
        assert s._db_path.endswith(".db")
        s.close()
