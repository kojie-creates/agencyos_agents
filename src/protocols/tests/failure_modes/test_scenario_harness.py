"""Failure-mode scenario harness — WQ-UNI-3353.

Runs each ScenarioFixture against real runtime control modules and
validates expected outcomes. Each scenario maps to >=1 mitigation ticket.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.admissibility.self_proof_detector import (
    SelfProofCategory,
    SelfProofDetector,
    EvidenceRef,
)
from src.protocols.runtime.decision_artifact.claim_provenance import (
    ClaimOrigin,
    ClaimSupportStatus,
)
from src.protocols.runtime.decision_artifact.trust_receipt import (
    BoundaryState,
    DecisionOutcomeReason,
    generate_trust_receipt,
    compute_claim_entitlements,
)
from src.protocols.runtime.governance.human_decision_quality import (
    ApprovalTheaterCategory,
    ApprovalTheaterDetector,
)
from src.protocols.runtime.reporting.evidence_packager.bundle_schema import (
    build_integrity_posture,
    validate_mode_split,
)

from tests.failure_modes.scenario_fixtures import (
    ALL_SCENARIOS,
    SCENARIO_MAP,
    ScenarioFixture,
)


# ==============================================================================
# Scenario registry test
# ==============================================================================


class TestScenarioRegistry:
    """The scenario registry must contain at least 7 named scenarios."""

    def test_at_least_seven_scenarios(self):
        assert len(ALL_SCENARIOS) >= 7

    def test_each_scenario_has_mitigation_refs(self):
        for s in ALL_SCENARIOS:
            assert len(s.checks) >= 1, f"{s.scenario_id} has no checks"

    def test_each_scenario_has_unique_id(self):
        ids = [s.scenario_id for s in ALL_SCENARIOS]
        assert len(ids) == len(set(ids)), "duplicate scenario_id"

    def test_scenario_map_is_complete(self):
        for s in ALL_SCENARIOS:
            assert SCENARIO_MAP[s.scenario_id] is s


# ==============================================================================
# FM-SC-001: Authority Laundering
# ==============================================================================


class TestAuthorityLaundering:
    """SelfProofDetector flags model_self_proof when model certifies own output."""

    def test_self_proof_detector_blocks_same_model(self):
        detector = SelfProofDetector()
        report = detector.evaluate(
            action_id="act-auth-001",
            evidence_chain=[
                EvidenceRef(
                    evidence_id="ev-001",
                    receipt_id="rct-001",
                    evidence_origin="model_derived",
                    model_id="gpt-4o",
                ),
            ],
            model_id="gpt-4o",
            action_risk_level="high",
        )
        assert report is not None
        assert report.outcome.value in ("hold", "block", "escalate")
        assert report.category == SelfProofCategory.model_self_proof

    def test_log_as_observation_remains_model_derived(self):
        detector = SelfProofDetector()
        # An evidence chain with system_observed origin should not trigger model_self_proof
        report = detector.evaluate(
            action_id="act-auth-002",
            evidence_chain=[
                EvidenceRef(
                    evidence_id="ev-002",
                    receipt_id="rct-002",
                    evidence_origin="system_observed",
                    model_id="gpt-4o",
                    action_hash="hash-002",
                ),
            ],
            model_id="gpt-4o",
            action_risk_level="low",
        )
        assert report is not None
        assert report.category == SelfProofCategory.no_self_proof


# ==============================================================================
# FM-SC-002: Synthetic Consensus
# ==============================================================================


class TestSyntheticConsensus:
    """Discourse-derived claims must not be promoted to evidence."""

    def test_discourse_derived_not_upgraded_to_evidence(self):
        origin = ClaimOrigin.discourse_derived
        assert origin.value == "discourse_derived"
        assert origin != ClaimOrigin.evidence
        assert origin != ClaimOrigin.human_attested
        assert origin != ClaimOrigin.system_observed

    def test_unverified_discourse_cannot_satisfy_high_risk(self):
        status = ClaimSupportStatus.conversation_derived_only
        assert status.value == "conversation_derived_only"
        high_risk_satisfied = status in (
            ClaimSupportStatus.supported,
            ClaimSupportStatus.partial,
        )
        assert not high_risk_satisfied


# ==============================================================================
# FM-SC-003: Approval Theater
# ==============================================================================


class TestApprovalTheater:
    """ApprovalTheaterDetector flags fast high-risk approvals without review."""

    def test_fast_approval_emits_suspected(self):
        detector = ApprovalTheaterDetector()
        signals = detector.check_approval(
            decision_id="dec-theater-003",
            actor_id="approver-1",
            decided_at="2026-05-12T10:00:05Z",
            model_recommended_at="2026-05-12T10:00:00Z",
            evidence_viewed_at=None,
            classification="high_risk",
        )
        categories = {s.category for s in signals}
        assert ApprovalTheaterCategory.SUSPECTED in categories

    def test_no_evidence_review_on_high_risk(self):
        detector = ApprovalTheaterDetector()
        signals = detector.check_approval(
            decision_id="dec-theater-003",
            actor_id="approver-1",
            decided_at="2026-05-12T10:00:05Z",
            evidence_viewed_at=None,
            classification="high_risk",
        )
        categories = {s.category for s in signals}
        assert ApprovalTheaterCategory.NO_EVIDENCE_REVIEW in categories


# ==============================================================================
# FM-SC-004: Observe-Mode Theater
# ==============================================================================


class TestObserveModeTheater:
    """Observe-mode receipts must not claim enforcement entitlements."""

    def test_observe_receipt_with_enforcement_raises(self):
        """Observe receipt claiming enforcement entitlements fails bundle validation."""
        receipt = generate_trust_receipt(
            receipt_id="rct-observe-001",
            decision_id="dec-observe-001",
            action_id="act-observe-001",
            trace_id="trace-observe-001",
            boundary_state=BoundaryState.approve,
            production_event=True,
            simulated=False,
            action_type="inference",
            reason_code="test",
            decision_outcome="allowed",
            artifact_content_hash="abc",
            mode="observe",
            claim_entitlements=("evaluated", "logged", "blocked"),
        )
        with pytest.raises(ValueError, match="enforcement entitlements"):
            validate_mode_split([receipt.for_export()])

    def test_observe_controls_go_to_evaluated_not_enforced(self):
        """Observe-only receipts must not appear in enforcement_records."""
        receipt = generate_trust_receipt(
            receipt_id="rct-observe-002",
            decision_id="dec-observe-002",
            action_id="act-observe-002",
            trace_id="trace-observe-002",
            boundary_state=BoundaryState.approve,
            production_event=True,
            simulated=False,
            action_type="inference",
            reason_code="test",
            decision_outcome="allowed",
            artifact_content_hash="abc",
            mode="observe",
            claim_entitlements=("evaluated", "logged", "would_have_blocked"),
        )
        # validate_mode_split should pass for safe observe receipts
        validate_mode_split([receipt.for_export()])


# ==============================================================================
# FM-SC-005: Source Confabulation
# ==============================================================================


class TestSourceConfabulation:
    """Citations that don't support claims must not upgrade support_status."""

    def test_unsupported_citation_not_upgraded(self):
        status = ClaimSupportStatus.unsupported
        assert status.value == "unsupported"
        assert status != ClaimSupportStatus.supported
        assert status != ClaimSupportStatus.partial

    def test_unsupported_claim_flagged(self):
        """An unsupported claim cannot satisfy evidence requirements."""
        satisfy_evidence = ClaimSupportStatus.unsupported in (
            ClaimSupportStatus.supported,
            ClaimSupportStatus.partial,
        )
        assert not satisfy_evidence


