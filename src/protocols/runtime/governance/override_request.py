"""
OverrideRequest Schema — WQ-237

Defines the schema for override requests in the governance layer.

Architecture decisions incorporated:
1. Approver authority: OverrideRequest carries AuthorityLegitimacyPacket-compliant
   approver context. No override approval without pre-adjudication per
   authority_legitimacy_contract.md.
2. Expiration enforcement: Apply-time. Override recorded -> at apply-time
   expires_at checked -> if expired, new governance_decision event with
   governance_action: block and supersedes_decision_id referencing expired override.
3. Schema evolution: Uses existing governance_action enum from
   governance_decision_binding_contract.md (WQ-235). No new action types.
   degrade/revoke already exist.
4. Block persistence: Explicit re-establish via new governance_decision event
   with supersedes_decision_id. No auto-clear.

References:
- context/governance/authority_legitimacy_contract.md
- context/governance/governance_decision_binding_contract.md
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional
import uuid


class OverrideStatus(str, Enum):
    """Lifecycle states for an override request."""
    PENDING = "pending"          # Requested, awaiting approval
    APPROVED = "approved"        # Approved, awaiting apply-time check
    EXPIRED = "expired"          # Passed its expires_at without being applied
    APPLIED = "applied"          # Successfully applied at apply-time
    REJECTED = "rejected"        # Explicitly denied by approver
    BLOCKED = "blocked"         # Blocked at apply-time (expired or invalid)


class OverrideClassification(str, Enum):
    """WQ-296: Structured classification for every override request.

    Operators must select one of these categories when submitting or approving
    an override. Classification is stored in the decision artifact and surfaced
    in the audit API for policy review.
    """
    EMERGENCY = "emergency"
    REGULATORY_EXCEPTION = "regulatory_exception"
    MANUAL_CORRECTION = "manual_correction"
    OTHER = "other"


# ---------------------------------------------------------------------------
# Approver context — must be AuthorityLegitimacyPacket-compliant
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ApproverAuthorityContext:
    """
    Frozen approver authority context. Must be pre-adjudicated per
    authority_legitimacy_contract.md before any override approval is granted.

    This is not the full AuthorityLegitimacyPacket — it carries the minimum
    subset needed to audit the approver's authority at the time of approval.
    """
    actor_id: str                          # Approver's unique identifier
    state_id: str                          # State over which override authority is claimed
    authority_basis: str                   # One of: granted, delegated, inherited
    provenance_chain: tuple[str, ...]      # Ordered authority transfer chain
    context_scope: str                     # Domain within which authority is valid
    issued_at: str                         # ISO8601 UTC — when authority was granted
    expires_at: Optional[str]               # ISO8601 UTC — authority expiry
    continuity_rule: str                   # perpetual | session_bound | turn_bound | transition_bound
    revocation_status: str                 # active | revoked | pending_revocation
    supersession_status: str               # current | superseded | pending_supersession

    def to_authority_legitimacy_packet_dict(self) -> dict:
        """
        Reconstruct the minimum AuthorityLegitimacyPacket-compatible dict
        for evaluation against authority_legitimacy_contract.md.
        """
        return {
            "actor_id": self.actor_id,
            "state_id": self.state_id,
            "authority_basis": self.authority_basis,
            "provenance_chain": list(self.provenance_chain),
            "context_scope": self.context_scope,
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
            "continuity_rule": self.continuity_rule,
            "revocation_status": self.revocation_status,
            "supersession_status": self.supersession_status,
        }


# ---------------------------------------------------------------------------
# OverrideRequest
# ---------------------------------------------------------------------------

@dataclass
class OverrideRequest:
    """
    OverrideRequest schema for WQ-237.

    An override is a time-bound, auditable exception that authorizes a
    blocked or degraded workflow to proceed under explicit approver authority.

    Lifecycle:
        PENDING -> APPROVED -> APPLIED
                  -> REJECTED
                  -> EXPIRED  (not applied before expires_at)
                  -> BLOCKED  (expired at apply-time or authority invalidated)
    """

    def __post_init__(self) -> None:
        """Auto-generate override_id if None or empty."""
        if not self.override_id:
            object.__setattr__(self, 'override_id', f"ovr_{uuid.uuid4().hex[:16]}")

    # --- Required fields (no defaults) — must precede all default fields ---

    requesting_actor_id: str                       # Actor requesting the override
    reason: str                                    # Human-readable justification
    target_trace_id: str                           # The causal trace being overridden
    target_workflow_id: str                        # The workflow being overridden
    target_state_id: str                           # The governance state being overridden
    expires_at: str                               # ISO8601 UTC — override is invalid after this
    original_decision_id: str                      # The gdec_... that blocked the workflow

    # --- Optional fields (defaults) — must follow all required fields ---

    # --- Identity ---
    override_id: str = field(default_factory=lambda: f"ovr_{uuid.uuid4().hex[:16]}")

    # --- Linked governance decision ---
    governance_decision_id: Optional[str] = None  # Set on approval

    # --- Request metadata ---
    requested_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    # --- Time bounds ---
    applied_at: Optional[str] = None              # ISO8601 UTC — when override was applied

    # --- SLA timing fields (WQ-254) — all nullable, additive ---
    reviewed_at: Optional[str] = None             # ISO8601 UTC — when first review action occurred
    decided_at: Optional[str] = None              # ISO8601 UTC — when approve/reject decision was made

    # --- WQ-296: Classification & justification ---
    classification: Optional[OverrideClassification] = None  # Required by MVP on approval/apply

    # --- Approver authority ---
    approver_context: Optional[ApproverAuthorityContext] = None

    # --- Status ---
    status: OverrideStatus = OverrideStatus.PENDING

    # --- Block persistence ---
    supersedes_decision_id: Optional[str] = None  # If this override superseded a prior one


# ---------------------------------------------------------------------------
# Schema validation helpers
# ---------------------------------------------------------------------------

def validate_override_request(request: OverrideRequest) -> list[str]:
    """
    Validate an OverrideRequest. Returns list of validation error messages.
    Empty list means valid.
    """
    errors = []

    if not request.override_id or not request.override_id.startswith("ovr_"):
        errors.append("override_id must be non-empty and start with 'ovr_'")

    if not request.requesting_actor_id:
        errors.append("requesting_actor_id is required")

    if not request.reason:
        errors.append("reason is required")

    if not request.target_trace_id:
        errors.append("target_trace_id is required")

    if not request.target_workflow_id:
        errors.append("target_workflow_id is required")

    if not request.target_state_id:
        errors.append("target_state_id is required")

    if not request.expires_at:
        errors.append("expires_at is required")

    # Validate ISO8601 format
    try:
        datetime.fromisoformat(request.expires_at.replace("Z", "+00:00"))
    except ValueError:
        errors.append(f"expires_at must be a valid ISO8601 timestamp: {request.expires_at}")

    if not request.original_decision_id:
        errors.append("original_decision_id is required")

    # Approver context required once status is APPROVED
    if request.status == OverrideStatus.APPROVED:
        if request.approver_context is None:
            errors.append(
                "approver_context is required when status is APPROVED "
                "(authority must be pre-adjudicated per authority_legitimacy_contract.md)"
            )

    return errors


def validate_override_advisory(request: OverrideRequest) -> list[str]:
    """WQ-296: Return non-blocking advisory warnings for weak or incomplete justifications.

    Advisory flags do not block override execution. They are stored alongside the
    override record and surfaced via /api/override/audit for operator review.

    Returns a list of advisory message strings. Empty list means no warnings.
    """
    advisories = []

    if len(request.reason.strip()) < 20:
        advisories.append(
            "ADVISORY: reason is too brief (< 20 characters) — weak justification"
        )

    if request.classification is None and request.status in (
        OverrideStatus.APPROVED, OverrideStatus.APPLIED
    ):
        advisories.append(
            "ADVISORY: classification is missing on approved/applied override"
        )

    return advisories
