"""Evidence sync decision logic by priority tier — WQ-UNI-3329.

Evaluates evidence signals and returns structured push/pull/hold decisions.
High-risk and regulatory-attention evidence pushes immediately.
Routine evidence batches or stays pull-available.
Permanent failure and degraded states are never treated as normal backlog.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# Decision output
# ---------------------------------------------------------------------------


class SyncDecisionAction(str, Enum):
    """Outcome of the sync decision evaluation."""

    push_immediate = "push_immediate"
    batch_scheduled = "batch_scheduled"
    pull_available = "pull_available"
    hold_due_to_degraded_state = "hold_due_to_degraded_state"
    retry_later = "retry_later"


class PriorityTier(str, Enum):
    """Computed priority tier for sync scheduling."""

    high_risk = "high_risk"
    normal = "normal"
    background = "background"


# ---------------------------------------------------------------------------
# Input signals
# ---------------------------------------------------------------------------


@dataclass
class SyncDecisionInput:
    """Normalised input for sync decision evaluation.

    Every field optional — module treats None as unknown/present.
    Caller extracts from evidence envelope + system state.
    """

    # Evidence metadata
    evidence_id: str = ""
    evidence_type: str | None = None
    evidence_origin: str | None = None
    layer_id: str | None = None
    sync_status: str | None = None

    # Risk & regulatory
    regulatory_attention: bool | None = None
    risk_priority: int | None = None  # From layer_payload or external mapping

    # Advisory states (from Regulatory Discovery Gate)
    policy_pack_required: bool | None = None
    enterprise_review_required: bool | None = None

    # System state
    upstream_offline: bool | None = None
    upstream_degraded: bool | None = None

    # Failure & gap signals
    has_permanent_failure: bool | None = None
    has_gap_investigation: bool | None = None

    # Extra context (not used for decision, preserved in output)
    reason_hint: str = ""


# ---------------------------------------------------------------------------
# Decision output
# ---------------------------------------------------------------------------


@dataclass
class SyncDecision:
    """Evaluation result — always JSON-serialisable."""

    evidence_id: str
    action: SyncDecisionAction
    priority_tier: PriorityTier
    reason: str
    # Machine-readable context for downstream consumers
    context: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return JSON-safe dict."""
        return {
            "evidence_id": self.evidence_id,
            "action": self.action.value,
            "priority_tier": self.priority_tier.value,
            "reason": self.reason,
            "context": dict(self.context),
        }


# ---------------------------------------------------------------------------
# Evidence types that always warrant immediate push
# ---------------------------------------------------------------------------

_IMMEDIATE_EVIDENCE_TYPES: frozenset[str] = frozenset({
    "conflict_report",
    "escalation",
    "bypass_detected",
    "override",
    "integrity_check_failure",
})


# ---------------------------------------------------------------------------
# Core evaluator
# ---------------------------------------------------------------------------


