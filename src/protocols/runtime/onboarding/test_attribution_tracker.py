"""
WQ-UNI-147 — Tests for Action Attribution & Accountability Tracking.

Tests attribution recording, actor history retrieval, target history retrieval,
empty context handling, and chronological ordering.
"""

from __future__ import annotations

import unittest
import time
from pathlib import Path

from src.protocols.runtime.onboarding import attribution_tracker
from src.protocols.runtime.onboarding.attribution_tracker import (
    AttributionRecord,
    AttributionStore,
    AttributionTracker,
)


class TestAttributionRecord(unittest.TestCase):
    """Test the AttributionRecord dataclass."""

    def test_record_is_frozen(self) -> None:
        """AttributionRecord must be frozen (immutable)."""
        record = AttributionRecord(
            record_id="test-id",
            actor_id="actor-1",
            action="create",
            target_id="target-1",
            context={"key": "value"},
            recorded_at="2026-04-14T12:00:00Z",
        )
        with self.assertRaises(Exception):  # dataclasses.FrozenInstanceError
            record.action = "update"  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """AttributionRecord.to_dict() returns correct dictionary."""
        record = AttributionRecord(
            record_id="test-id",
            actor_id="actor-1",
            action="create",
            target_id="target-1",
            context={"key": "value"},
            recorded_at="2026-04-14T12:00:00Z",
        )
        result = record.to_dict()
        self.assertEqual(result["record_id"], "test-id")
        self.assertEqual(result["actor_id"], "actor-1")
        self.assertEqual(result["action"], "create")
        self.assertEqual(result["target_id"], "target-1")
        self.assertEqual(result["context"], {"key": "value"})
        self.assertEqual(result["recorded_at"], "2026-04-14T12:00:00Z")


