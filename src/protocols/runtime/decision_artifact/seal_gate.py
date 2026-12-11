"""Reasoning-seal enforcement for high-risk decisions (WQ-SEC-016).

The coarse reasoning seal (rule_set + trace_hash + decision) is invariant on
every CanonicalDecisionArtifact. The granular per-rule evaluation chain
(``evaluation_chain_tip``, WQ-319) is optional — legitimately None for
non-gated decisions. This gate refuses the pairing of a HIGH-RISK trust
receipt with an artifact whose granular chain is unsealed, so "why this
evidence outweighed that" is always retrievable for decisions that block,
deny, or escalate against people in production.

High-risk predicate (architect design, Kojie-approved incl. escalate):
    mode == "gate"  AND  boundary_state in {block, deny, escalate}
    AND production_event is True

Simulated, observe-mode, and warn-mode receipts are exempt — they carry no
enforcement claims (WQ-UNI-3312 mode entitlements).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.protocols.runtime.decision_artifact.trust_receipt import BoundaryState, TrustReceipt

if TYPE_CHECKING:  # pragma: no cover
    from src.protocols.runtime.decision_artifact.schema import CanonicalDecisionArtifact


HIGH_RISK_BOUNDARY_STATES = frozenset(
    {BoundaryState.block, BoundaryState.deny, BoundaryState.escalate}
)


class ReasoningSealError(ValueError):
    """Raised when a high-risk decision attempts to seal without its
    granular evaluation chain. Fail-loud: the decision does not seal."""


def is_high_risk(receipt: TrustReceipt) -> bool:
    """True when the receipt records a gate-mode, production decision with
    a consequential boundary state (block / deny / escalate)."""
    return (
        receipt.mode == "gate"
        and receipt.boundary_state in HIGH_RISK_BOUNDARY_STATES
        and receipt.production_event
    )


def enforce_reasoning_seal(
    artifact: "CanonicalDecisionArtifact",
    receipt: TrustReceipt,
) -> None:
    """Refuse a high-risk pairing whose granular reasoning chain is unsealed.

    Raises ReasoningSealError when ``is_high_risk(receipt)`` and the
    artifact carries no ``evaluation_chain_tip``. Returns None otherwise —
    no behavior change for low-risk, simulated, observe, or warn receipts.
    """
    if is_high_risk(receipt) and artifact.evaluation_chain_tip is None:
        raise ReasoningSealError(
            f"high-risk decision {receipt.decision_id} "
            f"(mode={receipt.mode}, boundary={receipt.boundary_state.value}) "
            "cannot seal without a populated evaluation_chain_tip — the "
            "granular evaluation chain must be captured before consequence "
            "executes (WQ-SEC-016)"
        )
