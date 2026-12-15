"""
WQ-331 Concurrency Control & Atomic State Updates — QA Tests.

Tests the implementation against the design spec at:
runtime/governance_change/concurrency_design.md

Test cases:
1. Concurrent write test: two threads put() different snapshots — both succeed
2. TOCTOU test: concurrent approve/reject must be atomic
3. VersionedRecord mutate always increments version
4. Reentrant safety: same thread acquires lock twice — no deadlock
5. Snapshot store thread safety: concurrent put/get returns consistent results
"""
from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

import pytest

from src.protocols.runtime.concurrency import (
    LockRegistry,
    VersionedRecord,
    ConcurrencyConflictError,
    ConcurrencyExhaustedError,
)
from src.protocols.runtime.concurrency.versioned import atomic_write
from src.protocols.runtime.snapshot.snapshot_store import InMemorySnapshotStore
from src.protocols.runtime.snapshot.schema import SnapshotKind, SystemStateSnapshot, RuleVersionEntry
from src.protocols.runtime.governance_change.change_store import InMemoryChangeStore
from src.protocols.runtime.governance_change.approval_workflow import ChangeApprovalWorkflow
from src.protocols.runtime.governance_change.schema import ChangeKind, ChangeProposal


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_snapshot(snapshot_id: str, decision_id: str | None = None) -> SystemStateSnapshot:
    """Create a test snapshot."""
    return SystemStateSnapshot(
        snapshot_id=snapshot_id,
        kind=SnapshotKind.decision_point,
        decision_id=decision_id,
        rule_versions=(RuleVersionEntry(rule_id="GOV-R001", version="1.0.0"),),
        policy_versions={"POL-001": "1.0.0"},
        environment_metadata={"test": "true"},
        captured_at="2026-04-13T00:00:00Z",
    )


def make_proposal(proposal_id: str, rule_id: str = "GOV-R001") -> ChangeProposal:
    """Create a test change proposal."""
    return ChangeProposal(
        proposal_id=proposal_id,
        kind=ChangeKind.rule_update,  # Fixed: was ChangeKind.rule
        rule_id=rule_id,
        policy_id=None,
        proposed_by="test-user",
        proposed_at="2026-04-13T00:00:00Z",
        justification="Test proposal",
        proposed_content={"foo": "bar"},
    )


# ---------------------------------------------------------------------------
# Test 1: Concurrent write test — snapshot store
# ---------------------------------------------------------------------------

def test_snapshot_store_concurrent_write():
    """
    Two threads simultaneously put() different snapshots.
    Both must succeed and neither corrupts the other's data.
    """
    store = InMemorySnapshotStore()
    snap1 = make_snapshot("snap-001", "dec-001")
    snap2 = make_snapshot("snap-002", "dec-002")

    errors: list[Exception] = []

    def writer(snapshot):
        try:
            store.put(snapshot)
        except Exception as exc:
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(writer, snap1)
        f2 = ex.submit(writer, snap2)
        f1.result()
        f2.result()

    assert not errors, f"Unexpected errors: {errors}"
    assert store.get("snap-001") == snap1
    assert store.get("snap-002") == snap2
    assert len(store.list_all()) == 2


# ---------------------------------------------------------------------------
# Test 2: TOCTOU — concurrent approve on same proposal
# ---------------------------------------------------------------------------

class MockEventLog:
    """Minimal mock event log for approval workflow tests."""

    def __init__(self):
        self.events = []

    def append_event(self, trace_id, turn_number, sequence, event_type, payload, *, ai_system_id: str = "test-system"):
        self.events.append((trace_id, event_type, payload))


def test_approval_workflow_toctou_protection():
    """
    Thread A reads a pending proposal. Thread B approves it.
    Thread A then tries to approve — must fail with ValueError (already decided).

    This is the TOCTOU scenario from design §2.2.
    """
    store = InMemoryChangeStore()
    event_log = MockEventLog()
    workflow = ChangeApprovalWorkflow(event_log, store)

    proposal = make_proposal("proposal-toctou-001")
    store.put_proposal(proposal)

    # Thread A: read the proposal
    read_proposal = store.get_proposal("proposal-toctou-001")
    assert read_proposal is not None

    # Thread B: approve it (simulate concurrent call)
    result = workflow.approve("proposal-toctou-001", approved_by="approver-user")

    # Thread A: now tries to approve — must fail
    with pytest.raises(ValueError, match="already decided"):
        workflow.approve("proposal-toctou-001", approved_by="another-user")

    # Verify the approval succeeded and the result is valid
    assert result is not None
    assert store.is_decided("proposal-toctou-001")