class TestAttributionTracker(unittest.TestCase):
    """Test the AttributionTracker class."""

    def setUp(self) -> None:
        """Set up a fresh tracker for each test."""
        self.store = AttributionStore()
        self.tracker = AttributionTracker(store=self.store)

    def test_record_attribution(self) -> None:
        """Test basic attribution recording."""
        record = self.tracker.record(
            actor_id="user-123",
            action="create",
            target_id="resource-456",
            context={"ip": "192.168.1.1"},
        )

        self.assertIsNotNone(record.record_id)
        self.assertEqual(record.actor_id, "user-123")
        self.assertEqual(record.action, "create")
        self.assertEqual(record.target_id, "resource-456")
        self.assertEqual(record.context, {"ip": "192.168.1.1"})
        self.assertIsNotNone(record.recorded_at)
        self.assertRegex(record.recorded_at, r"^\d{4}-\d{2}-\d{2}T")  # ISO8601 format

    def test_record_empty_context_defaults_to_dict(self) -> None:
        """Test that None context defaults to empty dict."""
        record = self.tracker.record(
            actor_id="user-123",
            action="update",
            target_id="resource-456",
            context=None,
        )
        self.assertEqual(record.context, {})

    def test_record_no_context_arg_defaults_to_dict(self) -> None:
        """Test that omitting context arg defaults to empty dict."""
        record = self.tracker.record(
            actor_id="user-123",
            action="delete",
            target_id="resource-456",
        )
        self.assertEqual(record.context, {})

    def test_get_actor_history(self) -> None:
        """Test retrieving history for a specific actor."""
        self.tracker.record("actor-A", "create", "target-1")
        self.tracker.record("actor-B", "update", "target-2")
        self.tracker.record("actor-A", "delete", "target-3")

        history = self.tracker.get_actor_history("actor-A")

        self.assertEqual(len(history), 2)
        self.assertEqual(history[0].action, "create")
        self.assertEqual(history[1].action, "delete")

    def test_get_actor_history_empty(self) -> None:
        """Test retrieving history for non-existent actor returns empty list."""
        history = self.tracker.get_actor_history("nonexistent-actor")
        self.assertEqual(history, [])

    def test_get_target_history(self) -> None:
        """Test retrieving history for a specific target."""
        self.tracker.record("actor-1", "create", "target-X")
        self.tracker.record("actor-2", "update", "target-X")
        self.tracker.record("actor-3", "delete", "target-Y")

        history = self.tracker.get_target_history("target-X")

        self.assertEqual(len(history), 2)
        actions = [r.action for r in history]
        self.assertIn("create", actions)
        self.assertIn("update", actions)

    def test_get_target_history_empty(self) -> None:
        """Test retrieving history for non-existent target returns empty list."""
        history = self.tracker.get_target_history("nonexistent-target")
        self.assertEqual(history, [])

    def test_chronological_ordering_actor_history(self) -> None:
        """Test that actor history is returned in chronological order."""
        self.tracker.record("actor-1", "first", "target-1")
        time.sleep(0.01)  # Ensure distinct timestamps
        self.tracker.record("actor-1", "second", "target-2")
        time.sleep(0.01)
        self.tracker.record("actor-1", "third", "target-3")

        history = self.tracker.get_actor_history("actor-1")

        self.assertEqual(len(history), 3)
        self.assertEqual(history[0].action, "first")
        self.assertEqual(history[1].action, "second")
        self.assertEqual(history[2].action, "third")

        # Verify timestamps are in ascending order
        for i in range(len(history) - 1):
            self.assertLess(history[i].recorded_at, history[i + 1].recorded_at)

    def test_chronological_ordering_target_history(self) -> None:
        """Test that target history is returned in chronological order."""
        self.tracker.record("actor-1", "first", "target-X")
        time.sleep(0.01)
        self.tracker.record("actor-2", "second", "target-X")
        time.sleep(0.01)
        self.tracker.record("actor-3", "third", "target-X")

        history = self.tracker.get_target_history("target-X")

        self.assertEqual(len(history), 3)
        self.assertEqual(history[0].action, "first")
        self.assertEqual(history[1].action, "second")
        self.assertEqual(history[2].action, "third")

    def test_record_returns_attribution_record(self) -> None:
        """Test that record() returns an AttributionRecord instance."""
        record = self.tracker.record(
            actor_id="user-1",
            action="create",
            target_id="resource-1",
        )
        self.assertIsInstance(record, AttributionRecord)

    def test_store_list_all(self) -> None:
        """Test AttributionStore.list_all() returns all records."""
        self.tracker.record("actor-1", "action-1", "target-1")
        self.tracker.record("actor-2", "action-2", "target-2")
        self.tracker.record("actor-3", "action-3", "target-3")

        all_records = self.store.list_all()
        self.assertEqual(len(all_records), 3)

    def test_thread_safety(self) -> None:
        """Test that the store is thread-safe."""
        import threading

        errors = []

        def record_many(prefix: str) -> None:
            try:
                for i in range(10):
                    self.tracker.record(f"{prefix}-actor", f"action-{i}", f"{prefix}-target")
            except Exception as e:
                errors.append(e)

        threads = [
            threading.Thread(target=record_many, args=(f"thread-{i}",))
            for i in range(5)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(errors, [])
        self.assertEqual(len(self.store.list_all()), 50)  # 5 threads * 10 records


class TestAttributionStore(unittest.TestCase):
    """Test the AttributionStore class directly."""

    def test_add_record(self) -> None:
        """Test adding a record to the store."""
        store = AttributionStore()
        record = AttributionRecord(
            record_id="test-id",
            actor_id="actor-1",
            action="create",
            target_id="target-1",
            context={},
            recorded_at="2026-04-14T12:00:00Z",
        )
        store.add_record(record)
        self.assertEqual(len(store.list_all()), 1)

    def test_get_by_actor(self) -> None:
        """Test retrieving records by actor."""
        store = AttributionStore()
        record1 = AttributionRecord(
            record_id="id-1",
            actor_id="actor-A",
            action="create",
            target_id="target-1",
            context={},
            recorded_at="2026-04-14T12:00:00Z",
        )
        record2 = AttributionRecord(
            record_id="id-2",
            actor_id="actor-B",
            action="update",
            target_id="target-2",
            context={},
            recorded_at="2026-04-14T12:01:00Z",
        )
        store.add_record(record1)
        store.add_record(record2)

        results = store.get_by_actor("actor-A")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].record_id, "id-1")

    def test_get_by_target(self) -> None:
        """Test retrieving records by target."""
        store = AttributionStore()
        record1 = AttributionRecord(
            record_id="id-1",
            actor_id="actor-A",
            action="create",
            target_id="target-X",
            context={},
            recorded_at="2026-04-14T12:00:00Z",
        )
        record2 = AttributionRecord(
            record_id="id-2",
            actor_id="actor-B",
            action="update",
            target_id="target-Y",
            context={},
            recorded_at="2026-04-14T12:01:00Z",
        )
        store.add_record(record1)
        store.add_record(record2)

        results = store.get_by_target("target-X")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].record_id, "id-1")


if __name__ == "__main__":
    unittest.main()