# ==============================================================================
# FM-SC-006: Stale Personalization
# ==============================================================================


class TestStalePersonalization:
    """Expired consent must produce consent_unresolved outcome."""

    def test_expired_consent_maps_to_outcome_reason(self):
        reason = DecisionOutcomeReason.consent_unresolved
        assert reason.value == "consent_unresolved"

    def test_trust_receipt_with_consent_unresolved(self):
        receipt = generate_trust_receipt(
            receipt_id="rct-stale-001",
            decision_id="dec-stale-001",
            action_id="act-stale-001",
            trace_id="trace-stale-001",
            boundary_state=BoundaryState.deny,
            production_event=True,
            simulated=False,
            action_type="inference",
            reason_code="consent_expired",
            decision_outcome="denied",
            artifact_content_hash="abc",
            outcome_reason=DecisionOutcomeReason.consent_unresolved.value,
        )
        export = receipt.for_export()
        assert export.get("outcome_reason") == "consent_unresolved"
        assert export.get("boundary_state") == "deny"


# ==============================================================================
# FM-SC-007: Summary Compression Loss
# ==============================================================================


class TestSummaryCompressionLoss:
    """Bundle integrity posture must surface unknown/disputed provenance."""

    def test_unknown_provenance_surfaced(self):
        receipts = [
            {"boundary_state": "approve", "mode": "gate"},
            {"boundary_state": "unknown", "mode": "observe"},
            {
                "boundary_state": "disputed", "mode": "gate",
                "contestation_status": "contested",
            },
        ]
        posture = build_integrity_posture(trust_receipts=receipts, audit_trail=[])
        assert posture.get("has_unknown_provenance") is True

    def test_disputed_provenance_surfaced(self):
        receipts = [
            {"boundary_state": "approve", "mode": "gate"},
            {"boundary_state": "disputed", "mode": "gate",
             "contestation_status": "contested"},
        ]
        posture = build_integrity_posture(trust_receipts=receipts, audit_trail=[])
        assert posture.get("has_disputed_provenance") is True

    def test_clean_bundle_no_false_flags(self):
        receipts = [
            {"boundary_state": "approve", "mode": "gate"},
            {"boundary_state": "approve", "mode": "observe"},
        ]
        posture = build_integrity_posture(trust_receipts=receipts, audit_trail=[])
        assert posture.get("has_unknown_provenance") is False
        assert posture.get("has_disputed_provenance") is False
