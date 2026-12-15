"""
WQ-285 — Post-Execution Enforcement Verification Layer.

Schema for execution outcome records.

WQ-UNI-183: Added consequence ownership fields (consequence_owner, accountable_role, ownership_basis).
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from datetime import datetime, timezone

from src.protocols.runtime.admissibility.role_resolver import validate_role


class VerificationStatus(str, enum.Enum):
    """
    Result of verifying an actual outcome against the expected governance action.

    Values:
        confirmed  — actual_outcome matches expected_action.
        mismatch   — actual_outcome differs from expected_action.
        unknown    — no confirmation signal was available; status could not be determined.
    """

    confirmed = "confirmed"
    mismatch = "mismatch"
    unknown = "unknown"


# ---------------------------------------------------------------------------
# Consequence Ownership Validation — WQ-UNI-183
# ---------------------------------------------------------------------------

_SPECULATIVE_PATTERNS = frozenset({
    "derived from", "inferred", "assumed", "likely",
    "presumed", "probably", "default owner", "fallback", "submitter"
})


def _validate_ownership_fields(
    consequence_owner: str,
    accountable_role: str,
    ownership_basis: str,
) -> None:
    """
    Validate the three ownership fields per WQ-UNI-176/WQ-UNI-183 contract.

    Raises:
        ValueError: If any field is null, empty, unresolvable, or speculative.
    """
    # Gate 1: consequence_owner
    if not consequence_owner or not consequence_owner.strip():
        raise ValueError("consequence_owner is required — cannot be empty")
    if not validate_role(consequence_owner):
        raise ValueError(
            f"consequence_owner '{consequence_owner}' is not a valid role "
            f"in role_descriptions.md"
        )

    # Gate 2: accountable_role
    if not accountable_role or not accountable_role.strip():
        raise ValueError("accountable_role is required — cannot be empty")
    if not validate_role(accountable_role):
        raise ValueError(
            f"accountable_role '{accountable_role}' is not a valid role "
            f"in role_descriptions.md"
        )

    # Gate 3: ownership_basis (non-speculative check)
    if not ownership_basis or not ownership_basis.strip():
        raise ValueError("ownership_basis is required — cannot be empty")
    basis_lower = ownership_basis.lower()
    for pattern in _SPECULATIVE_PATTERNS:
        if pattern in basis_lower:
            raise ValueError(
                f"ownership_basis contains speculative language: '{pattern}'"
            )


@dataclass(frozen=True)
class ExecutionOutcomeRecord:
    """
    Immutable record of an execution outcome verification.

    Created by VerificationCollector.verify() when a downstream confirmation
    signal is received (or cannot be received).  Stored in OutcomeStore for
    downstream consumers (WQ-286, WQ-289).

    Fields:
        outcome_id:           UUID4 string assigned at record creation.
        decision_id:          Identifier of the governance decision this
                              outcome is verifying (e.g. "gdec_1_1").
        expected_action:      The governance action that was decided
                              (e.g. "allow", "deny", "rollback").
        actual_outcome:       What the downstream system actually did
                              (e.g. "allowed", "blocked", "not_applied").
                              May be any string including the empty string
                              when no signal was available.
        verification_status:  One of ``VerificationStatus``.  Never None.
        received_at:          ISO8601 UTC timestamp when the confirmation
                              signal was received (or now() if unknown).
        source:               Identifier of the downstream system or adapter
                              that sent the confirmation signal
                              (e.g. "enforcement-adapter", "external-api").
                              Empty string when status is ``unknown``.
        consequence_owner:    NEW (WQ-UNI-183) — role owning downstream consequences.
        accountable_role:     NEW (WQ-UNI-183) — role with policy authority.
        ownership_basis:      NEW (WQ-UNI-183) — non-speculative grounding string.
    """

    outcome_id: str
    decision_id: str
    expected_action: str
    actual_outcome: str
    verification_status: VerificationStatus
    received_at: str
    source: str
    consequence_owner: str     # NEW (WQ-UNI-183)
    accountable_role: str      # NEW (WQ-UNI-183)
    ownership_basis: str       # NEW (WQ-UNI-183)

    def __post_init__(self) -> None:
        """Validate ownership fields per WQ-UNI-176/WQ-UNI-183 contract."""
        _validate_ownership_fields(
            self.consequence_owner,
            self.accountable_role,
            self.ownership_basis
        )

    def to_dict(self) -> dict:
        """
        Return a JSON-safe plain dict representation.

        Converts ``VerificationStatus`` enum to its string value so the result
        survives ``json.dumps`` without a custom encoder.

        Returns:
            dict with keys matching field names; nested types are plain Python
            primitives (str, int, list, dict).
        """
        return {
            "outcome_id": self.outcome_id,
            "decision_id": self.decision_id,
            "expected_action": self.expected_action,
            "actual_outcome": self.actual_outcome,
            "verification_status": self.verification_status.value,
            "received_at": self.received_at,
            "source": self.source,
            "consequence_owner": self.consequence_owner,
            "accountable_role": self.accountable_role,
            "ownership_basis": self.ownership_basis,
        }