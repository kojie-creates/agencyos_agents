# WQ-331: Concurrency Control & Atomic State Updates — Architectural Design

**WQ:** WQ-331  
**Goal:** Prevent race conditions across concurrent operations  
**Signal:** implementation  
**Architect:** Product Steward → Architect (internal handoff)  
**Date:** 2026-04-13

---

## 1. Locking Strategy

### 1.1 Granularity: Per-Resource with Hierarchical Scope

Three locking scopes, ordered from coarsest to finest:

| Scope | When to use | Examples |
|-------|-------------|----------|
| `org-level` | Operations scoped to an entire organization's state | org-wide policy binding reads, org-level baseline writes |
| `workflow-level` | Operations scoped to a single workflow instance | workflow submission, workflow plan change |
| `resource-level` | Operations on a single record/entity | snapshot store put, rule version entry |

**Rationale:** The InnerLight runtime is multi-tenant. The primary isolation boundary is `org_id`. Within an org, workflows are independent units. The finest grain (resource-level) is for metadata and singletons.

### 1.2 Lock Type: `threading.RLock` (reentrant)

All locks must be `threading.RLock` (reentrant lock) so that the same thread can acquire a lock multiple times without deadlocking. This is required because:

- Snapshot capture may trigger a rule version lookup (which also acquires a lock)
- Approval workflow may emit events that recursively acquire event log locks

### 1.3 Global Lock Registry

A centralized `LockRegistry` class at `runtime/concurrency/lock_registry.py`:

```python
class LockRegistry:
    """
    Centralized lock provider for InnerLight runtime.

    Lazily creates and caches RLock instances per (scope_type, scope_id).
    Scope types: "org", "workflow", "resource"
    Scope ids: org_id, workflow_id, or resource-specific string.
    """

    _instance = None  # Module-level singleton via __new__

    def get_lock(self, scope_type: str, scope_id: str) -> threading.RLock:
        """Return a cached RLock for the given scope."""
```

Usage:
```python
from runtime.concurrency import LockRegistry
registry = LockRegistry()
with registry.get_lock("org", org_id):
    # atomic per-org operations
```

---

## 2. Atomicity Boundaries

### 2.1 Snapshot Capture (snapshot_store + version_store)

`SnapshotCapturer.capture()` reads from `RuleVersionStore` then writes to `InMemorySnapshotStore`. These two operations must be atomic:

```
with registry.get_lock("org", org_id):
    rule_versions = version_store.snapshot()   # read under lock
    snapshot = SystemStateSnapshot(...)
    snapshot_store.put(snapshot)                # write under same lock
```

Engineering must update `SnapshotCapturer` to use the lock.

### 2.2 Governance Change Approval (approval_workflow + change_store)

The `approve()` method has a read-check-write pattern vulnerable to TOCTOU:

```
proposal = store.get_proposal(proposal_id)  # READ
if store.is_decided(proposal_id): ...       # CHECK (split from READ)
store.put_versioned_change(...)             # WRITE
```

Fix: Wrap the entire approve() body in an org-level lock:

```python
def approve(self, proposal_id, approved_by, ...):
    proposal = self._store.get_proposal(proposal_id)
    org_id = proposal.rule_id or proposal.policy_id  # scope by governance domain
    with self._registry.get_lock("resource", f"proposal:{proposal_id}"):
        # atomic: re-check is_decided under lock
        ...
```

### 2.3 Plan Changes (baseline writes)

`Baseline.write()` (or equivalent) must atomically:
1. Read current baseline version
2. Validate no concurrent write to same org+workflow
3. Append new baseline record

Lock scope: `("workflow", f"{org_id}:{workflow_id}")`

---

## 3. Conflict Detection

### 3.1 Version Vector on Mutable Records

For mutable resources (snapshots, change proposals), attach a monotonically increasing `version: int` field starting at 1. On every mutation, increment and compare.

