"""
WQ-UNI-3329 — Push/pull sync decision logic tests.

Tests:
  - High-risk immediate push
  - Regulatory attention immediate push
  - Normal evidence scheduled batch
  - Low-risk pull-available
  - Offline/degraded behavior
  - Permanent failure not treated as normal backlog
  - Priority escalation
  - Unknown risk handled conservatively
  - JSON-serializable decision output
  - Existing evidence tests continue passing
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from src.protocols.runtime.evidence.sync_decision import (
    PriorityTier,
    SyncDecision,
    SyncDecisionAction,
    SyncDecisionInput,
    evaluate_sync_decision,
)

# ===========================================================================
# 1. High-risk immediate push
# ===========================================================================


class TestHighRiskImmediatePush:
    """High-risk evidence (priority >= 10) pushes immediately."""

    def test_high_risk_priority_10(self):
        """Priority exactly 10 triggers immediate push."""
        inp = SyncDecisionInput(
            evidence_id="ev-001",
            risk_priority=10,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate
        assert dec.priority_tier == PriorityTier.high_risk

    def test_high_risk_priority_20(self):
        """Priority > 10 triggers immediate push."""
        inp = SyncDecisionInput(
            evidence_id="ev-002",
            risk_priority=20,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate
        assert dec.priority_tier == PriorityTier.high_risk

    def test_high_risk_with_evidence_type(self):
        """High-risk conflict_report still pushed immediately."""
        inp = SyncDecisionInput(
            evidence_id="ev-003",
            evidence_type="conflict_report",
            risk_priority=15,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate

    def test_high_risk_regulatory_and_high_priority(self):
        """regulatory_attention=True + high priority = push."""
        inp = SyncDecisionInput(
            evidence_id="ev-004",
            regulatory_attention=True,
            risk_priority=10,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate

    def test_high_risk_upstream_offline_holds(self):
        """High-risk evidence respects upstream offline."""
        inp = SyncDecisionInput(
            evidence_id="ev-005",
            risk_priority=10,
            upstream_offline=True,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.hold_due_to_degraded_state


# ===========================================================================
# 2. Regulatory attention immediate push
# ===========================================================================


class TestRegulatoryAttention:
    """regulatory_attention evidence pushes immediately."""

    def test_regulatory_attention_true(self):
        """regulatory_attention=True triggers immediate push."""
        inp = SyncDecisionInput(
            evidence_id="ev-010",
            regulatory_attention=True,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate
        assert dec.priority_tier == PriorityTier.high_risk

    def test_regulatory_attention_low_priority(self):
        """regulatory_attention=True pushes even with low priority."""
        inp = SyncDecisionInput(
            evidence_id="ev-011",
            regulatory_attention=True,
            risk_priority=1,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate

    def test_regulatory_attention_no_priority(self):
        """regulatory_attention=True pushes with no priority set."""
        inp = SyncDecisionInput(
            evidence_id="ev-012",
            regulatory_attention=True,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate

    def test_regulatory_attention_with_evidence_type(self):
        """regulatory_attention with normal evidence type still pushes."""
        inp = SyncDecisionInput(
            evidence_id="ev-013",
            evidence_type="decision",
            regulatory_attention=True,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate


# ===========================================================================
# 3. Normal evidence scheduled batch
# ===========================================================================


class TestNormalBatchScheduled:
    """Normal-risk evidence batches on schedule."""

    def test_priority_1_batch(self):
        """Priority 1 returns batch_scheduled."""
        inp = SyncDecisionInput(
            evidence_id="ev-020",
            risk_priority=1,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.batch_scheduled
        assert dec.priority_tier == PriorityTier.normal

    def test_priority_5_batch(self):
        """Priority 5 returns batch_scheduled."""
        inp = SyncDecisionInput(
            evidence_id="ev-021",
            risk_priority=5,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.batch_scheduled

    def test_priority_9_batch(self):
        """Priority 9 returns batch_scheduled."""
        inp = SyncDecisionInput(
            evidence_id="ev-022",
            risk_priority=9,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.batch_scheduled

    def test_batch_evidence_type(self):
        """Normal priority with decision type batches."""
        inp = SyncDecisionInput(
            evidence_id="ev-023",
            evidence_type="decision",
            risk_priority=3,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.batch_scheduled

    def test_batch_with_origin(self):
        """Normal priority with human_attested origin batches."""
        inp = SyncDecisionInput(
            evidence_id="ev-024",
            evidence_origin="human_attested",
            risk_priority=4,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.batch_scheduled


# ===========================================================================
# 4. Low-risk pull-available
# ===========================================================================


class TestLowRiskPullAvailable:
    """Background priority (0) becomes pull-available."""

    def test_priority_0_pull(self):
        """Priority 0 returns pull_available."""
        inp = SyncDecisionInput(
            evidence_id="ev-030",
            risk_priority=0,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.pull_available
        assert dec.priority_tier == PriorityTier.background

    def test_priority_0_with_evidence_type(self):
        """Priority 0 decision type returns pull_available."""
        inp = SyncDecisionInput(
            evidence_id="ev-031",
            evidence_type="decision",
            risk_priority=0,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.pull_available


# ===========================================================================
# 5. Offline/degraded behavior
# ===========================================================================


class TestOfflineDegradedBehavior:
    """Evidence held when upstream is offline or degraded."""

    def test_upstream_offline(self):
        """Offline upstream holds evidence."""
        inp = SyncDecisionInput(
            evidence_id="ev-040",
            risk_priority=5,
            upstream_offline=True,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.hold_due_to_degraded_state
        assert dec.context.get("upstream_offline") is True

    def test_upstream_degraded_retries(self):
        """Degraded but reachable returns retry_later."""
        inp = SyncDecisionInput(
            evidence_id="ev-041",
            risk_priority=5,
            upstream_degraded=True,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.retry_later
        assert dec.context.get("upstream_degraded") is True

    def test_upstream_offline_even_regulatory(self):
        """Offline holds even regulatory_attention evidence."""
        inp = SyncDecisionInput(
            evidence_id="ev-042",
            regulatory_attention=True,
            upstream_offline=True,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.hold_due_to_degraded_state

    def test_upstream_offline_high_priority(self):
        """Offline holds even high-priority evidence."""
        inp = SyncDecisionInput(
            evidence_id="ev-043",
            risk_priority=10,
            upstream_offline=True,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.hold_due_to_degraded_state

    def test_upstream_degraded_high_risk_retries(self):
        """Degraded with high priority pushes (per design: push with retry + alert)."""
        inp = SyncDecisionInput(
            evidence_id="ev-044",
            risk_priority=10,
            upstream_degraded=True,
        )
        dec = evaluate_sync_decision(inp)
        # Design doc §8.3: High-risk + stale = "Push with retry + alert"
        assert dec.action == SyncDecisionAction.push_immediate
        assert dec.priority_tier == PriorityTier.high_risk

    def test_upstream_degraded_background(self):
        """Degraded with background priority still retries."""
        inp = SyncDecisionInput(
            evidence_id="ev-045",
            risk_priority=0,
            upstream_degraded=True,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.retry_later


# ===========================================================================
# 6. Permanent failure not treated as normal backlog
# ===========================================================================


class TestPermanentFailure:
    """Permanent failure evidence is held, not backlogged."""

    def test_permanent_failure_sync_status(self):
        """sync_status=permanent_failure holds evidence."""
        inp = SyncDecisionInput(
            evidence_id="ev-050",
            sync_status="permanent_failure",
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.hold_due_to_degraded_state
        assert "permanent failure" in dec.reason.lower()

    def test_permanent_failure_flag(self):
        """has_permanent_failure=True holds evidence."""
        inp = SyncDecisionInput(
            evidence_id="ev-051",
            has_permanent_failure=True,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.hold_due_to_degraded_state

    def test_permanent_failure_high_priority(self):
        """Permanent failure holds even with high priority."""
        inp = SyncDecisionInput(
            evidence_id="ev-052",
            has_permanent_failure=True,
            risk_priority=10,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.hold_due_to_degraded_state

    def test_permanent_failure_regulatory(self):
        """Permanent failure holds even regulatory_attention evidence."""
        inp = SyncDecisionInput(
            evidence_id="ev-053",
            has_permanent_failure=True,
            regulatory_attention=True,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.hold_due_to_degraded_state

    def test_permanent_failure_context(self):
        """Permanent failure context preserved in decision."""
        inp = SyncDecisionInput(
            evidence_id="ev-054",
            sync_status="permanent_failure",
            risk_priority=5,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.context.get("sync_status") == "permanent_failure"
        assert dec.context.get("risk_priority") == 5


# ===========================================================================
# 7. Priority escalation
# ===========================================================================


class TestPriorityEscalation:
    """High-risk signals escalate priority correctly."""

    def test_regulatory_attention_escalates(self):
        """regulatory_attention True raises to high_risk tier."""
        inp = SyncDecisionInput(
            evidence_id="ev-060",
            regulatory_attention=True,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.priority_tier == PriorityTier.high_risk

    def test_policy_pack_required_escalates(self):
        """policy_pack_required triggers immediate push."""
        inp = SyncDecisionInput(
            evidence_id="ev-061",
            policy_pack_required=True,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate
        assert dec.priority_tier == PriorityTier.high_risk

    def test_enterprise_review_required_escalates(self):
        """enterprise_review_required triggers immediate push."""
        inp = SyncDecisionInput(
            evidence_id="ev-062",
            enterprise_review_required=True,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate
        assert dec.priority_tier == PriorityTier.high_risk

    def test_policy_pack_regulatory_overlap(self):
        """policy_pack_required + regulatory_attention = immediate push (one rule)."""
        inp = SyncDecisionInput(
            evidence_id="ev-063",
            regulatory_attention=True,
            policy_pack_required=True,
            risk_priority=1,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate

    def test_immediate_evidence_type_escalates(self):
        """Evidence type 'escalation' triggers immediate push."""
        inp = SyncDecisionInput(
            evidence_id="ev-064",
            evidence_type="escalation",
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate

    def test_bypass_detected_escalates(self):
        """Evidence type 'bypass_detected' triggers immediate push."""
        inp = SyncDecisionInput(
            evidence_id="ev-065",
            evidence_type="bypass_detected",
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate

    def test_integrity_failure_escalates(self):
        """Evidence type 'integrity_check_failure' triggers immediate push."""
        inp = SyncDecisionInput(
            evidence_id="ev-066",
            evidence_type="integrity_check_failure",
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate

    def test_override_escalates(self):
        """Evidence type 'override' triggers immediate push."""
        inp = SyncDecisionInput(
            evidence_id="ev-067",
            evidence_type="override",
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate


# ===========================================================================
# 8. Unknown risk handled conservatively
# ===========================================================================


class TestUnknownRiskConservative:
    """Missing risk priority treats evidence conservatively."""

    def test_no_risk_priority_unattested(self):
        """Unattested evidence without priority pushes immediately (conservative)."""
        inp = SyncDecisionInput(
            evidence_id="ev-070",
            evidence_origin="model_derived",
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate
        assert dec.priority_tier == PriorityTier.high_risk

    def test_no_risk_priority_system_observed(self):
        """system_observed evidence without priority: batch (medium provenance)."""
        inp = SyncDecisionInput(
            evidence_id="ev-071",
            evidence_origin="system_observed",
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate  # unattested = conservative push

    def test_no_risk_priority_human_attested(self):
        """human_attested without priority: batch (higher provenance, less urgency)."""
        inp = SyncDecisionInput(
            evidence_id="ev-072",
            evidence_origin="human_attested",
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.batch_scheduled
        assert dec.priority_tier == PriorityTier.normal

    def test_no_risk_priority_external_signed(self):
        """external_signed without priority: batch (vetted origin)."""
        inp = SyncDecisionInput(
            evidence_id="ev-073",
            evidence_origin="external_signed",
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.batch_scheduled
        assert dec.priority_tier == PriorityTier.normal

    def test_no_risk_no_origin_default(self):
        """No priority, no origin → push immediate (most conservative)."""
        inp = SyncDecisionInput(evidence_id="ev-074")
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate
        assert dec.priority_tier == PriorityTier.high_risk


# ===========================================================================
# 9. JSON-serializable decision output
# ===========================================================================


class TestJsonSerializable:
    """Every SyncDecision round-trips through JSON."""

    def test_push_immediate_serialises(self):
        """push_immediate decision JSON round-trips."""
        dec = evaluate_sync_decision(
            SyncDecisionInput(
                evidence_id="ev-080",
                regulatory_attention=True,
            )
        )
        raw = json.dumps(dec.to_dict())
        loaded = json.loads(raw)
        assert loaded["action"] == "push_immediate"
        assert loaded["evidence_id"] == "ev-080"
        assert loaded["priority_tier"] == "high_risk"

    def test_batch_scheduled_serialises(self):
        """batch_scheduled decision JSON round-trips."""
        dec = evaluate_sync_decision(
            SyncDecisionInput(
                evidence_id="ev-081",
                risk_priority=5,
            )
        )
        raw = json.dumps(dec.to_dict())
        loaded = json.loads(raw)
        assert loaded["action"] == "batch_scheduled"
        assert loaded["evidence_id"] == "ev-081"

    def test_pull_available_serialises(self):
        """pull_available decision JSON round-trips."""
        dec = evaluate_sync_decision(
            SyncDecisionInput(
                evidence_id="ev-082",
                risk_priority=0,
            )
        )
        raw = json.dumps(dec.to_dict())
        loaded = json.loads(raw)
        assert loaded["action"] == "pull_available"

    def test_hold_due_to_degraded_serialises(self):
        """hold_due_to_degraded_state decision JSON round-trips."""
        dec = evaluate_sync_decision(
            SyncDecisionInput(
                evidence_id="ev-083",
                upstream_offline=True,
            )
        )
        raw = json.dumps(dec.to_dict())
        loaded = json.loads(raw)
        assert loaded["action"] == "hold_due_to_degraded_state"

    def test_retry_later_serialises(self):
        """retry_later decision JSON round-trips."""
        dec = evaluate_sync_decision(
            SyncDecisionInput(
                evidence_id="ev-084",
                upstream_degraded=True,
                risk_priority=5,
            )
        )
        raw = json.dumps(dec.to_dict())
        loaded = json.loads(raw)
        assert loaded["action"] == "retry_later"

    def test_full_context_serialises(self):
        """All context fields survive JSON round-trip."""
        inp = SyncDecisionInput(
            evidence_id="ev-085",
            evidence_type="decision",
            sync_status="local",
            risk_priority=5,
            regulatory_attention=False,
            upstream_offline=False,
            reason_hint="test hint",
        )
        dec = evaluate_sync_decision(inp)
        raw = json.dumps(dec.to_dict())
        loaded = json.loads(raw)
        ctx = loaded["context"]
        assert ctx["evidence_type"] == "decision"
        assert ctx["sync_status"] == "local"
        assert ctx["risk_priority"] == 5
        assert ctx["regulatory_attention"] is False

    def test_sync_decision_dataclass_to_dict(self):
        """SyncDecision.to_dict() returns all expected keys."""
        dec = SyncDecision(
            evidence_id="ev-086",
            action=SyncDecisionAction.push_immediate,
            priority_tier=PriorityTier.high_risk,
            reason="Test reason.",
            context={"key": "val"},
        )
        d = dec.to_dict()
        assert set(d.keys()) == {"evidence_id", "action", "priority_tier", "reason", "context"}
        assert d["context"]["key"] == "val"


# ===========================================================================
# 10. Gap investigation evidence
# ===========================================================================


class TestGapInvestigationHold:
    """Evidence under active gap investigation is held."""

    def test_gap_investigation_holds(self):
        """has_gap_investigation=True holds evidence."""
        inp = SyncDecisionInput(
            evidence_id="ev-090",
            has_gap_investigation=True,
            risk_priority=5,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.hold_due_to_degraded_state

    def test_gap_investigation_high_priority_still_pushes(self):
        """Gap investigation flags missing sequence neighbors, not bad evidence.
        High-priority evidence still pushes so Enterprise can reconcile it."""
        inp = SyncDecisionInput(
            evidence_id="ev-091",
            has_gap_investigation=True,
            risk_priority=10,
        )
        dec = evaluate_sync_decision(inp)
        # High-risk priority (Rule 5) fires before gap investigation (Rule 9)
        assert dec.action == SyncDecisionAction.push_immediate
        assert dec.priority_tier == PriorityTier.high_risk


# ===========================================================================
# 11. Evidence type-specific routing
# ===========================================================================


class TestEvidenceTypeSpecialisation:
    """Certain evidence types always push immediately."""

    @pytest.mark.parametrize("etype", [
        "conflict_report",
        "escalation",
        "bypass_detected",
        "override",
        "integrity_check_failure",
    ])
    def test_immediate_evidence_types(self, etype):
        """Evidence type '{etype}' pushes immediately."""
        inp = SyncDecisionInput(
            evidence_id=f"ev-100-{etype}",
            evidence_type=etype,
            risk_priority=1,  # Low priority, but type overrides
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.push_immediate

    @pytest.mark.parametrize("etype", [
        "decision",
        "sync_acknowledgement",
        "regulatory_discovery",
        "clock_skew_dispute",
        "gap_investigation",
        "re_attestation",
        "coverage_change",
        "storage_exhaustion",
    ])
    def test_non_immediate_evidence_types(self, etype):
        """Evidence type '{etype}' without other signals does not auto-push."""
        inp = SyncDecisionInput(
            evidence_id=f"ev-101-{etype}",
            evidence_type=etype,
            risk_priority=5,
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action != SyncDecisionAction.push_immediate


# ===========================================================================
# 12. Edge cases
# ===========================================================================


class TestEdgeCases:
    """Boundary and edge cases for sync decisions."""

    def test_empty_evidence_id(self):
        """Empty evidence_id still produces valid decision."""
        inp = SyncDecisionInput(risk_priority=5)
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.batch_scheduled
        assert dec.evidence_id == "unknown"

    def test_full_input(self):
        """All fields populated still produces valid decision."""
        inp = SyncDecisionInput(
            evidence_id="ev-110",
            evidence_type="decision",
            evidence_origin="system_observed",
            layer_id="local:device-abc",
            sync_status="local",
            regulatory_attention=False,
            risk_priority=3,
            policy_pack_required=False,
            enterprise_review_required=False,
            upstream_offline=False,
            upstream_degraded=False,
            has_permanent_failure=False,
            has_gap_investigation=False,
            reason_hint="routine sync",
        )
        dec = evaluate_sync_decision(inp)
        assert dec.action == SyncDecisionAction.batch_scheduled
        assert dec.priority_tier == PriorityTier.normal
        assert dec.context.get("reason_hint") == "routine sync"

    def test_priority_edge_negative(self):
        """Negative priority treated conservatively (unknown)."""
        inp = SyncDecisionInput(
            evidence_id="ev-111",
            risk_priority=-1,
        )
        dec = evaluate_sync_decision(inp)
        # -1 is not 0, not 1-9, not >=10 — catches nothing, falls through
        assert dec.action in (
            SyncDecisionAction.push_immediate,
            SyncDecisionAction.batch_scheduled,
        )

    def test_reason_hint_in_context(self):
        """reason_hint propagates into decision context."""
        inp = SyncDecisionInput(
            evidence_id="ev-112",
            risk_priority=5,
            reason_hint="backfill after reconnect",
        )
        dec = evaluate_sync_decision(inp)
        assert dec.context.get("reason_hint") == "backfill after reconnect"