def evaluate_sync_decision(
    inp: SyncDecisionInput,
) -> SyncDecision:
    """Evaluate one evidence item and return sync decision.

    Rule order (first match wins):

    1. Permanent failure evidence → hold (never normal backlog).
    2. Upstream offline → hold until reconnect.
    3. Regulatory attention → push immediate.
    4. Emergency evidence types → push immediate.
    5. High risk (priority >= 10) → push immediate.
    6. Policy pack required → push immediate (advisory).
    7. Enterprise review required → push immediate (advisory).
    8. Upstream degraded (but reachable) → retry later (not backlog).
    9. Gap investigation active on this evidence → hold.
    10. Normal risk (priority 1-9) → batch scheduled.
    11. Background (priority 0) → pull available.
    12. Unknown risk → push immediate (conservative default).
    13. No risk signal → batch scheduled (conservative default).
    """
    eid = inp.evidence_id or "unknown"

    # --- Rule 1: Permanent failure ---
    if inp.has_permanent_failure or inp.sync_status == "permanent_failure":
        return SyncDecision(
            evidence_id=eid,
            action=SyncDecisionAction.hold_due_to_degraded_state,
            priority_tier=_compute_tier(inp),
            reason="Permanent failure — not treated as normal backlog. Manual intervention required.",
            context=_base_context(inp),
        )

    # --- Rule 2: Upstream offline ---
    if inp.upstream_offline:
        return SyncDecision(
            evidence_id=eid,
            action=SyncDecisionAction.hold_due_to_degraded_state,
            priority_tier=_compute_tier(inp),
            reason="Upstream unreachable. Evidence held until reconnect.",
            context=_base_context(inp, {"upstream_offline": True}),
        )

    # --- Rule 3: Regulatory attention ---
    if inp.regulatory_attention:
        return SyncDecision(
            evidence_id=eid,
            action=SyncDecisionAction.push_immediate,
            priority_tier=PriorityTier.high_risk,
            reason="Regulatory attention flagged. Immediate push required.",
            context=_base_context(inp, {"regulatory_attention": True}),
        )

    # --- Rule 4: Emergency evidence types ---
    if inp.evidence_type and inp.evidence_type in _IMMEDIATE_EVIDENCE_TYPES:
        return SyncDecision(
            evidence_id=eid,
            action=SyncDecisionAction.push_immediate,
            priority_tier=PriorityTier.high_risk,
            reason=f"Evidence type '{inp.evidence_type}' requires immediate push.",
            context=_base_context(inp),
        )

    # --- Rule 5: High risk ---
    if inp.risk_priority is not None and inp.risk_priority >= 10:
        return SyncDecision(
            evidence_id=eid,
            action=SyncDecisionAction.push_immediate,
            priority_tier=PriorityTier.high_risk,
            reason=f"High-risk priority ({inp.risk_priority}). Immediate push.",
            context=_base_context(inp),
        )

    # --- Rule 6: Policy pack required (advisory) ---
    if inp.policy_pack_required:
        return SyncDecision(
            evidence_id=eid,
            action=SyncDecisionAction.push_immediate,
            priority_tier=PriorityTier.high_risk,
            reason="Policy pack required by Discovery advisory. Immediate push.",
            context=_base_context(inp, {"policy_pack_required": True}),
        )

    # --- Rule 7: Enterprise review required ---
    if inp.enterprise_review_required:
        return SyncDecision(
            evidence_id=eid,
            action=SyncDecisionAction.push_immediate,
            priority_tier=PriorityTier.high_risk,
            reason="Enterprise review required by Discovery advisory. Immediate push.",
            context=_base_context(inp, {"enterprise_review_required": True}),
        )

    # --- Rule 8: Upstream degraded ---
    if inp.upstream_degraded:
        return SyncDecision(
            evidence_id=eid,
            action=SyncDecisionAction.retry_later,
            priority_tier=_compute_tier(inp),
            reason="Upstream degraded but reachable. Will retry.",
            context=_base_context(inp, {"upstream_degraded": True}),
        )

    # --- Rule 9: Active gap investigation ---
    if inp.has_gap_investigation:
        return SyncDecision(
            evidence_id=eid,
            action=SyncDecisionAction.hold_due_to_degraded_state,
            priority_tier=_compute_tier(inp),
            reason="Active gap investigation on this evidence. Held pending resolution.",
            context=_base_context(inp, {"has_gap_investigation": True}),
        )

    # --- Rule 10: Normal risk ---
    if inp.risk_priority is not None and 1 <= inp.risk_priority <= 9:
        return SyncDecision(
            evidence_id=eid,
            action=SyncDecisionAction.batch_scheduled,
            priority_tier=PriorityTier.normal,
            reason=f"Normal priority ({inp.risk_priority}). Scheduled batch.",
            context=_base_context(inp),
        )

    # --- Rule 11: Background ---
    if inp.risk_priority is not None and inp.risk_priority == 0:
        return SyncDecision(
            evidence_id=eid,
            action=SyncDecisionAction.pull_available,
            priority_tier=PriorityTier.background,
            reason="Background priority. Available for pull on demand.",
            context=_base_context(inp),
        )

    # --- Rule 12: Unknown risk (conservative) ---
    if inp.risk_priority is None:
        # risk_priority absent — treat high-risk signals as tiebreaker
        if inp.evidence_origin in ("human_attested", "external_signed"):
            # Higher provenance, still no explicit priority — batch conservatively
            return SyncDecision(
                evidence_id=eid,
                action=SyncDecisionAction.batch_scheduled,
                priority_tier=PriorityTier.normal,
                reason="Unknown risk priority with attested origin. Scheduled batch (conservative).",
                context=_base_context(inp),
            )
        return SyncDecision(
            evidence_id=eid,
            action=SyncDecisionAction.push_immediate,
            priority_tier=PriorityTier.high_risk,
            reason="Unknown risk priority. Immediate push (conservative default for unattested evidence).",
            context=_base_context(inp),
        )

    # --- Rule 13: Catch-all (should not reach here) ---
    return SyncDecision(
        evidence_id=eid,
        action=SyncDecisionAction.batch_scheduled,
        priority_tier=PriorityTier.normal,
        reason="Default fallback. Scheduled batch.",
        context=_base_context(inp),
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _compute_tier(inp: SyncDecisionInput) -> PriorityTier:
    """Infer priority tier from available input."""
    if inp.regulatory_attention:
        return PriorityTier.high_risk
    if inp.risk_priority is not None:
        if inp.risk_priority >= 10:
            return PriorityTier.high_risk
        if inp.risk_priority >= 1:
            return PriorityTier.normal
        return PriorityTier.background
    # Unknown — default to high_risk (conservative)
    return PriorityTier.high_risk


def _base_context(
    inp: SyncDecisionInput,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build base context dict from input."""
    ctx: dict[str, Any] = {}
    if inp.evidence_type:
        ctx["evidence_type"] = inp.evidence_type
    if inp.sync_status:
        ctx["sync_status"] = inp.sync_status
    if inp.risk_priority is not None:
        ctx["risk_priority"] = inp.risk_priority
    if inp.regulatory_attention is not None:
        ctx["regulatory_attention"] = inp.regulatory_attention
    if inp.upstream_offline is not None:
        ctx["upstream_offline"] = inp.upstream_offline
    if inp.upstream_degraded is not None:
        ctx["upstream_degraded"] = inp.upstream_degraded
    if inp.has_permanent_failure is not None:
        ctx["has_permanent_failure"] = inp.has_permanent_failure
    if inp.has_gap_investigation is not None:
        ctx["has_gap_investigation"] = inp.has_gap_investigation
    if inp.reason_hint:
        ctx["reason_hint"] = inp.reason_hint
    if extra:
        ctx.update(extra)
    return ctx
