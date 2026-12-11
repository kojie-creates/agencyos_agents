"""Tests for unknown-is-outcome enforcement — WQ-UNI-3347."""

from __future__ import annotations

import pytest

from src.protocols.runtime.decision_artifact.trust_receipt import (
    BoundaryState,
    DecisionOutcomeReason,
    TrustReceipt,
    generate_trust_receipt,
)
from src.protocols.runtime.reporting.evidence_packager.bundle_schema import build_integrity_posture


# ===========================================================================
# DecisionOutcomeReason enum
# ===========================================================================

class TestDecisionOutcomeReason:
    """DecisionOutcomeReason enum values."""

    def test_insufficient_evidence_value(self):
        assert DecisionOutcomeReason.insufficient_evidence.value == "insufficient_evidence"

    def test_authority_unclear_value(self):
        assert DecisionOutcomeReason.authority_unclear.value == "authority_unclear"

    def test_consent_unresolved_value(self):
        assert DecisionOutcomeReason.consent_unresolved.value == "consent_unresolved"

    def test_provenance_unknown_value(self):
        assert DecisionOutcomeReason.provenance_unknown.value == "provenance_unknown"

    def test_coverage_degraded_value(self):
        assert DecisionOutcomeReason.coverage_degraded.value == "coverage_degraded"

    def test_all_five_values_distinct(self):
        values = [v.value for v in DecisionOutcomeReason]
        assert len(values) == 5
        assert len(set(values)) == 5


# ===========================================================================
# outcome_reason on TrustReceipt
# ===========================================================================