def test_approval_workflow_concurrent_approves():
    """
    Two threads attempt to approve the same proposal concurrently.
    Exactly one must succeed; the other must raise ValueError (already decided).
    """
    store = InMemoryChangeStore()
    event_log = MockEventLog()
    workflow = ChangeApprovalWorkflow(event_log, store)

    proposal = make_proposal("proposal-concurrent-001")
    store.put_proposal(proposal)

    results: dict[str, object] = {}
    errors: dict[str, Exception] = {}

    def approver(thread_name):
        try:
            result = workflow.approve("proposal-concurrent-001", approved_by=f"user-{thread_name}")
            results[thread_name] = result
        except Exception as exc:
            errors[thread_name] = exc

    with ThreadPoolExecutor(max_workers=2) as ex:
        futures = [
            ex.submit(approver, "A"),
            ex.submit(approver, "B"),
        ]
        for f in as_completed(futures):
            pass  # wait for completion

    # Exactly one should succeed
    assert len(results) == 1, f"Expected 1 success, got {len(results)}: {results}"
    assert len(errors) == 1, f"Expected 1 error, got {len(errors)}: {errors}"
    # The error must be about the proposal already being decided
    assert "already decided" in str(errors["B"]) or "already decided" in str(errors["A"])


# ---------------------------------------------------------------------------
# Test 3: VersionedRecord.mutate() always increments version
# ---------------------------------------------------------------------------

def test_versioned_record_mutate_always_increments():
    """
    VersionedRecord.mutate() must always increment version by 1, regardless
    of whether the caller passes version=N explicitly. The version field is
    always incremented in mutate().

    This is the core optimistic-lock copy-on-write guarantee: each mutation
    produces a new record with version+1.
    """
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class TestRecord(VersionedRecord):
        name: str
        value: int

    original = TestRecord(version=1, name="item", value=10)

    # mutate() always increments version by 1
    v2 = original.mutate(name="item-updated")  # no explicit version kwarg
    assert v2.version == 2, f"Expected version 2, got {v2.version}"
    assert v2.name == "item-updated"

    v3 = original.mutate(version=999)  # caller tries to pass explicit version
    assert v3.version == 2, f"Expected version 2 (auto-increment), got {v3.version}"

    v4 = v2.mutate(value=20)  # chain from v2
    assert v4.version == 3


# ---------------------------------------------------------------------------
# Test 4: Reentrant safety — same thread acquires lock twice
# ---------------------------------------------------------------------------

def test_lock_registry_reentrant_safety():
    """
    LockRegistry.get_lock() returns an RLock. The same thread acquiring
    the same lock twice must not deadlock.
    """
    registry = LockRegistry()
    lock = registry.get_lock("org", "test-org-001")

    # Nested acquisition — must not deadlock with RLock
    acquired_count = 0

    def outer():
        nonlocal acquired_count
        with lock:
            acquired_count += 1
            inner()

    def inner():
        nonlocal acquired_count
        with lock:
            acquired_count += 1

    outer()
    assert acquired_count == 2, f"Expected 2 acquisitions, got {acquired_count}"


def test_snapshot_store_reentrant_put():
    """
    Snapshot store put() calls must be reentrant — if put() internally
    calls something that also acquires the lock (or reads), no deadlock.
    """
    store = InMemorySnapshotStore()

    result = []

    def outer_put():
        snap = make_snapshot(f"snap-reentrant-{uuid.uuid4().hex[:8]}")
        with store._lock:  # manually acquire outer lock
            result.append("acquired")
            # Simulate a nested call that also reads under the same lock
            inner_read = store.get(snap.snapshot_id)
            result.append(f"inner={inner_read}")

    outer_put()
    assert result == ["acquired", "inner=None"]


# ---------------------------------------------------------------------------
# Test 5: Snapshot store concurrent put/get consistency
# ---------------------------------------------------------------------------

def test_snapshot_store_concurrent_put_get():
    """
    Concurrent puts and gets on the snapshot store return consistent results.
    No torn reads, no lost writes.
    """
    store = InMemorySnapshotStore()
    N = 50
    ids = [f"concurrent-snap-{i:03d}" for i in range(N)]

    def putter(sid):
        store.put(make_snapshot(sid, f"dec-{sid}"))

    with ThreadPoolExecutor(max_workers=10) as ex:
        futures = [ex.submit(putter, sid) for sid in ids]
        for f in as_completed(futures):
            pass

    # Now verify all stored correctly (sequential read, no race needed)
    for sid in ids:
        retrieved = store.get(sid)
        assert retrieved is not None, f"snapshot {sid} was not found"
        assert retrieved.snapshot_id == sid


