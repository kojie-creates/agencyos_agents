"""
WQ-UNI-3360 — Decision Appeal and Contestability Workflow.

Extends the enforcement-gate appeal pattern to broader governance decisions.
Where appeal_registry.py handles enforcement-gate appeals (BLOCKED_WITH_PATH,
BLOCKED_EXCEPTION), ContestabilityWorkflow handles appeals of non-enforcement
decisions: warnings, holds, degrades, disputes, and allowances.

Design:
  - Original decision is NEVER mutated.
  - Each contestability request links to the original decision.
  - Overturned decisions produce a new TrustReceipt with supersedes field.
  - Preserves original evidence and decision state for audit.
  - Builds on prism/contestability patterns for subject-facing workflows.

States:
  - filed:              Contestability request submitted.
  - under_review:       Being reviewed by an authorized arbiter.
  - upheld:             Original decision stands.
  - overturned:         Original decision reversed; superseding decision issued.
  - dismissed:          Request dismissed as invalid or out of scope.
  - deadline_expired:   Review deadline passed without resolution.

Dependencies:
  - runtime/decision_artifact/trust_receipt.py (TrustReceipt)
  - runtime/compliance/invariant/appeal_registry.py (enforcement appeals)
  - runtime/prism/contestability/ (subject-facing contestation)
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Contestability Status
# ---------------------------------------------------------------------------

class ContestabilityStatus(str, Enum):
    """Lifecycle state for a contestability request."""
    FILED = "filed"
    UNDER_REVIEW = "under_review"
    UPHELD = "upheld"
    OVERTURNED = "overturned"
    DISMISSED = "dismissed"
    DEADLINE_EXPIRED = "deadline_expired"


class AppealableDecisionType(str, Enum):
    """Categories of decisions that may be appealed or contested."""
    ENFORCEMENT_BLOCK = "enforcement_block"
    WARNING = "warning"
    HOLD = "hold"
    DEGRADE = "degrade"
    DISPUTE = "dispute"
    ALLOW = "allow"
    OVERRIDE_REJECTION = "override_rejection"
    GOVERNANCE_ACTION = "governance_action"
    CONTENT_REVIEW = "content_review"


# ---------------------------------------------------------------------------
# Contestability Request
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ContestabilityRequest:
    """Immutable record of a contestability/appeal request.

    Fields:
      request_id:         Unique identifier for this request.
      decision_id:        ID of the original decision being contested.
      decision_type:      Type of decision being appealed.
      filed_by:           Actor who filed the contestability request.
      reason:             Justification for the contestability request.
      evidence_snapshot:  Snapshot of evidence at time of original decision.
      filed_at:           ISO8601 UTC timestamp.
      deadline:           ISO8601 UTC deadline for resolution.
      status:             Current ContestabilityStatus.
    """
    request_id: str
    decision_id: str
    decision_type: str
    filed_by: str
    reason: str
    evidence_snapshot: dict | None = None
    filed_at: str = ""
    deadline: str = ""
    status: ContestabilityStatus = ContestabilityStatus.FILED

    def to_dict(self) -> dict:
        return {
            "request_id": self.request_id,
            "decision_id": self.decision_id,
            "decision_type": self.decision_type,
            "filed_by": self.filed_by,
            "reason": self.reason,
            "evidence_snapshot": self.evidence_snapshot,
            "filed_at": self.filed_at,
            "deadline": self.deadline,
            "status": self.status.value,
        }


# ---------------------------------------------------------------------------
# Contestability Resolution
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ContestabilityResolution:
    """Resolution of a contestability request.

    Fields:
      resolution_id:       Unique identifier for this resolution.
      request_id:          Links to the ContestabilityRequest.
      resolved_by:         Actor who resolved the contestability.
      resolution:          ContestabilityStatus (UPHELD, OVERTURNED, or DISMISSED).
      reason:              Justification for the resolution.
      superseding_decision_id: ID of new decision if OVERTURNED (optional).
      resolved_at:         ISO8601 UTC timestamp.
      authority_basis:     Citation of authority for this resolution.
    """
    resolution_id: str
    request_id: str
    resolved_by: str
    resolution: ContestabilityStatus
    reason: str
    superseding_decision_id: Optional[str] = None
    resolved_at: str = ""
    authority_basis: str = ""

    def to_dict(self) -> dict:
        return {
            "resolution_id": self.resolution_id,
            "request_id": self.request_id,
            "resolved_by": self.resolved_by,
            "resolution": self.resolution.value,
            "reason": self.reason,
            "superseding_decision_id": self.superseding_decision_id,
            "resolved_at": self.resolved_at,
            "authority_basis": self.authority_basis,
        }


# ---------------------------------------------------------------------------
# Valid status transitions
# ---------------------------------------------------------------------------

_VALID_TRANSITIONS: dict[ContestabilityStatus, list[ContestabilityStatus]] = {
    ContestabilityStatus.FILED: [
        ContestabilityStatus.UNDER_REVIEW,
        ContestabilityStatus.DISMISSED,
    ],
    ContestabilityStatus.UNDER_REVIEW: [
        ContestabilityStatus.UPHELD,
        ContestabilityStatus.OVERTURNED,
        ContestabilityStatus.DISMISSED,
        ContestabilityStatus.DEADLINE_EXPIRED,
    ],
    ContestabilityStatus.UPHELD: [],
    ContestabilityStatus.OVERTURNED: [],
    ContestabilityStatus.DISMISSED: [],
    ContestabilityStatus.DEADLINE_EXPIRED: [
        ContestabilityStatus.UNDER_REVIEW,  # late escalation
    ],
}


def is_valid_transition(current: ContestabilityStatus, next_status: ContestabilityStatus) -> bool:
    """Check if a transition between contestability states is valid."""
    return next_status in _VALID_TRANSITIONS.get(current, [])


# ---------------------------------------------------------------------------
# Contestability Registry
# ---------------------------------------------------------------------------

class ContestabilityRegistry:
    """Thread-safe in-memory registry for contestability requests and resolutions.

    Usage::

        registry = ContestabilityRegistry()
        request = registry.file_request(
            decision_id="dec-001",
            decision_type="enforcement_block",
            filed_by="user-1",
            reason="New evidence contradicts block basis",
            evidence_snapshot={"origin": "human_attested", "key": "value"},
        )
        resolution = registry.resolve(
            request_id=request.request_id,
            resolved_by="arbiter-1",
            resolution=ContestabilityStatus.OVERTURNED,
            reason="New evidence resolves provenance gap",
            superseding_decision_id="dec-002",
            authority_basis="Arbiter Pool assignment",
        )
    """

    def __init__(self) -> None:
        self._requests: dict[str, ContestabilityRequest] = {}
        self._resolutions: dict[str, ContestabilityResolution] = {}
        self._reflection_results: dict[str, object] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    # Filing
    # ------------------------------------------------------------------ #

    def file_request(
        self,
        decision_id: str,
        decision_type: str,
        filed_by: str,
        reason: str,
        evidence_snapshot: dict | None = None,
        deadline_days: int = 30,
        *,
        now_fn=None,
    ) -> ContestabilityRequest:
        """File a contestability request against a decision.

        Parameters:
            decision_id:       ID of the decision being contested.
            decision_type:     Type of decision (AppealableDecisionType value).
            filed_by:          Actor filing the request.
            reason:            Justification for the contestability request.
            evidence_snapshot: Snapshot of evidence at original decision time.
            deadline_days:     Days until resolution deadline.
            now_fn:            Optional time source for deterministic testing.

        Returns:
            Frozen ContestabilityRequest.
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))
        now_iso = _now().isoformat()
        from datetime import timedelta
        deadline = (_now() + timedelta(days=deadline_days)).isoformat()

        request = ContestabilityRequest(
            request_id=uuid.uuid4().hex,
            decision_id=decision_id,
            decision_type=decision_type,
            filed_by=filed_by,
            reason=reason,
            evidence_snapshot=evidence_snapshot,
            filed_at=now_iso,
            deadline=deadline,
            status=ContestabilityStatus.FILED,
        )

        with self._lock:
            self._requests[request.request_id] = request

        return request

    # ------------------------------------------------------------------ #
    # State transitions
    # ------------------------------------------------------------------ #

    def transition(
        self,
        request_id: str,
        next_status: ContestabilityStatus,
        *,
        now_fn=None,
    ) -> Optional[ContestabilityRequest]:
        """Transition a request to a new status.

        Returns updated request, or None if request not found or transition invalid.
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))

        with self._lock:
            request = self._requests.get(request_id)
            if request is None:
                return None

            if not is_valid_transition(request.status, next_status):
                return None

            # Create updated request with new status
            updated = ContestabilityRequest(
                request_id=request.request_id,
                decision_id=request.decision_id,
                decision_type=request.decision_type,
                filed_by=request.filed_by,
                reason=request.reason,
                evidence_snapshot=request.evidence_snapshot,
                filed_at=request.filed_at,
                deadline=request.deadline,
                status=next_status,
            )
            self._requests[request_id] = updated

        return updated

    # ------------------------------------------------------------------ #
    # Resolve
    # ------------------------------------------------------------------ #

    def resolve(
        self,
        request_id: str,
        resolved_by: str,
        resolution: ContestabilityStatus,
        reason: str,
        superseding_decision_id: Optional[str] = None,
        authority_basis: str = "",
        *,
        now_fn=None,
        monitor_registry: "MonitorRegistry | None" = None,
    ) -> Optional[ContestabilityResolution]:
        """Resolve a contestability request.

        Parameters:
            request_id:              ID of the request to resolve.
            resolved_by:             Actor resolving the request.
            resolution:              UPHELD, OVERTURNED, or DISMISSED.
            reason:                  Justification.
            superseding_decision_id: Required if OVERTURNED — ID of new decision.
            authority_basis:         Citation of authority for this resolution.
            now_fn:                  Optional time source for deterministic testing.

        Returns:
            ContestabilityResolution, or None if request not found or invalid.

        Raises:
            ValueError: If resolution is OVERTURNED without superseding_decision_id.
        """
        if resolution == ContestabilityStatus.OVERTURNED and not superseding_decision_id:
            raise ValueError(
                "OVERTURNED resolution requires superseding_decision_id"
            )

        if resolution not in (ContestabilityStatus.UPHELD, ContestabilityStatus.OVERTURNED,
                              ContestabilityStatus.DISMISSED):
            raise ValueError(
                f"Resolution must be UPHELD, OVERTURNED, or DISMISSED; got {resolution}"
            )

        _now = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))
        now_iso = _now().isoformat()

        # Transition the request first
        updated = self.transition(request_id, resolution, now_fn=now_fn)
        if updated is None:
            return None

        resolution_record = ContestabilityResolution(
            resolution_id=uuid.uuid4().hex,
            request_id=request_id,
            resolved_by=resolved_by,
            resolution=resolution,
            reason=reason,
            superseding_decision_id=superseding_decision_id,
            resolved_at=now_iso,
            authority_basis=authority_basis,
        )

        with self._lock:
            self._resolutions[request_id] = resolution_record

        # reflect() — governance observation (WQ-UNI-3428 REQ-3428-004 through 006)
        from datetime import datetime as _datetime
        from src.protocols.runtime.boundary.state import BoundaryResult, ExecutionBoundaryState, SimulationMode
        from src.protocols.runtime.governance.reflection_gate import (
            ReflectionVerdict, RuleDef, observe_drift, reflect,
        )

        boundary_result = BoundaryResult(
            state=ExecutionBoundaryState.observe,
            reason_code=f"contestability_{resolution_record.resolution.value}",
            reason=resolution_record.reason,
            next_action=None,
            source_rule_refs=("contestability.resolution",),
            decision_id=resolution_record.request_id,
            mode=SimulationMode.production,
            created_at=_datetime.fromisoformat(
                resolution_record.resolved_at.replace("Z", "+00:00")
            ),
        )

        rules = {
            "contestability.resolution": RuleDef(
                rule_id="contestability.resolution",
                expected_state=ExecutionBoundaryState.observe,
            ),
        }

        result = reflect(boundary_result, rules, monitor_registry=monitor_registry)

        if result.verdict in (ReflectionVerdict.DRIFTED, ReflectionVerdict.DRIFTED_UNRELIABLE):
            observe_drift(result)  # pragma: no cover — observe/observe always CONFIRMED

        with self._lock:
            self._reflection_results[request_id] = result

        return resolution_record

    # ------------------------------------------------------------------ #
    # Deadline management
    # ------------------------------------------------------------------ #

    def check_deadlines(self, *, now_fn=None) -> list[ContestabilityRequest]:
        """Find requests past their deadline that are still in review.

        Returns list of requests that were transitioned to DEADLINE_EXPIRED.
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))
        expired: list[ContestabilityRequest] = []

        with self._lock:
            for req_id, request in list(self._requests.items()):
                if request.status not in (ContestabilityStatus.FILED, ContestabilityStatus.UNDER_REVIEW):
                    continue
                if not request.deadline:
                    continue
                try:
                    deadline_dt = datetime.fromisoformat(request.deadline.replace("Z", "+00:00"))
                    if _now() > deadline_dt:
                        updated = ContestabilityRequest(
                            request_id=request.request_id,
                            decision_id=request.decision_id,
                            decision_type=request.decision_type,
                            filed_by=request.filed_by,
                            reason=request.reason,
                            evidence_snapshot=request.evidence_snapshot,
                            filed_at=request.filed_at,
                            deadline=request.deadline,
                            status=ContestabilityStatus.DEADLINE_EXPIRED,
                        )
                        self._requests[req_id] = updated
                        expired.append(updated)
                except (ValueError, AttributeError):
                    pass

        return expired

    # ------------------------------------------------------------------ #
    # Query API
    # ------------------------------------------------------------------ #

    def get_request(self, request_id: str) -> Optional[ContestabilityRequest]:
        """Return a contestability request by ID."""
        with self._lock:
            return self._requests.get(request_id)

    def get_resolution(self, request_id: str) -> Optional[ContestabilityResolution]:
        """Return the resolution for a request, or None if not resolved."""
        with self._lock:
            return self._resolutions.get(request_id)

    def get_requests_for_decision(self, decision_id: str) -> list[ContestabilityRequest]:
        """Return all contestability requests for a decision."""
        with self._lock:
            return [
                req for req in self._requests.values()
                if req.decision_id == decision_id
            ]

    def get_pending_requests(self) -> list[ContestabilityRequest]:
        """Return requests that are still pending (filed or under review)."""
        with self._lock:
            return [
                req for req in self._requests.values()
                if req.status in (ContestabilityStatus.FILED, ContestabilityStatus.UNDER_REVIEW)
            ]

    def list_all_requests(self) -> list[ContestabilityRequest]:
        """Return all contestability requests."""
        with self._lock:
            return list(self._requests.values())

    def list_all_resolutions(self) -> list[ContestabilityResolution]:
        """Return all contestability resolutions."""
        with self._lock:
            return list(self._resolutions.values())

    def get_reflection_result(self, request_id: str) -> Optional[object]:
        """Return the reflection result for a resolved request, or None."""
        with self._lock:
            return self._reflection_results.get(request_id)