class TestTrustReceiptOutcomeReason:
    """outcome_reason field on TrustReceipt."""

    def test_default_is_none(self):
        """Default outcome_reason is None for backward compat."""
        receipt = generate_trust_receipt(
            receipt_id="rct-or-01",
            decision_id="dec-or-01",
            action_id="act-or-01",
            trace_id="trc-or-01",
            boundary_state=BoundaryState.approve,
            production_event=True,
            simulated=False,
            action_type="api_call",
            reason_code="policy_permit",
            decision_outcome="allowed",
            artifact_content_hash="abc123",
        )
        assert receipt.outcome_reason is None

    def test_insufficient_evidence_stored(self):
        """outcome_reason='insufficient_evidence' preserved."""
        receipt = generate_trust_receipt(
            receipt_id="rct-or-02",
            decision_id="dec-or-02",
            action_id="act-or-02",
            trace_id="trc-or-02",
            boundary_state=BoundaryState.deny,
            production_event=True,
            simulated=False,
            action_type="data_export",
            reason_code="missing_evidence",
            decision_outcome="blocked",
            artifact_content_hash="def456",
            outcome_reason="insufficient_evidence",
        )
        assert receipt.outcome_reason == "insufficient_evidence"
        assert receipt.boundary_state == BoundaryState.deny

    def test_authority_unclear_preserved(self):
        """outcome_reason='authority_unclear' preserved."""
        receipt = generate_trust_receipt(
            receipt_id="rct-or-03",
            decision_id="dec-or-03",
            action_id="act-or-03",
            trace_id="trc-or-03",
            boundary_state=BoundaryState.hold,
            production_event=True,
            simulated=False,
            action_type="policy_update",
            reason_code="authority_not_verified",
            decision_outcome="held",
            artifact_content_hash="ghi789",
            outcome_reason="authority_unclear",
        )
        assert receipt.outcome_reason == "authority_unclear"

    def test_consent_unresolved_preserved(self):
        """outcome_reason='consent_unresolved' preserved."""
        receipt = generate_trust_receipt(
            receipt_id="rct-or-04",
            decision_id="dec-or-04",
            action_id="act-or-04",
            trace_id="trc-or-04",
            boundary_state=BoundaryState.block,
            production_event=True,
            simulated=False,
            action_type="consent_grant",
            reason_code="consent_missing",
            decision_outcome="blocked",
            artifact_content_hash="jkl012",
            outcome_reason="consent_unresolved",
        )
        assert receipt.outcome_reason == "consent_unresolved"

    def test_provenance_unknown_preserved(self):
        """outcome_reason='provenance_unknown' preserved."""
        receipt = generate_trust_receipt(
            receipt_id="rct-or-05",
            decision_id="dec-or-05",
            action_id="act-or-05",
            trace_id="trc-or-05",
            boundary_state=BoundaryState.block,
            production_event=True,
            simulated=False,
            action_type="data_access",
            reason_code="origin_unknown",
            decision_outcome="blocked",
            artifact_content_hash="mno345",
            outcome_reason="provenance_unknown",
        )
        assert receipt.outcome_reason == "provenance_unknown"

    def test_coverage_degraded_preserved(self):
        """outcome_reason='coverage_degraded' preserved."""
        receipt = generate_trust_receipt(
            receipt_id="rct-or-06",
            decision_id="dec-or-06",
            action_id="act-or-06",
            trace_id="trc-or-06",
            boundary_state=BoundaryState.escalate,
            production_event=True,
            simulated=False,
            action_type="risk_assessment",
            reason_code="coverage_incomplete",
            decision_outcome="escalated",
            artifact_content_hash="pqr678",
            outcome_reason="coverage_degraded",
        )
        assert receipt.outcome_reason == "coverage_degraded"

    def test_to_dict_includes_outcome_reason(self):
        """to_dict() includes outcome_reason field."""
        receipt = generate_trust_receipt(
            receipt_id="rct-or-07",
            decision_id="dec-or-07",
            action_id="act-or-07",
            trace_id="trc-or-07",
            boundary_state=BoundaryState.block,
            production_event=True,
            simulated=False,
            action_type="api_call",
            reason_code="provenance_unknown",
            decision_outcome="blocked",
            artifact_content_hash="stu901",
            outcome_reason="provenance_unknown",
        )
        d = receipt.to_dict()
        assert d["outcome_reason"] == "provenance_unknown"

    def test_to_dict_default_none(self):
        """to_dict() shows outcome_reason as None when not set."""
        receipt = generate_trust_receipt(
            receipt_id="rct-or-08",
            decision_id="dec-or-08",
            action_id="act-or-08",
            trace_id="trc-or-08",
            boundary_state=BoundaryState.approve,
            production_event=True,
            simulated=False,
            action_type="read",
            reason_code="permitted",
            decision_outcome="allowed",
            artifact_content_hash="vwx234",
        )
        d = receipt.to_dict()
        assert d["outcome_reason"] is None

    def test_receipt_hash_changes_with_outcome_reason(self):
        """Setting outcome_reason changes receipt hash."""
        r1 = generate_trust_receipt(
            receipt_id="rct-or-09",
            decision_id="dec-or-09",
            action_id="act-or-09",
            trace_id="trc-or-09",
            boundary_state=BoundaryState.block,
            production_event=True,
            simulated=False,
            action_type="export",
            reason_code="denied",
            decision_outcome="blocked",
            artifact_content_hash="xyz567",
        )
        r2 = generate_trust_receipt(
            receipt_id="rct-or-09",
            decision_id="dec-or-09",
            action_id="act-or-09",
            trace_id="trc-or-09",
            boundary_state=BoundaryState.block,
            production_event=True,
            simulated=False,
            action_type="export",
            reason_code="denied",
            decision_outcome="blocked",
            artifact_content_hash="xyz567",
            outcome_reason="insufficient_evidence",
        )
        assert r1.receipt_hash != r2.receipt_hash

    def test_for_export_includes_outcome_reason(self):
        """for_export() includes outcome_reason."""
        receipt = generate_trust_receipt(
            receipt_id="rct-or-10",
            decision_id="dec-or-10",
            action_id="act-or-10",
            trace_id="trc-or-10",
            boundary_state=BoundaryState.hold,
            production_event=True,
            simulated=False,
            action_type="review",
            reason_code="authority_unclear",
            decision_outcome="held",
            artifact_content_hash="aaa111",
            outcome_reason="authority_unclear",
        )
        d = receipt.for_export()
        assert d["outcome_reason"] == "authority_unclear"

    def test_generate_trust_receipt_passes_outcome_reason(self):
        """generate_trust_receipt accepts and stores outcome_reason."""
        receipt = generate_trust_receipt(
            receipt_id="rct-or-11",
            decision_id="dec-or-11",
            action_id="act-or-11",
            trace_id="trc-or-11",
            boundary_state=BoundaryState.escalate,
            production_event=True,
            simulated=False,
            action_type="compliance",
            reason_code="coverage_gap",
            decision_outcome="escalated",
            artifact_content_hash="bbb222",
            outcome_reason="coverage_degraded",
        )
        assert receipt.outcome_reason == "coverage_degraded"
        assert receipt.receipt_hash is not None