def test_snapshot_store_concurrent_list_all():
    """
    list_all() during concurrent puts returns a consistent snapshot of the store.
    """
    store = InMemorySnapshotStore()
    errors: list[Exception] = []

    def writer():
        try:
            for i in range(100):
                store.put(make_snapshot(f"w-{threading.current_thread().name}-{i}"))
                time.sleep(0.001)
        except Exception as exc:
            errors.append(exc)

    def reader():
        try:
            for _ in range(50):
                snapshots = store.list_all()
                assert isinstance(snapshots, list)
                time.sleep(0.001)
        except Exception as exc:
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=4) as ex:
        writers = [ex.submit(writer) for _ in range(2)]
        readers = [ex.submit(reader) for _ in range(3)]
        for f in writers + readers:
            f.result()

    assert not errors, f"Unexpected errors: {errors}"


# ---------------------------------------------------------------------------
# Test 6: ConcurrencyExhaustedError on all retries failed
# ---------------------------------------------------------------------------

def test_atomic_write_exhausted_raises():
    """
    When operation raises ConcurrencyConflictError on all retries,
    atomic_write must raise ConcurrencyExhaustedError.
    """
    registry = LockRegistry()
    lock = registry.get_lock("resource", "test-exhausted")

    attempt_count = 0

    def always_conflicts():
        nonlocal attempt_count
        attempt_count += 1
        raise ConcurrencyConflictError("TestRecord", "test-123", 1, 1)

    with pytest.raises(ConcurrencyExhaustedError) as exc_info:
        with atomic_write(lock, always_conflicts, max_retries=3):
            pass

    assert exc_info.value.attempts == 3
    assert attempt_count == 3  # first attempt + 2 retries


# ---------------------------------------------------------------------------
# Test 7: Approval workflow reject() also TOCTOU-safe
# ---------------------------------------------------------------------------

def test_approval_workflow_reject_toctou():
    """
    Concurrent reject() calls on the same proposal: exactly one succeeds.
    """
    store = InMemoryChangeStore()
    event_log = MockEventLog()
    workflow = ChangeApprovalWorkflow(event_log, store)

    proposal = make_proposal("proposal-reject-001")
    store.put_proposal(proposal)

    results: dict[str, object] = {}
    errors: dict[str, Exception] = {}

    def rejecter(thread_name):
        try:
            result = workflow.reject("proposal-reject-001", approved_by=f"user-{thread_name}")
            results[thread_name] = result
        except Exception as exc:
            errors[thread_name] = exc

    with ThreadPoolExecutor(max_workers=2) as ex:
        futures = [
            ex.submit(rejecter, "A"),
            ex.submit(rejecter, "B"),
        ]
        for f in as_completed(futures):
            pass

    assert len(results) == 1, f"Expected 1 success, got {len(results)}"
    assert len(errors) == 1, f"Expected 1 error, got {len(errors)}"


# ---------------------------------------------------------------------------
# Test 8: ChangeStore is thread-safe
# ---------------------------------------------------------------------------

def test_change_store_concurrent_put_proposals():
    """
    Multiple threads putting proposals concurrently: all succeed, all stored.
    """
    store = InMemoryChangeStore()
    N = 20

    def putter(i):
        proposal = make_proposal(f"prop-{i:03d}", rule_id=f"GOV-R{i % 3:03d}")
        store.put_proposal(proposal)

    with ThreadPoolExecutor(max_workers=5) as ex:
        futures = [ex.submit(putter, i) for i in range(N)]
        for f in as_completed(futures):
            f.result()

    pending = store.list_pending()
    assert len(pending) == N, f"Expected {N} pending proposals, got {len(pending)}"

    # All should be undecided
    for p in pending:
        assert store.is_decided(p.proposal_id) is False


# ---------------------------------------------------------------------------
# Test 9: VersionedRecord mutate fields correctly
# ---------------------------------------------------------------------------

def test_versioned_record_mutate_multiple_fields():
    """
    mutate() updates multiple fields and increments version correctly.
    """
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class StateRecord(VersionedRecord):
        name: str
        value: int
        active: bool

    rec = StateRecord(version=0, name="init", value=0, active=False)
    updated = rec.mutate(name="updated", value=42, active=True)

    assert updated.version == 1
    assert updated.name == "updated"
    assert updated.value == 42
    assert updated.active is True
    # Original unchanged
    assert rec.version == 0
    assert rec.name == "init"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])