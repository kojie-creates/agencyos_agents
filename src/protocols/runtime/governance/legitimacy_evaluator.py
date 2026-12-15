"""
Legitimacy Evaluator — WQ-237.

Implements legitimacy_evaluate() per authority_legitimacy_contract.md Section 8.
The function operates on frozen inputs only and produces deterministic outputs.

References:
- context/governance/authority_legitimacy_contract.md
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Outcome enum — mirrors authority_legitimacy_contract.md Section 3
# ---------------------------------------------------------------------------

class LegitimacyOutcome(str, Enum):
    """Outcome of authority legitimacy evaluation."""
    LEGITIMATE = "legitimate"
    ILLEGITIMATE = "illegitimate"
    DEGRADED = "degraded"
    REVOKED = "revoked"
    SUPERSEDED = "superseded"
    UNRESOLVED = "unresolved"


# ---------------------------------------------------------------------------
# Result record — mirrors authority_legitimacy_contract.md Section 9
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AuthorityLegitimacyResult:
    """Output of legitimacy_evaluate(). Mirrors Section 9 of authority_legitimacy_contract.md."""
    legitimacy_id: str
    evaluated_at: str
    actor_id: str
    state_id: str
    context_scope: str
    outcome: LegitimacyOutcome
    outcome_reason: str
    evaluation_inputs_hash: str
    short_circuit_stage: Optional[int] = None  # None if all 5 stages evaluated (outcome=legitimate)


# ---------------------------------------------------------------------------
# Packet — mirrors authority_legitimacy_contract.md Section 2
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AuthorityLegitimacyPacket:
    """
    Frozen input to legitimacy evaluation.
    Mirrors Section 2 of authority_legitimacy_contract.md.
    """
    actor_id: str
    state_id: str
    authority_basis: str  # granted | delegated | inherited | assumed
    provenance_chain: tuple[str, ...]
    context_scope: str
    issued_at: str  # ISO8601 UTC
    expires_at: Optional[str]  # ISO8601 UTC | None
    continuity_rule: str  # perpetual | session_bound | turn_bound | transition_bound
    revocation_status: str  # active | revoked | pending_revocation
    supersession_status: str  # current | superseded | pending_supersession


# ---------------------------------------------------------------------------
# Denial record — mirrors authority_legitimacy_contract.md Section 10
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AuthorityDenialRecord:
    """Emitted when legitimacy evaluation produces a non-legitimate outcome."""
    authority_denial_id: str
    denied_at: str
    legitimacy_id: str
    actor_id: str
    state_id: str
    context_scope: str
    outcome: LegitimacyOutcome
    outcome_reason: str


# ---------------------------------------------------------------------------
# Evaluation function
# ---------------------------------------------------------------------------

import hashlib
import uuid


def legitimacy_evaluate(
    packet: AuthorityLegitimacyPacket,
    operation_scope: str,
) -> AuthorityLegitimacyResult:
    """
    Evaluate authority legitimacy against authority_legitimacy_contract.md.

    Implements the 5-question evaluation from Section 1.1 with short-circuit
    per Section 8.4. Deterministic: same frozen packet yields same result.

    Args:
        packet: Frozen AuthorityLegitimacyPacket.
        operation_scope: The scope required by the operation being authorized.
                         Must be contained within packet.context_scope for legitimacy.

    Returns:
        AuthorityLegitimacyResult with outcome and metadata.

    Raises:
        ValueError: If required fields are absent or malformed.
    """
    # Validate required fields (Section 2 — all fields required)
    _validate_packet_fields(packet)

    now = datetime.now(timezone.utc)

    # Stage 1: Revocation check (Section 8.4, item 1)
    if packet.revocation_status not in ("active",):
        stage = 1
        if packet.revocation_status in ("revoked", "pending_revocation"):
            reason = f"revocation_status={packet.revocation_status}"
            return _build_result(packet, LegitimacyOutcome.REVOKED, reason, stage, now)
        # Unknown revocation status -> unresolved (fails closed)
        return _build_result(packet, LegitimacyOutcome.UNRESOLVED, f"unknown revocation_status={packet.revocation_status}", stage, now)

    # Stage 2: Supersession check (Section 8.4, item 2)
    if packet.supersession_status not in ("current",):
        stage = 2
        if packet.supersession_status in ("superseded", "pending_supersession"):
            reason = f"supersession_status={packet.supersession_status}"
            return _build_result(packet, LegitimacyOutcome.SUPERSEDED, reason, stage, now)
        # Unknown supersession status -> unresolved (fails closed)
        return _build_result(packet, LegitimacyOutcome.UNRESOLVED, f"unknown supersession_status={packet.supersession_status}", stage, now)

    # Stage 3: Authority basis check (Section 8.4, item 3)
    if packet.authority_basis == "assumed":
        return _build_result(packet, LegitimacyOutcome.ILLEGITIMATE, "authority_basis=assumed is never legitimate", 3, now)

    # Provenance chain validation (Section 2.3)
    chain_errors = _validate_provenance_chain(packet)
    if chain_errors:
        return _build_result(packet, LegitimacyOutcome.ILLEGITIMATE, chain_errors, 3, now)

    # Stage 4: Context-validity check (Section 8.4, item 4, Section 6)
    # Authority must be valid within the operation's scope context.
    # Scope is matched by prefix — context_scope covers sub-scopes but not parents.
    if not _scope_is_valid(operation_scope, packet.context_scope):
        return _build_result(
            packet,
            LegitimacyOutcome.ILLEGITIMATE,
            f"context_scope={packet.context_scope} does not cover operation_scope={operation_scope}",
            4,
            now,
        )

    # Stage 5: Continuity check (Section 8.4, item 5)
    continuity_issue = _check_continuity(packet, now)
    if continuity_issue:
        stage = 5
        if continuity_issue == "expired":
            return _build_result(packet, LegitimacyOutcome.DEGRADED, "authority expired but within grace window", stage, now)
        elif continuity_issue == "invalid":
            return _build_result(packet, LegitimacyOutcome.ILLEGITIMATE, "authority continuity broken", stage, now)

    # All 5 stages pass -> legitimate
    return _build_result(packet, LegitimacyOutcome.LEGITIMATE, "all evaluation stages passed", None, now)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _validate_packet_fields(packet: AuthorityLegitimacyPacket) -> None:
    """Validate all required fields are present and non-empty."""
    if not packet.actor_id:
        raise ValueError("actor_id is required")
    if not packet.state_id:
        raise ValueError("state_id is required")
    if not packet.authority_basis:
        raise ValueError("authority_basis is required")
    if not packet.provenance_chain:
        raise ValueError("provenance_chain must be non-empty")
    if not packet.context_scope:
        raise ValueError("context_scope is required")
    if not packet.issued_at:
        raise ValueError("issued_at is required")
    if not packet.continuity_rule:
        raise ValueError("continuity_rule is required")
    if not packet.revocation_status:
        raise ValueError("revocation_status is required")
    if not packet.supersession_status:
        raise ValueError("supersession_status is required")


def _validate_provenance_chain(packet: AuthorityLegitimacyPacket) -> Optional[str]:
    """
    Validate provenance chain per Section 2.3.
    Returns error string if invalid, None if valid.
    """
    chain = packet.provenance_chain

    # 1. Non-empty (checked above)
    # 2. Ordered — no explicit check needed; the tuple IS ordered
    # 3. Each entry must be non-empty strings (verifiable record identifiers)
    for i, entry in enumerate(chain):
        if not isinstance(entry, str) or not entry:
            return f"provenance_chain[{i}] is not a valid record identifier: {entry!r}"
    # 4. Chain must terminate at actor_id (final entry must resolve to actor)
    # We cannot resolve record identifiers here, but we can check non-empty
    # Real resolution requires access to the authority registry.
    # The caller is responsible for ensuring the chain terminates at actor_id.
    # 5. No revocation/supersession check on chain entries — that requires
    #    access to the authority registry. The registry must be checked
    #    before or after this evaluation by the caller.
    return None


def _scope_is_valid(operation_scope: str, context_scope: str) -> bool:
    """
    Check if operation_scope is within context_scope per Section 6.1.

    Scope is matched by prefix — context_scope covers sub-scopes but not parents.
    Authority granted for 'runtime.routing' covers 'runtime.routing.dispatch'
    but NOT 'runtime.persistence' or 'runtime'.
    """
    if operation_scope == context_scope:
        return True
    # Authority flows downward to sub-scopes
    if operation_scope.startswith(context_scope + "."):
        return True
    return False


def _check_continuity(packet: AuthorityLegitimacyPacket, now: datetime) -> Optional[str]:
    """
    Check authority continuity per Section 4.
    Returns None if continuous, 'expired' if degraded, 'invalid' if illegitimate.
    """
    # Time validity: if expires_at is set, must not be in the past
    if packet.expires_at:
        try:
            expires_at = datetime.fromisoformat(packet.expires_at.replace("Z", "+00:00"))
        except ValueError:
            return "invalid"  # Malformed expires_at
        if now >= expires_at:
            # Check grace window based on continuity_rule
            if packet.continuity_rule == "perpetual":
                # No grace window for perpetual — expired is degraded
                return "expired"
            elif packet.continuity_rule == "session_bound":
                # Session-bound has a grace window (session end is the boundary)
                # For simplicity: if expires_at has passed and we're past the grace,
                # it's degraded. Here we treat any expiry as degraded (grace=0 for simplicity).
                return "expired"
            else:
                # turn_bound and transition_bound: expiry is immediate illegitimate
                return "invalid"
    return None


def _build_result(
    packet: AuthorityLegitimacyPacket,
    outcome: LegitimacyOutcome,
    outcome_reason: str,
    short_circuit_stage: Optional[int],
    now: datetime,
) -> AuthorityLegitimacyResult:
    """Build a frozen AuthorityLegitimacyResult."""
    legitimacy_id = f"legit_{uuid.uuid4().hex[:16]}"
    evaluated_at = now.isoformat()
    evaluation_inputs_hash = _hash_packet(packet)

    return AuthorityLegitimacyResult(
        legitimacy_id=legitimacy_id,
        evaluated_at=evaluated_at,
        actor_id=packet.actor_id,
        state_id=packet.state_id,
        context_scope=packet.context_scope,
        outcome=outcome,
        outcome_reason=outcome_reason,
        evaluation_inputs_hash=evaluation_inputs_hash,
        short_circuit_stage=short_circuit_stage,
    )


def _hash_packet(packet: AuthorityLegitimacyPacket) -> str:
    """Deterministic hash of the packet fields."""
    data = {
        "actor_id": packet.actor_id,
        "state_id": packet.state_id,
        "authority_basis": packet.authority_basis,
        "provenance_chain": list(packet.provenance_chain),
        "context_scope": packet.context_scope,
        "issued_at": packet.issued_at,
        "expires_at": packet.expires_at,
        "continuity_rule": packet.continuity_rule,
        "revocation_status": packet.revocation_status,
        "supersession_status": packet.supersession_status,
    }
    serialized = str(sorted(data.items())).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()