# ===========================================================================
# Bundle posture outcome tracking
# ===========================================================================

class TestBundlePostureOutcomeReasons:
    """build_integrity_posture surfaces outcome_reason counts."""

    def test_no_outcome_reasons(self):
        """Bundle with no outcome_reasons returns empty dict."""
        receipts = [
            {
                "mode": "gate",
                "boundary_state": "approve",
                "decision_outcome": "allowed",
            }
        ]
        posture = build_integrity_posture(receipts, [])
        assert posture["outcome_reasons"] == {}
        assert posture["has_unknown_outcome"] is False

    def test_single_outcome_reason(self):
        """Single outcome_reason type counted."""
        receipts = [
            {
                "mode": "gate",
                "boundary_state": "block",
                "decision_outcome": "blocked",
                "outcome_reason": "provenance_unknown",
            }
        ]
        posture = build_integrity_posture(receipts, [])
        assert posture["outcome_reasons"] == {"provenance_unknown": 1}
        assert posture["has_unknown_outcome"] is True

    def test_multiple_outcome_reasons(self):
        """Multiple distinct outcome reasons counted separately."""
        receipts = [
            {
                "mode": "gate",
                "boundary_state": "block",
                "decision_outcome": "blocked",
                "outcome_reason": "insufficient_evidence",
            },
            {
                "mode": "gate",
                "boundary_state": "block",
                "decision_outcome": "blocked",
                "outcome_reason": "provenance_unknown",
            },
            {
                "mode": "gate",
                "boundary_state": "block",
                "decision_outcome": "blocked",
                "outcome_reason": "insufficient_evidence",
            },
        ]
        posture = build_integrity_posture(receipts, [])
        assert posture["outcome_reasons"] == {
            "insufficient_evidence": 2,
            "provenance_unknown": 1,
        }
        assert posture["has_unknown_outcome"] is True

    def test_mixed_with_and_without_outcome_reason(self):
        """Receipts without outcome_reason are not counted."""
        receipts = [
            {"mode": "gate", "boundary_state": "approve", "decision_outcome": "allowed"},
            {
                "mode": "gate",
                "boundary_state": "block",
                "decision_outcome": "blocked",
                "outcome_reason": "consent_unresolved",
            },
        ]
        posture = build_integrity_posture(receipts, [])
        assert posture["outcome_reasons"] == {"consent_unresolved": 1}
        assert posture["has_unknown_outcome"] is True

    def test_all_five_outcomes(self):
        """All five DecisionOutcomeReason values counted."""
        receipts = [
            {"outcome_reason": "insufficient_evidence", "mode": "gate", "boundary_state": "block", "decision_outcome": "blocked"},
            {"outcome_reason": "authority_unclear", "mode": "gate", "boundary_state": "hold", "decision_outcome": "held"},
            {"outcome_reason": "consent_unresolved", "mode": "gate", "boundary_state": "block", "decision_outcome": "blocked"},
            {"outcome_reason": "provenance_unknown", "mode": "gate", "boundary_state": "block", "decision_outcome": "blocked"},
            {"outcome_reason": "coverage_degraded", "mode": "gate", "boundary_state": "escalate", "decision_outcome": "escalated"},
        ]
        posture = build_integrity_posture(receipts, [])
        assert len(posture["outcome_reasons"]) == 5
        assert posture["has_unknown_outcome"] is True
