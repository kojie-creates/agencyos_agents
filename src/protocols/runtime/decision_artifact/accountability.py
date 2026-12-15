"""
Decision Accountability Binding — WQ-295.

Frozen dataclasses binding every governance decision to a clearly defined
accountable human actor. Companion layer to CanonicalDecisionArtifact.

Design authority: WQ-295 architect structural design.
Do not modify CanonicalDecisionArtifact (frozen, WQ-291).
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# AccountabilityLevel
# ---------------------------------------------------------------------------


class AccountabilityLevel(str, Enum):
    """
    Escalation tier for a governance decision.

    Values:
        standard    — routine decisions; decision_owner required, approver optional
        high_impact — blocked/rejected decisions, overrides, rule changes;
                     approver_id is required
    """

    standard = "standard"
    high_impact = "high_impact"


# ---------------------------------------------------------------------------
# AccountabilityBinding
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AccountabilityBinding:
    """
    Human accountability layer bound to a governance decision.

    Produced when a decision is made or when a decision outcome is escalated.
    Links a CanonicalDecisionArtifact to the responsible human actors.

    Fields:
        decision_id:           UUID4 string matching the canonical artifact's
                              decision_id. Caller-supplied.
        decision_owner:        Non-empty actor identity string of the person
                              who owns the outcome of this decision.
        approver_id:           Optional identity string of the human who approved
                              this decision (for high_impact decisions).
                              None for auto-decisions.
        accountability_level: AccountabilityLevel indicating escalation tier.
        binding_notes:         Optional free-text rationale (required when
                              accountability_level is high_impact).
        created_at:            ISO8601 UTC timestamp set at binding creation.
        updated_at:            ISO8601 UTC timestamp of last modification.

    Constraints (per WQ-295):
        - decision_owner must be non-empty
        - approver_id may be None for standard decisions
        - approver_id must be non-None for high_impact decisions
        - Uses existing org/user model — no new identity provider
    """

    decision_id: str
    decision_owner: str
    approver_id: Optional[str]
    accountability_level: AccountabilityLevel
    binding_notes: Optional[str]
    created_at: str
    updated_at: str
    # Human-readable labels resolved at binding creation time. Optional so
    # bindings produced by non-interactive code paths (without a user store
    # lookup) still validate; auditors prefer names but the id fields remain
    # authoritative for forensic tracing.
    decision_owner_name: Optional[str] = None
    approver_name: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.decision_owner:
            raise ValueError("decision_owner must be non-empty")
        if self.accountability_level == AccountabilityLevel.high_impact:
            if self.approver_id is None:
                raise ValueError(
                    "approver_id is required for high_impact accountability_level"
                )

    def to_dict(self) -> dict:
        """Return a JSON-safe dict representation."""
        return {
            "decision_id": self.decision_id,
            "decision_owner": self.decision_owner,
            "decision_owner_name": self.decision_owner_name,
            "approver_id": self.approver_id,
            "approver_name": self.approver_name,
            "accountability_level": self.accountability_level.value,
            "binding_notes": self.binding_notes,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def for_export(self) -> dict:
        """Return an export-ready dict with accountability content hash."""
        d = self.to_dict()
        d["accountability_content_hash"] = compute_accountability_content_hash(
            self.to_dict()
        )
        return d


# ---------------------------------------------------------------------------
# Factory helpers
# ---------------------------------------------------------------------------


def generate_binding(
    decision_id: str,
    decision_owner: str,
    approver_id: Optional[str] = None,
    accountability_level: AccountabilityLevel = AccountabilityLevel.standard,
    binding_notes: Optional[str] = None,
) -> AccountabilityBinding:
    """
    Create an AccountabilityBinding with auto-generated timestamps.

    Args:
        decision_id:           UUID4 string linking to the canonical artifact.
        decision_owner:        Non-empty identity string.
        approver_id:           Optional identity string of approver.
        accountability_level:  AccountabilityLevel tier (default: standard).
        binding_notes:         Optional rationale text.

    Returns:
        AccountabilityBinding with timestamps set to now.

    Raises:
        ValueError: If decision_owner is empty, or if accountability_level
                    is high_impact and approver_id is None.
    """
    now = datetime.now(timezone.utc).isoformat()
    return AccountabilityBinding(
        decision_id=decision_id,
        decision_owner=decision_owner,
        approver_id=approver_id,
        accountability_level=accountability_level,
        binding_notes=binding_notes,
        created_at=now,
        updated_at=now,
    )


# ---------------------------------------------------------------------------
# Content hash (for accountability export integrity)
# ---------------------------------------------------------------------------


def compute_accountability_content_hash(binding_dict: dict) -> str:
    """
    Compute SHA-256 content hash over an AccountabilityBinding dict.

    Used for external verification and audit export integrity.

    Args:
        binding_dict: Dict representation of AccountabilityBinding.

    Returns:
        Lowercase hex SHA-256 digest.
    """
    canonical = json.dumps(binding_dict, sort_keys=True, ensure_ascii=True).encode(
        "utf-8"
    )
    return hashlib.sha256(canonical).hexdigest()


# ---------------------------------------------------------------------------
# build_canonical_accountability_bytes
# ---------------------------------------------------------------------------


def build_canonical_accountability_bytes(
    decision_id: str,
    decision_owner: str,
    approver_id: Optional[str],
    accountability_level: AccountabilityLevel,
    binding_notes: Optional[str],
    created_at: str,
    updated_at: str,
) -> bytes:
    """
    Compute the canonical byte string for AccountabilityBinding.

    Fields terminated by single newline in declaration order.

    Args:
        decision_id:           UUID4 string.
        decision_owner:        Non-empty identity string.
        approver_id:           Optional identity string.
        accountability_level:  AccountabilityLevel value string.
        binding_notes:         Optional free-text.
        created_at:            ISO8601 UTC timestamp.
        updated_at:            ISO8601 UTC timestamp.

    Returns:
        UTF-8 encoded canonical byte string.
    """
    approver_str = approver_id if approver_id else ""
    notes_str = binding_notes if binding_notes else ""
    return (
        f"{decision_id}\n"
        f"{decision_owner}\n"
        f"{approver_str}\n"
        f"{accountability_level.value}\n"
        f"{notes_str}\n"
        f"{created_at}\n"
        f"{updated_at}\n"
    ).encode("utf-8")