```python
@dataclass(frozen=True)
class VersionedRecord:
    version: int
    ...

    def mutate(self, **updates) -> VersionedRecord:
        """Return new instance with version+1 and applied updates."""
```

Conflict detection: If `stored.version != expected_version` at write time, raise `ConcurrencyConflictError`.

### 3.2 Immutable Records (Event Log, Rule Versions)

These are append-only and use sequence numbers. Conflict = duplicate event_id. Already handled by `ImmutableEventLog` (raises `ImmutableLogError` on duplicate event_id).

### 3.3 Replay Engine

Replay operations are read-only; no conflict detection needed. However, the replay engine must be isolated from concurrent writes — use a dedicated read snapshot to avoid dirty reads.

---

## 4. Retry Logic

### 4.1 Retry Protocol

Operations that encounter a lock contention (`threading.Lock` timeout or `ConcurrencyConflictError`) may retry up to **3 times** with exponential backoff:

| Attempt | Backoff |
|---------|---------|
| 1 | 0ms (first attempt) |
| 2 | 50ms |
| 3 | 100ms |

If all retries fail, raise `ConcurrencyExhaustedError` with details of the failed operation.

### 4.2 Implementation

Engineering should implement a `retry_on_conflict` decorator or a context manager `atomic_write(lock, operation)` that handles acquire/retry/release automatically.

### 4.3 Not Retried

- Lock acquisition timeout (indicates systemic overload — fail fast)
- ImmutableLogError on duplicate event_id (caller error, not retryable)

---

## 5. Specific Implementation Tasks

### Task 1: Lock Registry (new file)

Create `runtime/concurrency/lock_registry.py` with the `LockRegistry` class described in section 1.3.

### Task 2: Snapshot Store Thread Safety

Update `runtime/snapshot/snapshot_store.py`:
- Add `self._lock = threading.RLock()` in `__init__`
- Guard `put()`, `get()`, `get_by_decision()`, `list_all()` with `with self._lock:`

### Task 3: Approval Workflow Atomicity

Update `runtime/governance_change/approval_workflow.py`:
- Add `self._lock = threading.RLock()` in `__init__`
- Guard `approve()` and `reject()` body with `with self._lock:`
- Re-check `is_decided()` inside the lock

### Task 4: Change Store Thread Safety

Update `runtime/governance_change/change_store.py`:
- Add `self._lock = threading.RLock()` in `__init__`
- Guard all mutation methods: `put_proposal()`, `put_versioned_change()`, `mark_decided()`

### Task 5: VersionedRecord Mixin

Create `runtime/concurrency/versioned.py` with a `VersionedRecord` mixin that adds a `version: int` field and a `mutate()` method for safe copy-on-write semantics.

### Task 6: Conflict Exception

Create `runtime/concurrency/exceptions.py` with:
- `ConcurrencyConflictError` — version mismatch on write
- `ConcurrencyExhaustedError` — all retries depleted

---

## 6. Compatibility and Constraints

- Existing `threading.Lock` in `version_store` and `immutable_event_log` are compatible; no changes needed
- New locks must be `RLock` (reentrant) to avoid deadlocks from nested acquisition
- Lock scope strings must be deterministic (same inputs = same lock instance)
- No distributed locking (single-process Python only — `threading` not `multiprocessing`)
- Snapshots are immutable after capture — no conflict detection needed for reads; only writes need locking

---

## 7. Test Strategy (for QA)

1. **Concurrent write test**: Two threads simultaneously call `snapshot_store.put()` with different snapshots — both must succeed and neither must corrupt the other's data
2. **TOCTOU test**: Thread A reads a proposal (not yet decided), Thread B approves it, Thread A then tries to approve — must fail with `ConcurrencyConflictError`
3. **Retry test**: Mock a lock timeout on first attempt, verify retry succeeds
4. **Version conflict test**: Two threads write the same version number — second must raise `ConcurrencyConflictError`
5. **Reentrant safety**: A single operation that acquires the same lock twice from the same thread (nested calls) must not deadlock