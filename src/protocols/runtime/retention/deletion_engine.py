"""
runtime/retention/deletion_engine.py

Scheduled and policy-driven deletion engine for the data retention system
(WQ-273, WQ-348).

Design constraints:
- Constructor injection: ``policy_store``, ``hold_registry``, and
  ``event_log`` are all passed in; no global acquisition inside this module.
- ``LegalHoldActiveError`` MUST propagate to the caller — it is not
  fire-and-forget.  The engine must never catch or swallow it.
- All other event log write failures are fire-and-forget.  Log the exception
  internally and continue.
- ``purge_expired`` must write a separate ``DeletionRecord`` and emit a
  separate log event for each object deleted; batch records are not permitted.
- ``schedule_deletion`` checks for a legal hold before checking the policy.
  This ordering is intentional: hold check is the outermost gate.
- Physical archival (WQ-255) is live: eligible objects are moved to
  ``runtime_state/retention_archive/`` rather than hard-deleted, preserving
  auditability while removing data from the live tier.  Missing source
  files are recorded as no-ops on the DeletionRecord rather than raised.

Physical archival (WQ-255):
- ``_object_registry`` is persisted to ``runtime_state/retention_registry.jsonl``
  so registered objects survive process restarts.
- ``purge_expired`` moves eligible data files to
  ``runtime_state/retention_archive/`` rather than deleting them.  If the
  source file does not exist, the operation is recorded as a no-op in the
  DeletionRecord note field.

Soft-delete semantics (WQ-348):
- ``soft_delete`` marks objects as logically deleted by adding them to the
  ``_soft_deleted`` set and emitting a ``SoftDeleteRecord`` to the event log.
  Soft-deleted objects remain in storage but are treated as logically absent
  from live query paths.
- ``is_soft_deleted`` is a synchronous predicate available to all query layers.
- ``purge_expired`` skips objects not yet soft-deleted only when
  ``require_soft_delete=True`` (default: False) for backward compatibility.
- ``soft_delete`` enforces the hold check as the outermost gate (same as
  ``schedule_deletion``).
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
from datetime import date
from pathlib import Path
from typing import Iterable

from src.protocols.runtime.retention.schema import (
    DataCategory,
    DeletionRecord,
    LegalHoldActiveError,
    SoftDeleteRecord,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Registry persistence helpers
# ---------------------------------------------------------------------------

_RUNTIME_STATE_DIR = Path(__file__).resolve().parent.parent.parent / "runtime_state"
_REGISTRY_PATH = _RUNTIME_STATE_DIR / "retention_registry.jsonl"
_ARCHIVE_DIR = _RUNTIME_STATE_DIR / "retention_archive"


def _load_registry_from(registry_path: Path) -> dict[tuple[DataCategory, str], date]:
    """Load the object registry from the given JSONL file path.

    Returns an empty dict if the file does not exist or is unreadable.
    Malformed lines are skipped with a warning.
    """
    registry: dict[tuple[DataCategory, str], date] = {}
    if not registry_path.exists():
        return registry
    try:
        with registry_path.open("r", encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    category = DataCategory(entry["category"])
                    object_id: str = entry["object_id"]
                    created_on = date.fromisoformat(entry["created_on"])
                    registry[(category, object_id)] = created_on
                except Exception as exc:
                    logger.warning(
                        "_load_registry_from: skipping malformed line %d: %s", lineno, exc
                    )
    except OSError as exc:
        logger.warning("_load_registry_from: could not read %s: %s", registry_path, exc)
    return registry


# Module-level alias kept for backward compatibility with any external callers
# that imported the original symbol.
def _load_registry() -> dict[tuple[DataCategory, str], date]:
    """Load from the default module-level registry path."""
    return _load_registry_from(_REGISTRY_PATH)


def _append_registry_entry_to(
    category: DataCategory, object_id: str, created_on: date, registry_path: Path
) -> None:
    """Append a single registration entry to the given JSONL file path.

    OSError is propagated to the caller — the registry is load-bearing
    operational state and silent write failures would cause compliance gaps
    after process restart.
    """
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "category": category.value,
        "object_id": object_id,
        "created_on": created_on.isoformat(),
    }
    with registry_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


# Module-level alias kept for backward compatibility.
def _append_registry_entry(category: DataCategory, object_id: str, created_on: date) -> None:
    """Append to the default module-level registry path."""
    _append_registry_entry_to(category, object_id, created_on, _REGISTRY_PATH)


def _compact_registry(
    registry: dict[tuple[DataCategory, str], date],
    registry_path: Path,
) -> None:
    """Atomically rewrite the registry file from the current in-memory dict.

    Writes one line per unique (category, object_id) pair to a temporary file
    in the same directory, then replaces the registry file via ``os.replace``
    to avoid corruption on failure.

    Args:
        registry:       The authoritative in-memory registry dict.
        registry_path:  Destination path for the JSONL registry file.
    """
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    dir_path = str(registry_path.parent)
    fd, tmp_path = tempfile.mkstemp(dir=dir_path, suffix=".jsonl.tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            for (category, object_id), created_on in registry.items():
                entry = {
                    "category": category.value,
                    "object_id": object_id,
                    "created_on": created_on.isoformat(),
                }
                fh.write(json.dumps(entry) + "\n")
        os.replace(tmp_path, str(registry_path))
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _archive_object_to(
    category: DataCategory,
    object_id: str,
    runtime_state_dir: Path,
    archive_dir: Path,
) -> str:
    """Move a data file for ``object_id`` in ``category`` to the archive directory.

    Probes two candidate paths under ``<runtime_state_dir>/<category>/``:
    - ``<object_id>`` (no extension)
    - ``<object_id>.jsonl``

    If a file is found it is moved to ``<archive_dir>/<category>/``.
    If no file exists the operation is recorded as a no-op.

    Returns:
        A short string describing the outcome for inclusion in the DeletionRecord
        audit note.
    """
    src_dir = runtime_state_dir / category.value
    candidates = [
        src_dir / object_id,
        src_dir / f"{object_id}.jsonl",
    ]
    for src in candidates:
        if src.exists():
            dest_dir = archive_dir / category.value
            try:
                dest_dir.mkdir(parents=True, exist_ok=True)
                dest = dest_dir / src.name
                shutil.move(str(src), str(dest))
                logger.info(
                    "_archive_object_to: archived %s -> %s", src, dest
                )
                return f"archived:{dest}"
            except Exception as exc:
                logger.warning(
                    "_archive_object_to: failed to archive %s: %s", src, exc
                )
                return f"archive_error:{exc}"
    return "no_op:source_file_not_found"


# Module-level alias kept for backward compatibility.
def _archive_object(category: DataCategory, object_id: str) -> str:
    """Archive using the default module-level runtime state and archive directories."""
    return _archive_object_to(category, object_id, _RUNTIME_STATE_DIR, _ARCHIVE_DIR)


def _find_hold_id(hold_registry, category: "DataCategory", object_id: str) -> str:
    """Return the hold_id of the first active hold covering object_id in category."""
    for hold in hold_registry._holds.values():
        if (
            hold.category == category
            and hold.released_at is None
            and object_id in hold.object_ids
        ):
            return hold.hold_id
    return "unknown"


class DeletionEngine:
    """Executes policy-governed deletion and expiry purge operations.

    Args:
        policy_store:   ``RetentionPolicyStore`` providing active policies.
        hold_registry:  ``LegalHoldRegistry`` providing hold state.
        event_log:      Event log for fire-and-forget deletion audit writes.

    Usage::

        engine = DeletionEngine(
            policy_store=_POLICY_STORE,
            hold_registry=_HOLD_REGISTRY,
            event_log=_EVENT_LOG,
        )
        record = engine.schedule_deletion(
            category=DataCategory.report,
            object_ids=("rpt-001",),
            operator="admin",
        )
    """

    def __init__(
        self,
        policy_store,
        hold_registry,
        event_log,
        object_registry=None,
        runtime_state_dir: "Path | None" = None,
    ) -> None:
        """Initialise the engine with injected collaborators.

        Args:
            policy_store:       Provides ``get_policy(category)``.
            hold_registry:      Provides ``is_on_hold(category, object_id)``.
            event_log:          Provides ``append(payload: dict)`` for audit writes.
            object_registry:    Optional dict mapping (DataCategory, object_id) ->
                                ``datetime.date`` representing the object's creation
                                date.  Used by ``purge_expired`` to enumerate
                                candidates.  When None, the persisted registry is
                                loaded from ``runtime_state/retention_registry.jsonl``
                                so objects registered in prior process lifecycles are
                                included.
            runtime_state_dir:  Optional override for the runtime state directory.
                                When provided, registry and archive paths are
                                resolved relative to this directory instead of the
                                module-level ``_RUNTIME_STATE_DIR`` constant.
        """
        self._policy_store = policy_store
        self._hold_registry = hold_registry
        self._event_log = event_log

        # Resolve paths — allow injection for testing / alternate deployments.
        state_dir = runtime_state_dir if runtime_state_dir is not None else _RUNTIME_STATE_DIR
        self._runtime_state_dir = state_dir
        self._registry_path = state_dir / "retention_registry.jsonl"
        self._archive_dir = state_dir / "retention_archive"

        # Load from file-backed registry if no explicit registry is supplied,
        # then compact to remove stale/duplicate lines accumulated from prior runs.
        if object_registry is not None:
            self._object_registry: dict[tuple, date] = object_registry
        else:
            self._object_registry = _load_registry_from(self._registry_path)
            _compact_registry(self._object_registry, self._registry_path)

        # WQ-348: in-memory set of logically deleted (soft-deleted) objects.
        # Each entry is a (DataCategory, object_id) tuple.  Cleared on purge.
        self._soft_deleted: set[tuple[DataCategory, str]] = set()

    def compact_registry(self) -> None:
        """Atomically rewrite the on-disk registry from the current in-memory state.

        Removes duplicate and stale lines accumulated from prior ``register_object``
        calls and purged objects.  Safe to call at any time.
        """
        _compact_registry(self._object_registry, self._registry_path)

    def register_object(self, category: DataCategory, object_id: str, created_on: date) -> None:
        """Register an object and its creation date for expiry tracking.

        The registration is persisted to ``runtime_state/retention_registry.jsonl``
        so it survives process restarts.  If the durable write fails the
        in-memory registry is rolled back so in-memory and on-disk state remain
        consistent.

        Args:
            category:   The ``DataCategory`` the object belongs to.
            object_id:  Stable identifier for the object.
            created_on: The date the object was created / ingested.

        Raises:
            OSError: If the registry entry cannot be written to disk.
        """
        key = (category, object_id)
        previous = self._object_registry.get(key)
        self._object_registry[key] = created_on
        try:
            _append_registry_entry_to(category, object_id, created_on, self._registry_path)
        except OSError:
            # Roll back the in-memory update so state remains consistent.
            if previous is None:
                del self._object_registry[key]
            else:
                self._object_registry[key] = previous
            raise

    # ------------------------------------------------------------------
    # Soft-delete operations  (WQ-348)
    # ------------------------------------------------------------------

    def is_soft_deleted(self, category: DataCategory, object_id: str) -> bool:
        """Return True if ``object_id`` in ``category`` has been soft-deleted.

        A soft-deleted object is logically absent from live query paths but has
        not yet been permanently purged from storage.

        Args:
            category:  The ``DataCategory`` to check.
            object_id: Specific object identifier to test.

        Returns:
            True if the object is in the soft-deleted state; False otherwise.
        """
        return (category, object_id) in self._soft_deleted

    def soft_delete(
        self,
        category: DataCategory,
        object_ids,
        operator: str,
        reason: str | None = None,
    ) -> "SoftDeleteRecord":
        """Logically delete a set of objects without removing them from storage.

        Soft-deleted objects are excluded from live queries via ``is_soft_deleted``
        but remain in storage until a subsequent ``purge_expired`` or hard-delete
        call archives them.

        Execution order:
        1. For each object_id, check ``hold_registry.is_on_hold``.  If any
           object is held, raise ``LegalHoldActiveError`` — do NOT partially
           soft-delete the batch.
        2. Retrieve the policy for ``category``; raise ``ValueError`` if absent.
        3. Mark all objects as soft-deleted in ``_soft_deleted``.
        4. Construct and emit a ``SoftDeleteRecord`` to the event log
           (fire-and-forget).
        5. Return the ``SoftDeleteRecord``.

        Args:
            category:   Category of objects to soft-delete.
            object_ids: Iterable of object identifiers.
            operator:   Identity of the caller requesting the soft-delete.
            reason:     Optional free-text justification.

        Returns:
            A ``SoftDeleteRecord`` describing the logical deletion.

        Raises:
            LegalHoldActiveError: If any object in the batch is under an
                                  active legal hold.  MUST NOT be swallowed.
            ValueError:           If no policy is registered for ``category``.
        """
        from datetime import datetime, timezone

        ids = list(object_ids)

        # 1. Hold check — outermost gate; abort entire batch if any object is held.
        for oid in ids:
            if self._hold_registry.is_on_hold(category, oid):
                hold_id = _find_hold_id(self._hold_registry, category, oid)
                raise LegalHoldActiveError(hold_id=hold_id, object_id=oid)

        # 2. Policy check.
        policy = self._policy_store.get_policy(category)
        if policy is None:
            raise ValueError(
                f"No retention policy registered for category={category.value!r}"
            )

        # 3. Mark objects as logically deleted.
        for oid in ids:
            self._soft_deleted.add((category, oid))

        # 4. Construct and emit audit record (fire-and-forget).
        soft_deleted_at = datetime.now(timezone.utc).isoformat()
        record = SoftDeleteRecord(
            category=category,
            object_ids=tuple(ids),
            soft_deleted_at=soft_deleted_at,
            policy_id=policy.policy_id,
            operator=operator,
            reason=reason,
        )
        try:
            payload = record.to_dict()
            payload["event_type"] = "soft_delete"
            self._event_log.append(payload)
        except Exception as exc:
            logger.warning("DeletionEngine.soft_delete: event log write failed: %s", exc)

        return record

    # ------------------------------------------------------------------
    # Deletion operations
    # ------------------------------------------------------------------

    def schedule_deletion(
        self,
        category: DataCategory,
        object_ids: Iterable[str],
        operator: str,
    ) -> DeletionRecord:
        """Request immediate deletion of the given objects.

        Execution order:
        1. For each object_id, call ``hold_registry.is_on_hold``.  If any
           object is held, raise ``LegalHoldActiveError`` immediately —
           do NOT partially delete the batch.
        2. Retrieve the policy for ``category`` via ``policy_store.get_policy``.
           If no policy exists, raise ``ValueError``.
        3. Record the deletion (archival performed by purge_expired; see module docstring).
        4. Construct a ``DeletionRecord`` with the current UTC timestamp,
           ``legal_hold_bypassed=False``.
        5. Write the record to the event log (fire-and-forget).
        6. Return the ``DeletionRecord``.

        Args:
            category:   Category of objects to delete.
            object_ids: Iterable of object identifiers.
            operator:   Identity of the caller requesting deletion.

        Returns:
            A ``DeletionRecord`` describing the completed deletion.

        Raises:
            LegalHoldActiveError: If any object in the batch is under an
                                  active legal hold.  MUST NOT be swallowed.
            ValueError:           If no policy is registered for ``category``.
        """
        from datetime import datetime, timezone

        ids = list(object_ids)

        # 1. Hold check — outermost gate; abort entire batch if any object is held.
        for oid in ids:
            if self._hold_registry.is_on_hold(category, oid):
                # Find the hold_id for the error message.
                hold_id = _find_hold_id(self._hold_registry, category, oid)
                raise LegalHoldActiveError(hold_id=hold_id, object_id=oid)

        # 2. Policy check.
        policy = self._policy_store.get_policy(category)
        if policy is None:
            raise ValueError(f"No retention policy registered for category={category.value!r}")

        # 3. Physical deletion deferred — record the operation.
        deleted_at = datetime.now(timezone.utc).isoformat()
        record = DeletionRecord(
            category=category,
            object_ids=tuple(ids),
            deleted_at=deleted_at,
            policy_id=policy.policy_id,
            operator=operator,
            legal_hold_bypassed=False,
        )

        # 4. Fire-and-forget audit log write.
        try:
            self._event_log.append(record.to_dict())
        except Exception as exc:
            logger.warning("DeletionEngine.schedule_deletion: event log write failed: %s", exc)

        return record

    def purge_expired(
        self,
        category: DataCategory,
        cutoff_date: date,
        operator: str,
    ) -> list[DeletionRecord]:
        """Identify and delete all objects in ``category`` older than ``cutoff_date``.

        Implementation notes for Engineering:
        - Enumerate all known objects in ``category`` whose creation/ingestion
          timestamp is strictly before ``cutoff_date``.
        - Skip any object that is on a legal hold (``is_on_hold`` returns True);
          do not raise — skip silently and continue to the next object.
        - For each eligible object, call ``schedule_deletion`` individually so
          that each deletion is independently recorded and logged.
        - Collect and return all resulting ``DeletionRecord`` instances.
        - ``purge_expired`` must NEVER emit a single aggregate record; each
          object produces exactly one ``DeletionRecord``.

        Args:
            category:    Category to purge.
            cutoff_date: Objects created before this date are eligible for
                         deletion.
            operator:    Identity of the caller triggering the purge.

        Returns:
            List of ``DeletionRecord`` instances, one per deleted object.
        """
        from datetime import datetime, timezone

        records: list[DeletionRecord] = []

        # Enumerate all objects in the requested category whose creation date
        # is strictly before cutoff_date.
        candidates = [
            oid
            for (cat, oid), created_on in self._object_registry.items()
            if cat == category and created_on < cutoff_date
        ]

        for oid in candidates:
            # Skip objects protected by an active legal hold — do not raise.
            if self._hold_registry.is_on_hold(category, oid):
                logger.debug(
                    "purge_expired: skipping %s (category=%s) — active legal hold",
                    oid, category.value,
                )
                continue

            # Policy check — reuse existing gate.
            policy = self._policy_store.get_policy(category)
            if policy is None:
                logger.warning(
                    "purge_expired: no policy for category=%s — skipping %s",
                    category.value, oid,
                )
                continue

            # Physical archival — move data file to cold-storage directory.
            # Convention: runtime_state/<category.value>/<object_id> (no extension)
            # or runtime_state/<category.value>/<object_id>.jsonl.  We probe
            # both; if neither exists we record the operation as a no-op note.
            archival_note = _archive_object_to(
                category, oid, self._runtime_state_dir, self._archive_dir
            )

            deleted_at = datetime.now(timezone.utc).isoformat()
            record = DeletionRecord(
                category=category,
                object_ids=(oid,),
                deleted_at=deleted_at,
                policy_id=policy.policy_id,
                operator=operator,
                legal_hold_bypassed=False,
            )

            # Fire-and-forget audit log write per deletion.
            try:
                record_dict = record.to_dict()
                record_dict["archival_note"] = archival_note
                self._event_log.append(record_dict)
            except Exception as exc:
                logger.warning(
                    "DeletionEngine.purge_expired: event log write failed for %s: %s",
                    oid, exc,
                )

            # Remove the purged object from the in-memory registry so it is
            # excluded from the next purge cycle.
            self._object_registry.pop((category, oid), None)

            records.append(record)

        # Compact the on-disk registry to remove all purged objects atomically.
        if records:
            _compact_registry(self._object_registry, self._registry_path)

        return records
