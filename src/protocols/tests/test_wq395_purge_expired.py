"""
tests/test_wq395_purge_expired.py

Tests for DeletionEngine.purge_expired() — WQ-395.

Scenarios:
- Object past expiry with no hold → deleted, audit log entry emitted
- Object past expiry with active hold → skipped
- Object not yet expired → not deleted
- Empty store → returns []
"""

from __future__ import annotations

from datetime import date

import pytest

from src.protocols.runtime.retention.deletion_engine import DeletionEngine
from src.protocols.runtime.retention.hold_registry import LegalHoldRegistry
from src.protocols.runtime.retention.policy_store import RetentionPolicyStore
from src.protocols.runtime.retention.schema import DataCategory


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _CapturingLog:
    """Simple event log that records all appended payloads."""

    def __init__(self):
        self.entries: list[dict] = []

    def append(self, payload: dict) -> None:
        self.entries.append(payload)


def _make_engine(object_registry=None):
    """Return a fresh (policy_store, hold_registry, event_log, engine) tuple."""
    event_log = _CapturingLog()
    policy_store = RetentionPolicyStore()
    hold_registry = LegalHoldRegistry(event_log=event_log)
    engine = DeletionEngine(
        policy_store=policy_store,
        hold_registry=hold_registry,
        event_log=event_log,
        object_registry=object_registry or {},
    )
    return policy_store, hold_registry, event_log, engine


# Cutoff date used across tests — matches WQ-395 spec date.
CUTOFF = date(2026, 4, 12)

# A date that is clearly before the cutoff (expired).
EXPIRED = date(2020, 1, 1)

# A date that is clearly after the cutoff (not yet expired).
NOT_EXPIRED = date(2030, 1, 1)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_expired_no_hold_is_deleted():
    """Object past expiry with no hold must be deleted and logged."""
    obj_id = "rpt-001"
    category = DataCategory.report

    _, _, event_log, engine = _make_engine(
        object_registry={(category, obj_id): EXPIRED}
    )

    records = engine.purge_expired(
        category=category,
        cutoff_date=CUTOFF,
        operator="test-operator",
    )

    # One record returned.
    assert len(records) == 1
    record = records[0]
    assert record.object_ids == (obj_id,)
    assert record.category == category
    assert record.operator == "test-operator"
    assert record.legal_hold_bypassed is False

    # Audit log entry was emitted for this deletion.
    deletion_log_entries = [
        e for e in event_log.entries
        if e.get("deletion_id") == record.deletion_id
    ]
    assert len(deletion_log_entries) == 1


def test_expired_with_active_hold_is_skipped():
    """Object past expiry but under an active legal hold must be skipped."""
    obj_id = "rpt-002"
    category = DataCategory.report

    _, hold_registry, event_log, engine = _make_engine(
        object_registry={(category, obj_id): EXPIRED}
    )

    # Place an active hold on the object.
    hold_registry.place_hold(
        category=category,
        object_ids=(obj_id,),
        held_by="compliance",
        reason="Litigation hold",
    )

    records = engine.purge_expired(
        category=category,
        cutoff_date=CUTOFF,
        operator="test-operator",
    )

    assert records == []


def test_not_yet_expired_is_not_deleted():
    """Object whose creation date is on or after cutoff must not be deleted."""
    obj_id = "rpt-003"
    category = DataCategory.report

    _, _, _, engine = _make_engine(
        object_registry={(category, obj_id): NOT_EXPIRED}
    )

    records = engine.purge_expired(
        category=category,
        cutoff_date=CUTOFF,
        operator="test-operator",
    )

    assert records == []


def test_empty_store_returns_empty_list():
    """With no objects registered, purge_expired must return []."""
    _, _, _, engine = _make_engine(object_registry={})

    records = engine.purge_expired(
        category=DataCategory.report,
        cutoff_date=CUTOFF,
        operator="test-operator",
    )

    assert records == []


def test_multiple_objects_mixed_expiry_and_hold():
    """Only expired objects without holds should be returned."""
    category = DataCategory.audit_log

    obj_expired_free = "al-001"       # expired, no hold → deleted
    obj_expired_held = "al-002"       # expired, hold → skipped
    obj_fresh = "al-003"              # not expired → skipped

    _, hold_registry, event_log, engine = _make_engine(
        object_registry={
            (category, obj_expired_free): EXPIRED,
            (category, obj_expired_held): EXPIRED,
            (category, obj_fresh): NOT_EXPIRED,
        }
    )

    hold_registry.place_hold(
        category=category,
        object_ids=(obj_expired_held,),
        held_by="compliance",
        reason="Active case",
    )

    records = engine.purge_expired(
        category=category,
        cutoff_date=CUTOFF,
        operator="batch-purge",
    )

    deleted_ids = [r.object_ids[0] for r in records]
    assert obj_expired_free in deleted_ids
    assert obj_expired_held not in deleted_ids
    assert obj_fresh not in deleted_ids

    # Each deletion has exactly one audit log entry.
    for record in records:
        count = sum(
            1 for e in event_log.entries
            if e.get("deletion_id") == record.deletion_id
        )
        assert count == 1, f"Expected 1 audit entry for {record.deletion_id}, got {count}"


def test_register_object_helper():
    """register_object() convenience method populates the object registry."""
    _, _, _, engine = _make_engine()
    engine.register_object(DataCategory.snapshot, "snap-001", EXPIRED)

    records = engine.purge_expired(
        category=DataCategory.snapshot,
        cutoff_date=CUTOFF,
        operator="sys",
    )

    assert len(records) == 1
    assert records[0].object_ids == ("snap-001",)
