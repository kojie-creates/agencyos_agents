"""
Framework Mapping Validation Schema — WQ-304.

Frozen dataclasses for human-reviewed, version-tracked validation of
framework-to-policy-to-rule mappings.

Design constraints:
    - All dataclasses are frozen (immutable after construction).
    - All types have to_dict() returning a plain dict safe for JSON serialisation.
    - No I/O in this module.
    - interpreted_by must always be explicitly provided by a human caller;
      no field is ever auto-populated.
    - Validation states follow a one-way forward lifecycle:
      DRAFT -> REVIEWED -> APPROVED.
    - previous_validation_id chains version history for the same
      (framework, policy_id, rule_id, control_id) tuple.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Validation State
# ---------------------------------------------------------------------------


class FrameworkMappingValidationState(str, Enum):
    """
    Lifecycle state for a framework mapping validation record.

    States (forward-only, no backward transitions):
      DRAFT     — Initial entry; human has begun review but not completed it.
      REVIEWED  — Human has reviewed and confirmed the mapping is correct.
      APPROVED  — Authorized human has approved the mapping as official.

    Constraints:
      - DRAFT -> REVIEWED -> APPROVED (one-way, no back-tracking)
      - No state permits auto-interpretation — every transition is human-driven
    """

    DRAFT = "DRAFT"
    REVIEWED = "REVIEWED"
    APPROVED = "APPROVED"


_LEGAL_TRANSITIONS: dict[FrameworkMappingValidationState, set[FrameworkMappingValidationState]] = {
    FrameworkMappingValidationState.DRAFT: {FrameworkMappingValidationState.REVIEWED},
    FrameworkMappingValidationState.REVIEWED: {FrameworkMappingValidationState.APPROVED},
    FrameworkMappingValidationState.APPROVED: set(),  # terminal
}


class FrameworkMappingTransitionError(Exception):
    """Raised when a validation state transition is not permitted."""


def validate_mapping_transition(
    from_state: FrameworkMappingValidationState,
    to_state: FrameworkMappingValidationState,
) -> None:
    """
    Raise FrameworkMappingTransitionError if the transition is illegal.

    Transitions must always be driven by a human caller; this function
    enforces the one-way DRAFT -> REVIEWED -> APPROVED lifecycle.
    """
    allowed = _LEGAL_TRANSITIONS.get(from_state, set())
    if to_state not in allowed:
        raise FrameworkMappingTransitionError(
            f"Illegal framework mapping transition: {from_state.value} -> {to_state.value}. "
            f"Allowed from {from_state.value}: "
            f"{[s.value for s in allowed] if allowed else 'none'}"
        )


# ---------------------------------------------------------------------------
# FrameworkMappingValidationRecord
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FrameworkMappingValidationRecord:
    """
    WQ-304 — Human-reviewed validation record for a single framework control mapping.

    Each record represents one human's review of whether a given (framework,
    control_id) correctly maps to a given (policy_id, rule_id) pair.
    Multiple records can exist for the same logical mapping — they form a
    version chain via previous_validation_id.

    Fields:
        validation_id:          UUID4 string, unique per record. Caller-generated.
        framework:               Framework identifier (e.g. "EU-AI-ACT", "NIST-AI-RMF").
        policy_id:               Policy identifier (e.g. "POL-001").
        rule_id:                 Governance rule identifier (e.g. "GOV-R001").
        control_id:              Framework-specific control identifier
                                 (e.g. "EU-AIA-ART-9", "NIST-AI-RMF-3.1").
        state:                   Current FrameworkMappingValidationState.
        version:                 Semver string for this validation record
                                 (independent of rule/policy versions).
        previous_validation_id:  UUID4 of the prior record for the same
                                 (framework, policy_id, rule_id, control_id)
                                 tuple, or None if this is the first.
        interpreted_by:          actor_id of the human who performed this review.
                                 Must never be empty — auto-fill is prohibited.
        interpreted_at:          ISO8601 UTC timestamp of this review.
        notes:                   Free-text human commentary on the mapping.
        reviewed_by:             actor_id of the human who moved state to REVIEWED
                                 (None until REVIEWED state is set).
        approved_by:             actor_id of the human who approved this mapping
                                 (None until APPROVED state is set).
    """

    validation_id: str
    framework: str
    policy_id: str
    rule_id: str
    control_id: str
    state: FrameworkMappingValidationState
    version: str
    previous_validation_id: Optional[str]
    interpreted_by: str
    interpreted_at: str
    notes: Optional[str]
    reviewed_by: Optional[str] = None
    approved_by: Optional[str] = None

    def to_dict(self) -> dict:
        """Return a plain dict safe for JSON serialisation."""
        return {
            "validation_id": self.validation_id,
            "framework": self.framework,
            "policy_id": self.policy_id,
            "rule_id": self.rule_id,
            "control_id": self.control_id,
            "state": self.state.value,
            "version": self.version,
            "previous_validation_id": self.previous_validation_id,
            "interpreted_by": self.interpreted_by,
            "interpreted_at": self.interpreted_at,
            "notes": self.notes,
            "reviewed_by": self.reviewed_by,
            "approved_by": self.approved_by,
        }


# ---------------------------------------------------------------------------
# Factory helpers
# ---------------------------------------------------------------------------


def new_validation_id() -> str:
    """Generate a new UUID4 string for a validation record."""
    return str(uuid.uuid4())


def now_iso() -> str:
    """Return current UTC timestamp in ISO8601 format."""
    return datetime.now(timezone.utc).isoformat()
