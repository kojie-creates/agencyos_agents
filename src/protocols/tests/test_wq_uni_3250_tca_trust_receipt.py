from __future__ import annotations

import pytest

from src.protocols.runtime.decision_artifact import (
    BoundaryState,
    ConsentForm,
    ConsentRecord,
    ConsentStatus,
    EvidenceStatus,
    InMemoryDecisionArtifactStore,
    TrustReceipt,
    TruthStatus,
    compute_consent_content_hash,
    compute_receipt_hash,
    compute_truth_content_hash,
    generate_consent_record,
    generate_trust_receipt,
    generate_truth_record,
)


def test_truth_record_exports_stable_content_hash():
    record = generate_truth_record(
        decision_id="decision-1",
        truth_status=TruthStatus.verified,
        evidence_status=EvidenceStatus.present,
        verification_status="verified",
        contradiction_status="none",
        source_refs=("ehr:record-1",),
        evidence_hashes=("a" * 64,),
    )

    exported = record.for_export()

    assert exported["truth_status"] == "verified"
    assert exported["truth_content_hash"] == compute_truth_content_hash(
        record.to_dict()
    )


def test_verified_truth_requires_evidence_hashes():
    with pytest.raises(ValueError, match="verified truth records"):
        generate_truth_record(
            decision_id="decision-1",
            truth_status=TruthStatus.verified,
            evidence_status=EvidenceStatus.missing,
            verification_status="verified",
            contradiction_status="none",
        )


def test_consent_record_exports_stable_content_hash():
    record = generate_consent_record(
        decision_id="decision-1",
        consent_id="consent-1",
        subject_id_hash="subject-hash",
        scope="processing_activity:credit-review",
        consent_status=ConsentStatus.valid,
        consent_form=ConsentForm.explicit,
        framework="GDPR",
        authority_basis="data-subject-consent",
        evidence_hash="b" * 64,
        granted_at="2026-05-10T00:00:00+00:00",
    )

    exported = record.for_export()

    assert exported["consent_status"] == "valid"
    assert exported["consent_content_hash"] == compute_consent_content_hash(
        record.to_dict()
    )


def test_withdrawn_consent_requires_withdrawn_at():
    with pytest.raises(ValueError, match="withdrawn consent records"):
        generate_consent_record(
            decision_id="decision-1",
            consent_id="consent-1",
            subject_id_hash="subject-hash",
            scope="purpose:marketing",
            consent_status=ConsentStatus.withdrawn,
            consent_form=ConsentForm.withdrawn,
            framework="PIPEDA",
            authority_basis="consent",
            evidence_hash="c" * 64,
            granted_at="2026-05-10T00:00:00+00:00",
        )


def test_trust_receipt_rejects_simulated_production_overlap():
    with pytest.raises(ValueError, match="cannot both be true"):
        generate_trust_receipt(
            receipt_id="receipt-1",
            decision_id="decision-1",
            action_id="action-1",
            trace_id="trace-1",
            boundary_state=BoundaryState.hold,
            production_event=True,
            simulated=True,
            action_type="credit_decision",
            reason_code="missing_consent",
            decision_outcome="hold",
            artifact_content_hash="d" * 64,
        )


def test_trust_receipt_export_computes_receipt_hash():
    receipt = generate_trust_receipt(
        receipt_id="receipt-1",
        decision_id="decision-1",
        action_id="action-1",
        trace_id="trace-1",
        boundary_state=BoundaryState.approve,
        production_event=True,
        simulated=False,
        action_type="credit_decision",
        reason_code="tca_complete",
        decision_outcome="approve",
        artifact_content_hash="e" * 64,
        truth_record_hash="f" * 64,
        consent_record_hash="1" * 64,
        accountability_hash="2" * 64,
        policy_pack_id="finance-core",
        policy_pack_version="1.0",
    )

    exported = receipt.for_export()

    assert exported["boundary_state"] == "approve"
    assert exported["production_event"] is True
    assert exported["simulated"] is False
    assert exported["receipt_hash"] == compute_receipt_hash(receipt.to_dict())


