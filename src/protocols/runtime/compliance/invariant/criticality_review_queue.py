"""
Criticality Review Queue — WQ-UNI-186
======================================
Governed artifact — do not modify without architectural review.

Implements an advisory review queue for criticality tier re-evaluation.
When exception_analytics detects repeat violations or exhausted escalation,
a review request is created. An Architect then decides whether to escalate
the control's tier (e.g., T2 → T1).

Architecture:
  - CriticalityReviewRequest  — frozen request for tier re-evaluation
  - TierChangeRecord         — frozen decision record with audit trail
  - CriticalityReviewQueue   — in-memory queue with decision recording

Design constraints:
  - Advisory only — no automatic re-tiering
  - Escalate only — no downgrades (T2→T1 allowed, T1→T2 forbidden)
  - Audit trail — every decision written to runtime_state/criticality_reviews/
  - Deduplication — one pending request per control_id
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional

from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    CriticalityTier,
    BypassQuestion,
    UCL_CRITICALITY_REGISTRY,
    validate_control_id_or_raise,
)
from src.protocols.runtime.compliance.invariant.exception_registry import (
    ExceptionEscalationState,
)
from src.protocols.runtime.compliance.invariant.concurrent_registry_error import (
    ConcurrentRegistryMutationError,
)
from src.protocols.runtime.admissibility.role_resolver import validate_role


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class ReviewRequestError(ValueError):
    """Raised when a review request cannot be created (e.g., duplicate)."""


class InvalidTierChangeError(ValueError):
    """Raised when an invalid tier change is attempted (e.g., downgrade)."""


class InvalidBasisError(ValueError):
    """Raised when bypass question basis is missing or invalid."""


class UnknownControlError(ValueError):
    """Raised when control_id is not in the UCL criticality registry."""


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class ReviewRequestStatus(str, Enum):
    PENDING = "pending"
    DECIDED = "decided"


# ---------------------------------------------------------------------------
# CriticalityReviewRequest
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CriticalityReviewRequest:
    """
    Frozen request for criticality tier re-evaluation.

    Created by exception_analytics when a pattern is detected.
    Reviewed and decided by Architect.
    """
    request_id: str
    control_id: str
    current_tier: CriticalityTier
    trigger_pattern: str  # PatternFlag name (e.g., "REPEAT_VIOLATION", "EXHAUSTED")
    exception_count: int
    escalation_state: ExceptionEscalationState
    requested_at: str  # ISO8601
    status: ReviewRequestStatus


# ---------------------------------------------------------------------------
# TierChangeRecord
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TierChangeRecord:
    """
    Frozen decision record for a tier change.

    Written to runtime_state/criticality_reviews/ as JSON.
    Serves as audit trail for criticality re-evaluation.
    """
    record_id: str
    request_id: str
    control_id: str
    old_tier: CriticalityTier
    new_tier: CriticalityTier
    basis: tuple  # tuple[str] — bypass question names (e.g., ["Q3"])
    derivation: str
    consequence_owner: str
    accountable_role: str
    ownership_basis: str
    authorized_by: str
    decided_at: str  # ISO8601

    def __post_init__(self) -> None:
        """Validate tier change and ownership fields."""
        # Gate 1: Tier change must be escalation (no downgrades)
        _validate_tier_escalation(self.old_tier, self.new_tier)

        # Gate 2: Basis must be non-empty
        if not self.basis or len(self.basis) == 0:
            raise InvalidBasisError(
                "Tier change basis must include at least one bypass question (Q1, Q2, or Q3)."
            )

        # Gate 3: Validate consequence_owner role
        if not validate_role(self.consequence_owner):
            raise ValueError(
                f"consequence_owner '{self.consequence_owner}' is not a valid role "
                f"in role_descriptions.md"
            )

        # Gate 4: Validate accountable_role
        if not validate_role(self.accountable_role):
            raise ValueError(
                f"accountable_role '{self.accountable_role}' is not a valid role "
                f"in role_descriptions.md"
            )


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

_TIER_ORDER = {
    CriticalityTier.T3: 0,
    CriticalityTier.T2: 1,
    CriticalityTier.T1: 2,
}


def _validate_tier_escalation(old_tier: CriticalityTier, new_tier: CriticalityTier) -> None:
    """
    Validate that tier change is an escalation (no downgrades).

    Allowed: T3→T2, T3→T1, T2→T1
    Forbidden: T2→T3, T1→T2, T1→T3, T1→T1, T2→T2, T3→T3
    """
    old_order = _TIER_ORDER.get(old_tier, -1)
    new_order = _TIER_ORDER.get(new_tier, -1)

    if new_order <= old_order:
        raise InvalidTierChangeError(
            f"Invalid tier change: {old_tier.value} → {new_tier.value}. "
            f"Only escalation is allowed (T3→T2, T3→T1, T2→T1). "
            f"Downgrades and no-ops are forbidden."
        )


def _validate_basis(basis: tuple[str, ...]) -> None:
    """Validate that all basis items are valid bypass questions."""
    valid_questions = {q.value for q in BypassQuestion}
    for item in basis:
        if item not in valid_questions:
            raise InvalidBasisError(
                f"Invalid bypass question in basis: '{item}'. "
                f"Must be one of: {sorted(valid_questions)}"
            )


# ---------------------------------------------------------------------------
# CriticalityReviewQueue
# ---------------------------------------------------------------------------

class CriticalityReviewQueue:
    """
    In-memory queue for criticality review requests with decision recording.

    Thread-safe: all mutations and reads are protected by a Lock.

    Queue behavior:
      - Deduplication: one pending request per control_id
      - Requests persist after decision (audit trail)
      - Decisions written to runtime_state/criticality_reviews/
    """

    def __init__(self) -> None:
        self._requests: list[CriticalityReviewRequest] = []
        self._decisions: dict[str, TierChangeRecord] = {}  # request_id → record
        self._lock: threading.Lock = threading.Lock()
        self._version: int = 1  # WQ-UNI-195: OCC version counter for queue mutations
        self._audit_dir: Path = Path(__file__).resolve().parents[3] / "runtime_state" / "criticality_reviews"
        self._ensure_audit_dir()

    def _ensure_audit_dir(self) -> None:
        """Create audit directory if it doesn't exist."""
        self._audit_dir.mkdir(parents=True, exist_ok=True)

    def add_request(
        self,
        control_id: str,
        trigger_pattern: str,
        exception_count: int,
        escalation_state: ExceptionEscalationState,
        expected_version: int | None = None,  # WQ-UNI-195: OCC version check
    ) -> CriticalityReviewRequest:
        """
        Add a review request for a control.

        Parameters
        ----------
        control_id:
            UCL control identifier (must be in registry).
        trigger_pattern:
            PatternFlag name that triggered the request.
        exception_count:
            Number of exceptions that triggered the pattern.
        escalation_state:
            Current escalation state for the control.

        Returns
        -------
        CriticalityReviewRequest
            The created request (or existing pending request if duplicate).

        Raises
        ------
        UnknownControlError
            If control_id is not in the registry.
        ReviewRequestError
            If a pending request already exists for this control_id.
        """
        # Gate 1: Validate control exists
        try:
            validate_control_id_or_raise(control_id)
        except ValueError as exc:
            raise UnknownControlError(
                f"Control '{control_id}' is not in the UCL criticality registry. "
                f"Cannot create review request for unknown control."
            ) from exc

        # Gate 2: Get current tier (raises KeyError if control not in registry)
        from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import get_tier
        try:
            current_tier = get_tier(control_id)
        except KeyError:
            raise UnknownControlError(
                f"Control '{control_id}' is not in the UCL criticality registry. "
                f"Cannot create review request for unknown control."
            )

        import threading  # noqa: PLC0415 — avoid circular import at module level
        with self._lock:
            # WQ-UNI-195: OCC version check
            if expected_version is not None and self._version != expected_version:
                raise ConcurrentRegistryMutationError(
                    registry="ucl_criticality_registry",
                    entry_id=control_id,
                    expected_version=expected_version,
                    current_version=self._version,
                    operation="ADD_REVIEW_REQUEST",
                )

            # Gate 3: Check for existing pending request (deduplication)
            for req in self._requests:
                if req.control_id == control_id and req.status == ReviewRequestStatus.PENDING:
                    raise ReviewRequestError(
                        f"Pending review request already exists for control '{control_id}' "
                        f"(request_id={req.request_id}). Duplicate requests are not allowed."
                    )

            # Create new request
            request_id = os.urandom(16).hex()
            requested_at = datetime.now(tz=timezone.utc).isoformat()

            request = CriticalityReviewRequest(
                request_id=request_id,
                control_id=control_id,
                current_tier=current_tier,
                trigger_pattern=trigger_pattern,
                exception_count=exception_count,
                escalation_state=escalation_state,
                requested_at=requested_at,
                status=ReviewRequestStatus.PENDING,
            )

            self._requests.append(request)
            self._version += 1  # WQ-UNI-195: increment version on mutation
            return request

    def get_pending_requests(self) -> tuple:
        """
        Return all pending review requests.

        Returns
        -------
        tuple[CriticalityReviewRequest]
            All requests with status=PENDING.
        """
        with self._lock:
            return tuple(
                req for req in self._requests
                if req.status == ReviewRequestStatus.PENDING
            )

    def get_request(self, request_id: str) -> Optional[CriticalityReviewRequest]:
        """
        Return a specific request by ID.

        Returns
        -------
        CriticalityReviewRequest | None
            The request if found, None otherwise.
        """
        with self._lock:
            for req in self._requests:
                if req.request_id == request_id:
                    return req
            return None

    def get_all_requests(self) -> tuple:
        """
        Return all review requests (pending and decided).

        Returns
        -------
        tuple[CriticalityReviewRequest]
            All requests.
        """
        with self._lock:
            return tuple(self._requests)

    def record_decision(
        self,
        request_id: str,
        new_tier: CriticalityTier,
        basis: tuple[str, ...],
        derivation: str,
        consequence_owner: str,
        accountable_role: str,
        ownership_basis: str,
        authorized_by: str,
    ) -> TierChangeRecord:
        """
        Record an Architect decision for a review request.

        Parameters
        ----------
        request_id:
            ID of the request being decided.
        new_tier:
            The new tier for the control (must be escalation).
        basis:
            Tuple of bypass question names (Q1, Q2, Q3) that justify the change.
        derivation:
            Causal chain narrative explaining why the tier change is warranted.
        consequence_owner:
            Role owning downstream consequences (WQ-UNI-176).
        accountable_role:
            Role with policy authority (WQ-UNI-176).
        ownership_basis:
            Non-speculative grounding string (WQ-UNI-176).
        authorized_by:
            Architect role identifier.

        Returns
        -------
        TierChangeRecord
            The frozen decision record.

        Raises
        ------
        ValueError
            If request_id not found, or validation fails.
        InvalidTierChangeError
            If tier change is not an escalation.
        InvalidBasisError
            If basis is empty or invalid.
        """
        with self._lock:
            # Gate 1: Find request
            request = None
            for req in self._requests:
                if req.request_id == request_id:
                    request = req
                    break

            if request is None:
                raise ValueError(
                    f"Review request '{request_id}' not found. "
                    f"Cannot record decision for non-existent request."
                )

            # Gate 2: Validate basis
            _validate_basis(basis)

            # Gate 3: Create decision record
            record_id = os.urandom(16).hex()
            decided_at = datetime.now(tz=timezone.utc).isoformat()

            record = TierChangeRecord(
                record_id=record_id,
                request_id=request_id,
                control_id=request.control_id,
                old_tier=request.current_tier,
                new_tier=new_tier,
                basis=basis,
                derivation=derivation,
                consequence_owner=consequence_owner,
                accountable_role=accountable_role,
                ownership_basis=ownership_basis,
                authorized_by=authorized_by,
                decided_at=decided_at,
            )

            # Gate 4: Update request status
            for i, req in enumerate(self._requests):
                if req.request_id == request_id:
                    # Update status to DECIDED (frozen, so replace)
                    self._requests[i] = CriticalityReviewRequest(
                        request_id=req.request_id,
                        control_id=req.control_id,
                        current_tier=req.current_tier,
                        trigger_pattern=req.trigger_pattern,
                        exception_count=req.exception_count,
                        escalation_state=req.escalation_state,
                        requested_at=req.requested_at,
                        status=ReviewRequestStatus.DECIDED,
                    )
                    break

            # Gate 5: Store decision
            self._decisions[request_id] = record

            # Gate 6: Write audit trail to file
            self._write_audit_trail(record)

            return record

    def _write_audit_trail(self, record: TierChangeRecord) -> None:
        """
        Write decision record to runtime_state/criticality_reviews/.

        File format: {control_id}-{decided_at}.json
        """
        # Sanitize control_id and decided_at for filename
        safe_control = record.control_id.replace("/", "-")
        safe_time = record.decided_at.replace(":", "-").replace("+", "-")
        filename = f"{safe_control}-{safe_time}.json"
        filepath = self._audit_dir / filename

        # Convert to dict for JSON serialization
        record_dict = asdict(record)
        # Convert enums to their values
        record_dict["old_tier"] = record.old_tier.value
        record_dict["new_tier"] = record.new_tier.value
        record_dict["basis"] = list(record.basis)

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(record_dict, f, indent=2)

    def get_decision(self, request_id: str) -> Optional[TierChangeRecord]:
        """
        Return a decision by request ID.

        Returns
        -------
        TierChangeRecord | None
            The decision if found, None otherwise.
        """
        with self._lock:
            return self._decisions.get(request_id)

    def get_all_decisions(self) -> tuple:
        """
        Return all decision records.

        Returns
        -------
        tuple[TierChangeRecord]
            All decisions.
        """
        with self._lock:
            return tuple(self._decisions.values())


# ---------------------------------------------------------------------------
# Global instance (singleton for use across modules)
# ---------------------------------------------------------------------------

REVIEW_QUEUE: CriticalityReviewQueue = CriticalityReviewQueue()
