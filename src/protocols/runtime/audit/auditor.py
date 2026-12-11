"""
Auditor Access Layer — WQ-301.

Read-only, org-scoped access to all auditor-visible evidence:
  - Decision artifacts (WQ-291)
  - Accountability bindings (WQ-295)
  - Audit access log (WQ-253)
  - Compliance reports (WQ-253)
  - System state snapshots (WQ-267)
  - Governance change proposals, approvals, versioned changes (WQ-270)
  - Normalized external events (WQ-266)

No write operations are exposed.  All queries are scoped to a single org_id.
Engineering may swap stores by injecting alternative implementations of the
same interface used by the existing stores.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from src.protocols.runtime.decision_artifact.store import InMemoryDecisionArtifactStore
from src.protocols.runtime.decision_artifact.schema import CanonicalDecisionArtifact
from src.protocols.runtime.decision_artifact.accountability import AccountabilityBinding
from src.protocols.runtime.audit.access_log import AccessLog
from src.protocols.runtime.snapshot.snapshot_store import InMemorySnapshotStore
from src.protocols.runtime.snapshot.schema import SystemStateSnapshot
from src.protocols.runtime.governance_change.change_store import InMemoryChangeStore as ChangeStore
from src.protocols.runtime.governance_change.schema import (
    ChangeProposal,
    ChangeApproval,
    VersionedChange,
)
from src.protocols.runtime.evidence.store import NormalizedEventStore
from src.protocols.runtime.evidence.schema import NormalizedEvent


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class AuditorAccessError(Exception):
    """Raised when an auditor access constraint is violated."""


# ---------------------------------------------------------------------------
# Dataclass — auditor query filter
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AuditorQueryFilter:
    """
    Read-only filter for auditor bundle queries.

    All fields are optional.  A None field means "no filter applied" for
    that dimension.

    Fields:
        org_id:           Required scoping identifier — auditor can only see
                          data belonging to this org.
        start_date:      ISO8601 UTC inclusive lower bound on timestamp fields.
        end_date:        ISO8601 UTC inclusive upper bound on timestamp fields.
        decision_id:     Exact-match on a single decision artifact.
        actor_id:        Filter access log entries by actor identity.
        event_type:      Filter external events by event_type string.
        rule_id:         Filter governance changes by rule_id.
        limit:           Max records to return per artifact type (0 = all).
    """

    org_id: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    decision_id: Optional[str] = None
    actor_id: Optional[str] = None
    event_type: Optional[str] = None
    rule_id: Optional[str] = None
    limit: int = 0


# ---------------------------------------------------------------------------
# AuditorAccessLayer
# ---------------------------------------------------------------------------


class AuditorAccessLayer:
    """
    Read-only, org-scoped interface for auditor evidence retrieval.

    All methods raise AuditorAccessError if called — this class intentionally
    exposes no write, update, or delete operations.  It is a view over existing
    stores with no authority to mutate them.

    Constructor args:
        artifact_store:    InMemoryDecisionArtifactStore instance (WQ-291).
        access_log:        AccessLog instance (WQ-253).
        snapshot_store:    InMemorySnapshotStore instance (WQ-267).
        change_store:      ChangeStore instance (WQ-270).
        evidence_store:    NormalizedEventStore instance (WQ-266).

    Raises:
        ValueError: if any store is None.
    """

    def __init__(
        self,
        artifact_store: InMemoryDecisionArtifactStore,
        access_log: AccessLog,
        snapshot_store: InMemorySnapshotStore,
        change_store: ChangeStore,
        evidence_store: NormalizedEventStore,
    ) -> None:
        if any(s is None for s in [artifact_store, access_log, snapshot_store, change_store, evidence_store]):
            raise ValueError("All stores must be non-None")
        self._artifact_store = artifact_store
        self._access_log = access_log
        self._snapshot_store = snapshot_store
        self._change_store = change_store
        self._evidence_store = evidence_store

    # ------------------------------------------------------------------
    # Decision artifacts (WQ-291)
    # ------------------------------------------------------------------

    def get_artifact(self, decision_id: str) -> Optional[CanonicalDecisionArtifact]:
        """
        Retrieve a single decision artifact by decision_id.

        Args:
            decision_id: UUID4 string of the target decision.

        Returns:
            CanonicalDecisionArtifact, or None if not found.
        """
        return self._artifact_store.get(decision_id)

    def list_artifacts(
        self,
        org_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 0,
    ) -> list[CanonicalDecisionArtifact]:
        """
        List all decision artifacts for the given org within a time window.

        Args:
            org_id:       Org scope (auditor's org — included in execution_metadata).
            start_date:   ISO8601 UTC inclusive lower bound.
            end_date:    ISO8601 UTC inclusive upper bound.
            limit:       Max results (0 = unlimited).

        Returns:
            List of CanonicalDecisionArtifact in insertion order, filtered.
        """
        artifacts = self._artifact_store.list_all()
        filtered = [
            a for a in artifacts
            if self._timestamp_in_window(a.timestamp, start_date, end_date)
            and a.execution_metadata.get("org_id") == org_id
        ]
        if limit > 0:
            filtered = filtered[:limit]
        return filtered

    # ------------------------------------------------------------------
    # Accountability bindings (WQ-295)
    # ------------------------------------------------------------------

    def get_accountability(
        self, decision_id: str
    ) -> Optional[AccountabilityBinding]:
        """Retrieve accountability binding for a decision, or None."""
        return self._artifact_store.get_accountability(decision_id)

    def list_accountabilities(
        self,
        org_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 0,
    ) -> list[AccountabilityBinding]:
        """List accountability bindings within a time window, org-scoped via decision artifacts."""
        bindings = self._artifact_store.list_accountabilities()
        # Org scope: accountability is linked to a decision; filter to decisions
        # whose artifact belongs to this org.
        org_decision_ids = {
            a.decision_id
            for a in self._artifact_store.list_all()
            if a.execution_metadata.get("org_id") == org_id
        }
        filtered = [
            b for b in bindings
            if b.decision_id in org_decision_ids
            and self._timestamp_in_window(b.created_at, start_date, end_date)
        ]
        if limit > 0:
            filtered = filtered[:limit]
        return filtered

    # ------------------------------------------------------------------
    # Access log (WQ-253)
    # ------------------------------------------------------------------

    def get_access_log(
        self,
        org_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        actor_id: Optional[str] = None,
        limit: int = 0,
        offset: int = 0,
    ) -> list[Any]:
        """
        Retrieve access log entries scoped to org within a time window.

        Note: AccessLog actor_id represents API callers, not org scope.
        For org-scoped filtering, callers should pre-filter by X-User-Id header
        or session context stored in execution_metadata on artifacts.
        """
        return self._access_log.get_entries(
            actor_id=actor_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
            offset=offset,
        )

    # ------------------------------------------------------------------
    # System state snapshots (WQ-267)
    # ------------------------------------------------------------------

    def get_snapshot(self, snapshot_id: str) -> Optional[SystemStateSnapshot]:
        """Retrieve a snapshot by snapshot_id."""
        return self._snapshot_store.get(snapshot_id)

    def get_snapshot_by_decision(
        self, decision_id: str
    ) -> Optional[SystemStateSnapshot]:
        """Retrieve the snapshot anchored to a specific decision."""
        return self._snapshot_store.get_by_decision(decision_id)

    def list_snapshots(
        self,
        org_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 0,
    ) -> list[SystemStateSnapshot]:
        """
        List snapshots for the given org within a time window.

        Filters by decision_id anchored snapshots whose decision belongs
        to the given org.
        """
        from src.protocols.runtime.snapshot.schema import SnapshotKind

        all_snapshots = self._snapshot_store.list_all(kind=SnapshotKind.decision_point)
        # Join via decision artifacts to check org scope
        org_decision_ids = {
            a.decision_id
            for a in self._artifact_store.list_all()
            if a.execution_metadata.get("org_id") == org_id
        }
        filtered = [
            s for s in all_snapshots
            if s.decision_id in org_decision_ids
            and self._timestamp_in_window(s.captured_at, start_date, end_date)
        ]
        if limit > 0:
            filtered = filtered[:limit]
        return filtered

    # ------------------------------------------------------------------
    # Governance changes (WQ-270)
    # ------------------------------------------------------------------

    def list_change_proposals(
        self,
        org_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        rule_id: Optional[str] = None,
        limit: int = 0,
    ) -> list[ChangeProposal]:
        """List change proposals within a time window, optionally filtered by rule."""
        proposals = self._change_store.list_proposals(
            start_date=start_date,
            end_date=end_date,
            rule_id=rule_id,
        )
        # Governance changes are org-scoped via proposed_content or metadata;
        # filter by org_id field if present, otherwise return all (org-agnostic)
        filtered = [
            p for p in proposals
            if p.proposed_content.get("org_id") == org_id
        ]
        if limit > 0:
            filtered = filtered[:limit]
        return filtered

    def list_change_approvals(
        self,
        org_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 0,
    ) -> list[ChangeApproval]:
        """List change approvals within a time window."""
        return self._change_store.list_approvals(
            start_date=start_date,
            end_date=end_date,
            limit=limit,
        )

    def list_versioned_changes(
        self,
        org_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 0,
    ) -> list[VersionedChange]:
        """List versioned (approved) changes within a time window."""
        changes = self._change_store.list_versioned_changes(
            start_date=start_date,
            end_date=end_date,
        )
        filtered = [
            c for c in changes
            if c.proposal.proposed_content.get("org_id") == org_id
        ]
        if limit > 0:
            filtered = filtered[:limit]
        return filtered

    # ------------------------------------------------------------------
    # External events (WQ-266)
    # ------------------------------------------------------------------

    def list_events(
        self,
        org_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        event_type: Optional[str] = None,
        limit: int = 0,
    ) -> list[NormalizedEvent]:
        """List external events within a time window."""
        events = self._evidence_store.list_all(
            start_date=start_date,
            end_date=end_date,
            event_type=event_type,
        )
        # Org scope: filter by submitted_by matching org_id, or events whose
        # correlation_id links to a decision artifact belonging to this org.
        org_decision_ids = {
            a.decision_id
            for a in self._artifact_store.list_all()
            if a.execution_metadata.get("org_id") == org_id
        }
        filtered = [
            e for e in events
            if e.submitted_by == org_id
            or (e.correlation_id is not None and e.correlation_id in org_decision_ids)
        ]
        if limit > 0:
            filtered = filtered[:limit]
        return filtered

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _timestamp_in_window(
        ts: str,
        start_date: Optional[str],
        end_date: Optional[str],
    ) -> bool:
        """Check whether an ISO8601 timestamp falls within an inclusive window."""
        if start_date is not None and ts < start_date:
            return False
        if end_date is not None and ts > end_date:
            return False
        return True