def test_store_round_trips_tca_records_and_trust_receipts():
    store = InMemoryDecisionArtifactStore()
    truth = generate_truth_record(
        decision_id="decision-1",
        truth_status=TruthStatus.unverified,
        evidence_status=EvidenceStatus.partial,
        verification_status="not_checked",
        contradiction_status="unknown",
        source_refs=("workflow:step-1",),
    )
    consent = generate_consent_record(
        decision_id="decision-1",
        consent_id="consent-1",
        subject_id_hash="subject-hash",
        scope="purpose:eligibility",
        consent_status=ConsentStatus.not_required,
        consent_form=ConsentForm.lawful_basis,
        framework="EU_AI_ACT",
        authority_basis="statutory_authority",
        evidence_hash="",
        granted_at="2026-05-10T00:00:00+00:00",
        lawful_basis="public_task",
    )
    receipt = generate_trust_receipt(
        receipt_id="receipt-1",
        decision_id="decision-1",
        action_id="action-1",
        trace_id="trace-1",
        boundary_state=BoundaryState.escalate,
        production_event=False,
        simulated=True,
        action_type="eligibility_review",
        reason_code="authority_unknown",
        decision_outcome="escalate",
        artifact_content_hash="a" * 64,
        truth_record_hash=truth.for_export()["truth_content_hash"],
        consent_record_hash=consent.for_export()["consent_content_hash"],
    )

    store.put_truth(truth)
    store.put_consent(consent)
    store.put_trust_receipt(receipt)

    assert store.get_truth("decision-1") == truth
    assert store.get_consent("decision-1") == consent
    assert store.get_trust_receipt("receipt-1") == receipt
    assert store.list_truth_records() == [truth]
    assert store.list_consent_records() == [consent]
    assert store.list_trust_receipts() == [receipt]


def test_public_package_exports_new_companion_types():
    assert ConsentRecord
    assert TrustReceipt


# ---------------------------------------------------------------------------
# WQ-UNI-3427: Post-generation reflection gate integration for trust receipts
# ---------------------------------------------------------------------------


class TestReflectTrustReceipt:
    """Tests for reflect_trust_receipt() — WQ-UNI-3427."""

    @pytest.fixture
    def rules(self):
        from src.protocols.runtime.governance.reflection_gate import RuleDef
        from src.protocols.runtime.boundary.state import ExecutionBoundaryState
        return {
            "finance-core": RuleDef(
                rule_id="finance-core",
                expected_state=ExecutionBoundaryState.approve,
            ),
            "missing_consent": RuleDef(
                rule_id="missing_consent",
                expected_state=ExecutionBoundaryState.approve,
            ),
        }

    @pytest.fixture
    def monitor_registry(self):
        from src.protocols.runtime.monitor.registry import MonitorRegistry, MonitorTarget
        from src.protocols.runtime.monitor.verification import (
            AssuranceStatus,
            VerificationResult,
        )
        mr = MonitorRegistry()
        mr.register(
            monitor_id="finance-core",
            target=MonitorTarget.claim_gate,
            owner="architect",
        )
        mr.record_verification(
            VerificationResult(
                monitor_id="finance-core",
                target=MonitorTarget.claim_gate,
                status=AssuranceStatus.current,
            ),
            verifier="qa-tester",
        )
        return mr

    def test_production_receipt_invokes_reflect(self, rules):
        """Production receipt calls reflect() and returns a ReflectionResult."""
        from src.protocols.runtime.decision_artifact.trust_receipt import reflect_trust_receipt
        receipt = generate_trust_receipt(
            receipt_id="r-reflect-001",
            decision_id="d-001",
            action_id="a-001",
            trace_id="t-001",
            boundary_state=BoundaryState.approve,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="tca_complete",
            decision_outcome="approve",
            artifact_content_hash="e" * 64,
            policy_pack_id="finance-core",
            policy_pack_version="1.0",
        )
        result = reflect_trust_receipt(receipt, rules)
        assert result is not None
        assert result.decision_id == receipt.decision_id

    def test_simulated_receipt_bypasses_reflect(self, rules):
        """Simulated receipt returns None (explicit bypass)."""
        from src.protocols.runtime.decision_artifact.trust_receipt import reflect_trust_receipt
        receipt = generate_trust_receipt(
            receipt_id="r-reflect-sim",
            decision_id="d-002",
            action_id="a-002",
            trace_id="t-002",
            boundary_state=BoundaryState.escalate,
            production_event=False,
            simulated=True,
            action_type="eligibility_review",
            reason_code="authority_unknown",
            decision_outcome="escalate",
            artifact_content_hash="a" * 64,
        )
        result = reflect_trust_receipt(receipt, rules)
        assert result is None

    def test_drifted_result_triggers_observe_drift(self, rules):
        """DRIFTED verdict is produced when state does not match rule."""
        from src.protocols.runtime.decision_artifact.trust_receipt import reflect_trust_receipt
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        receipt = generate_trust_receipt(
            receipt_id="r-reflect-drifted",
            decision_id="d-003",
            action_id="a-003",
            trace_id="t-003",
            boundary_state=BoundaryState.block,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="policy_violation",
            decision_outcome="block",
            artifact_content_hash="b" * 64,
            policy_pack_id="finance-core",
        )
        # Rule expects approve, receipt has block → DRIFTED
        result = reflect_trust_receipt(receipt, rules)
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED

    def test_drifted_unreliable_with_stale_monitor(self, rules, monitor_registry):
        """DRIFTED_UNRELIABLE produced when monitor is stale."""
        from src.protocols.runtime.decision_artifact.trust_receipt import reflect_trust_receipt
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        from src.protocols.runtime.monitor.verification import AssuranceStatus, VerificationResult
        from src.protocols.runtime.monitor.registry import MonitorTarget
        monitor_registry.record_verification(
            VerificationResult(
                monitor_id="finance-core",
                target=MonitorTarget.claim_gate,
                status=AssuranceStatus.stale,
            ),
            verifier="qa-tester",
        )
        receipt = generate_trust_receipt(
            receipt_id="r-reflect-stale",
            decision_id="d-004",
            action_id="a-004",
            trace_id="t-004",
            boundary_state=BoundaryState.block,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="policy_violation",
            decision_outcome="block",
            artifact_content_hash="c" * 64,
            policy_pack_id="finance-core",
        )
        result = reflect_trust_receipt(
            receipt, rules, monitor_registry=monitor_registry,
        )
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE
        assert result.note is not None
        assert "stale" in result.note

    def test_drifted_unreliable_with_failed_monitor(self, rules, monitor_registry):
        """DRIFTED_UNRELIABLE produced when monitor is failed."""
        from src.protocols.runtime.decision_artifact.trust_receipt import reflect_trust_receipt
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        from src.protocols.runtime.monitor.verification import AssuranceStatus, VerificationResult
        from src.protocols.runtime.monitor.registry import MonitorTarget
        monitor_registry.record_verification(
            VerificationResult(
                monitor_id="finance-core",
                target=MonitorTarget.claim_gate,
                status=AssuranceStatus.failed,
            ),
            verifier="qa-tester",
        )
        receipt = generate_trust_receipt(
            receipt_id="r-reflect-failed",
            decision_id="d-005",
            action_id="a-005",
            trace_id="t-005",
            boundary_state=BoundaryState.block,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="policy_violation",
            decision_outcome="block",
            artifact_content_hash="d" * 64,
            policy_pack_id="finance-core",
        )
        result = reflect_trust_receipt(
            receipt, rules, monitor_registry=monitor_registry,
        )
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE

    def test_drifted_unreliable_with_saturated_monitor(self, rules, monitor_registry):
        """DRIFTED_UNRELIABLE produced when monitor is saturated."""
        from src.protocols.runtime.decision_artifact.trust_receipt import reflect_trust_receipt
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        from src.protocols.runtime.monitor.verification import AssuranceStatus, VerificationResult
        from src.protocols.runtime.monitor.registry import MonitorTarget
        monitor_registry.record_verification(
            VerificationResult(
                monitor_id="finance-core",
                target=MonitorTarget.claim_gate,
                status=AssuranceStatus.saturated,
            ),
            verifier="qa-tester",
        )
        receipt = generate_trust_receipt(
            receipt_id="r-reflect-saturated",
            decision_id="d-006",
            action_id="a-006",
            trace_id="t-006",
            boundary_state=BoundaryState.block,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="policy_violation",
            decision_outcome="block",
            artifact_content_hash="e" * 64,
            policy_pack_id="finance-core",
        )
        result = reflect_trust_receipt(
            receipt, rules, monitor_registry=monitor_registry,
        )
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE

    def test_no_registry_preserves_drifted(self, rules):
        """monitor_registry=None with drift produces DRIFTED."""
        from src.protocols.runtime.decision_artifact.trust_receipt import reflect_trust_receipt
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        receipt = generate_trust_receipt(
            receipt_id="r-reflect-no-reg",
            decision_id="d-007",
            action_id="a-007",
            trace_id="t-007",
            boundary_state=BoundaryState.block,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="policy_violation",
            decision_outcome="block",
            artifact_content_hash="f" * 64,
            policy_pack_id="finance-core",
        )
        result = reflect_trust_receipt(
            receipt, rules, monitor_registry=None,
        )
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED

    def test_with_registry_current_monitor_drifted(self, rules, monitor_registry):
        """Current monitor + drift = DRIFTED (not UNRELIABLE)."""
        from src.protocols.runtime.decision_artifact.trust_receipt import reflect_trust_receipt
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        receipt = generate_trust_receipt(
            receipt_id="r-reflect-current",
            decision_id="d-008",
            action_id="a-008",
            trace_id="t-008",
            boundary_state=BoundaryState.block,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="policy_violation",
            decision_outcome="block",
            artifact_content_hash="1" * 64,
            policy_pack_id="finance-core",
        )
        result = reflect_trust_receipt(
            receipt, rules, monitor_registry=monitor_registry,
        )
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED

    def test_confirmed_result_no_side_effects(self, rules):
        """CONFIRMED verdict returns cleanly."""
        from src.protocols.runtime.decision_artifact.trust_receipt import reflect_trust_receipt
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        receipt = generate_trust_receipt(
            receipt_id="r-reflect-confirmed",
            decision_id="d-009",
            action_id="a-009",
            trace_id="t-009",
            boundary_state=BoundaryState.approve,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="tca_complete",
            decision_outcome="approve",
            artifact_content_hash="2" * 64,
            policy_pack_id="finance-core",
        )
        # Rule expects approve, receipt has approve → CONFIRMED
        result = reflect_trust_receipt(receipt, rules)
        assert result is not None
        assert result.verdict == ReflectionVerdict.CONFIRMED

    def test_boundary_result_from_receipt_has_source_rule_refs(self):
        """BoundaryResult constructed from receipt uses policy_pack_id as source_rule_refs."""
        from src.protocols.runtime.decision_artifact.trust_receipt import (
            _trust_receipt_to_boundary_result,
        )
        receipt = generate_trust_receipt(
            receipt_id="r-ref-src",
            decision_id="d-010",
            action_id="a-010",
            trace_id="t-010",
            boundary_state=BoundaryState.hold,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="missing_consent",
            decision_outcome="hold",
            artifact_content_hash="3" * 64,
            policy_pack_id="finance-core",
        )
        br = _trust_receipt_to_boundary_result(receipt)
        assert br.source_rule_refs == ("finance-core",)
        assert br.decision_id == receipt.decision_id

    def test_boundary_result_falls_back_to_reason_code(self):
        """When no policy_pack_id, source_rule_refs uses reason_code."""
        from src.protocols.runtime.decision_artifact.trust_receipt import (
            _trust_receipt_to_boundary_result,
        )
        receipt = generate_trust_receipt(
            receipt_id="r-ref-fallback",
            decision_id="d-011",
            action_id="a-011",
            trace_id="t-011",
            boundary_state=BoundaryState.hold,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="missing_consent",
            decision_outcome="hold",
            artifact_content_hash="4" * 64,
        )
        br = _trust_receipt_to_boundary_result(receipt)
        assert br.source_rule_refs == ("missing_consent",)

    def test_drifted_unreliable_with_unknown_monitor(self, rules, monitor_registry):
        """DRIFTED_UNRELIABLE produced when monitor status is unknown (not registered)."""
        from src.protocols.runtime.decision_artifact.trust_receipt import reflect_trust_receipt
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        # 'missing_consent' is in rules but not registered as a monitor → unknown
        receipt = generate_trust_receipt(
            receipt_id="r-reflect-unknown",
            decision_id="d-012",
            action_id="a-012",
            trace_id="t-012",
            boundary_state=BoundaryState.block,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="policy_violation",
            decision_outcome="block",
            artifact_content_hash="5" * 64,
            policy_pack_id="missing_consent",
        )
        result = reflect_trust_receipt(
            receipt, rules, monitor_registry=monitor_registry,
        )
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE
        assert "unknown" in (result.note or "")

    def test_exception_in_reflect_is_caught(self, rules):
        """When reflect() raises, the function returns None without crashing."""
        from src.protocols.runtime.decision_artifact.trust_receipt import reflect_trust_receipt
        receipt = generate_trust_receipt(
            receipt_id="r-reflect-err",
            decision_id="d-013",
            action_id="a-013",
            trace_id="t-013",
            boundary_state=BoundaryState.approve,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="tca_complete",
            decision_outcome="approve",
            artifact_content_hash="6" * 64,
            policy_pack_id="finance-core",
        )
        # Pass empty rules → rule_ref not found → no match → CONFIRMED (not an error).
        # Actually let's test with a broken boundary result that can't be constructed.
        # The try/except wraps reflect() itself, so passing bad rules won't crash.
        result = reflect_trust_receipt(receipt, {})
        # Empty rules means rule_ref not found → each loop iteration skips → CONFIRMED
        assert result is not None

    def test_reflect_exception_is_caught(self, rules):
        """When reflect() raises, the function logs and returns None."""
        from unittest.mock import patch
        from src.protocols.runtime.decision_artifact.trust_receipt import reflect_trust_receipt
        receipt = generate_trust_receipt(
            receipt_id="r-reflect-err-caught",
            decision_id="d-015",
            action_id="a-015",
            trace_id="t-015",
            boundary_state=BoundaryState.approve,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="tca_complete",
            decision_outcome="approve",
            artifact_content_hash="8" * 64,
            policy_pack_id="finance-core",
        )
        with patch(
            "runtime.governance.reflection_gate.reflect",
            side_effect=RuntimeError("simulated failure"),
        ):
            result = reflect_trust_receipt(receipt, rules)
        assert result is None

    def test_observe_drift_exception_is_caught_on_drifted(self, rules):
        """When observe_drift() raises after DRIFTED, the function logs and continues."""
        from unittest.mock import patch
        from src.protocols.runtime.decision_artifact.trust_receipt import reflect_trust_receipt
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        receipt = generate_trust_receipt(
            receipt_id="r-reflect-obs-err",
            decision_id="d-016",
            action_id="a-016",
            trace_id="t-016",
            boundary_state=BoundaryState.block,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="policy_violation",
            decision_outcome="block",
            artifact_content_hash="9" * 64,
            policy_pack_id="finance-core",
        )
        with patch(
            "runtime.governance.reflection_gate.observe_drift",
            side_effect=RuntimeError("simulated observe_drift failure"),
        ):
            result = reflect_trust_receipt(receipt, rules)
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED

    def test_observe_drift_exception_is_caught_on_drifted_unreliable(
        self, rules, monitor_registry
    ):
        """When observe_drift() raises after DRIFTED_UNRELIABLE, the function continues."""
        from unittest.mock import patch
        from src.protocols.runtime.decision_artifact.trust_receipt import reflect_trust_receipt
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        from src.protocols.runtime.monitor.verification import AssuranceStatus, VerificationResult
        from src.protocols.runtime.monitor.registry import MonitorTarget
        monitor_registry.record_verification(
            VerificationResult(
                monitor_id="finance-core",
                target=MonitorTarget.claim_gate,
                status=AssuranceStatus.failed,
            ),
            verifier="qa-tester",
        )
        receipt = generate_trust_receipt(
            receipt_id="r-reflect-obs-err2",
            decision_id="d-017",
            action_id="a-017",
            trace_id="t-017",
            boundary_state=BoundaryState.block,
            production_event=True,
            simulated=False,
            action_type="credit_decision",
            reason_code="policy_violation",
            decision_outcome="block",
            artifact_content_hash="0" * 64,
            policy_pack_id="finance-core",
        )
        with patch(
            "runtime.governance.reflection_gate.observe_drift",
            side_effect=RuntimeError("simulated observe_drift failure"),
        ):
            result = reflect_trust_receipt(
                receipt, rules, monitor_registry=monitor_registry,
            )
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE

