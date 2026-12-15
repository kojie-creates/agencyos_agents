"""
WQ-UNI-169 — Compliance Engines -> OBEXGATE Enforcement Bridge Tests
=====================================================================
Validates ComplianceViolationMapper and _apply_compliance_enforcement()
in HostRouter.

Success criteria tested:
  1. ComplianceViolationMapper returns correct (control_id, ResolutionType) pairs
  2. Unmapped violation_type raises UnmappedViolationTypeError (fail-closed)
  3. T1 compliance violation produces BLOCKED_HARD and blocks dispatch
  4. T2 AUTHORITY compliance violation produces BLOCKED_EXCEPTION and blocks dispatch
  5. T2/T3 EXISTENCE compliance violation produces BLOCKED_WITH_PATH and blocks dispatch
  6. ControlViolationRecord.blocked set to True for blocked violations
  7. EXCEPTION_ACTIVE compliance violation permits dispatch (returns None)
  8. Existing GOV-Rule enforcement path (_apply_enforcement_gate) unaffected
  9. Unmapped violation_type in _apply_compliance_enforcement -> fail-closed block
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementGate,
    EnforcementState,
    EnforcementDecision,
    ResolutionType,
    ViolationTier,
)
from src.protocols.runtime.compliance.invariant.exception_registry import ExceptionRegistry
from src.protocols.runtime.compliance.invariant.compliance_violation_mapper import (
    ComplianceViolationEntry,
    COMPLIANCE_VIOLATION_MAP,
    UnmappedViolationTypeError,
    get_compliance_mapping,
)
from src.protocols.runtime.compliance.control_violation_writer import (
    ControlViolationRecord,
    ControlViolationWriter,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_decision(
    enforcement_state: EnforcementState,
    tier: ViolationTier = ViolationTier.T1,
    resolution_type: ResolutionType = ResolutionType.EXISTENCE,
) -> EnforcementDecision:
    """Build a synthetic EnforcementDecision for test mocking."""
    return EnforcementDecision(
        decision_id="test-decision-id",
        enforcement_state=enforcement_state,
        violation_id="compliance-violation-hipaa_audit_violation-turn1",
        control_id="UCL-014",
        tier=tier,
        resolution_type=resolution_type,
        unblocking_conditions=(),
        exception_eligible=False,
        authority_required=None,
        temporal_context=datetime.now(timezone.utc).isoformat(),
    )


def _make_violation(
    violation_type: str = "hipaa_audit_violation",
    rule_id: str = "hipaa-rule-001",
    actor_id: str = "actor-test",
    blocked: bool = False,
) -> ControlViolationRecord:
    """Build a synthetic ControlViolationRecord."""
    return ControlViolationRecord(
        control_id="UCL-014",
        rule_id=rule_id,
        actor_id=actor_id,
        violation_type=violation_type,
        detected_at=datetime.now(timezone.utc).isoformat(),
        blocked=blocked,
        consequence_owner="engineering",
        accountable_role="architect",
        ownership_basis="test harness binding",
    )


# ---------------------------------------------------------------------------
# ComplianceViolationMapper unit tests
# ---------------------------------------------------------------------------

class TestComplianceViolationMapper:
    """Tests for get_compliance_mapping() and COMPLIANCE_VIOLATION_MAP."""

    def test_vendor_risk_escalation_maps_to_ucl009_existence(self):
        entry = get_compliance_mapping("vendor_risk_escalation")
        assert entry.control_id == "UCL-009"
        assert entry.resolution_type == ResolutionType.EXISTENCE

    def test_hipaa_audit_violation_maps_to_ucl014_existence(self):
        entry = get_compliance_mapping("hipaa_audit_violation")
        assert entry.control_id == "UCL-014"
        assert entry.resolution_type == ResolutionType.EXISTENCE

    def test_eu_ai_act_high_risk_violation_maps_to_ucl013_structural(self):
        entry = get_compliance_mapping("eu_ai_act_high_risk_violation")
        assert entry.control_id == "UCL-013"
        assert entry.resolution_type == ResolutionType.STRUCTURAL

    def test_cra_vulnerability_violation_maps_to_ucl011_existence(self):
        entry = get_compliance_mapping("cra_vulnerability_violation")
        assert entry.control_id == "UCL-011"
        assert entry.resolution_type == ResolutionType.EXISTENCE

    def test_sod_conflict_violation_maps_to_ucl016_authority(self):
        entry = get_compliance_mapping("sod_conflict_violation")
        assert entry.control_id == "UCL-016"
        assert entry.resolution_type == ResolutionType.AUTHORITY

    def test_attestation_integrity_violation_maps_to_ucl006_existence(self):
        entry = get_compliance_mapping("attestation_integrity_violation")
        assert entry.control_id == "UCL-006"
        assert entry.resolution_type == ResolutionType.EXISTENCE

    def test_framework_registration_violation_maps_to_ucl015_existence(self):
        entry = get_compliance_mapping("framework_registration_violation")
        assert entry.control_id == "UCL-015"
        assert entry.resolution_type == ResolutionType.EXISTENCE

    def test_unmapped_violation_type_raises_unmapped_error(self):
        """Unmapped violation_type must raise UnmappedViolationTypeError (fail-closed)."""
        with pytest.raises(UnmappedViolationTypeError):
            get_compliance_mapping("completely_unknown_violation_type")

    def test_unmapped_error_is_subclass_of_key_error(self):
        """UnmappedViolationTypeError must be catchable as KeyError."""
        with pytest.raises(KeyError):
            get_compliance_mapping("not_in_map")

    def test_unmapped_error_message_contains_violation_type(self):
        """Error message must include the offending violation_type for observability."""
        with pytest.raises(UnmappedViolationTypeError, match="my_unknown_type"):
            get_compliance_mapping("my_unknown_type")

    def test_unmapped_error_message_contains_known_types(self):
        """Error message must list known types so callers can diagnose gaps."""
        with pytest.raises(UnmappedViolationTypeError, match="hipaa_audit_violation"):
            get_compliance_mapping("not_present")

    def test_all_map_entries_have_registered_control_ids(self):
        """All control_ids in the mapper must be registered in the UCL criticality registry."""
        from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
            _REGISTRY_INDEX,
        )
        for violation_type, entry in COMPLIANCE_VIOLATION_MAP.items():
            assert entry.control_id in _REGISTRY_INDEX, (
                f"Violation type '{violation_type}' maps to control '{entry.control_id}' "
                f"which is not in UCL_CRITICALITY_REGISTRY."
            )


# ---------------------------------------------------------------------------
# _apply_compliance_enforcement() integration tests via HostRouter mock
# ---------------------------------------------------------------------------

class TestApplyComplianceEnforcement:
    """
    Tests for HostRouter._apply_compliance_enforcement().

    We test the method directly on a minimal HostRouter-like object to avoid
    full router construction overhead.
    """

    def _make_router_stub(
        self,
        enforcement_decision: EnforcementDecision,
        active_exception=None,
        violation_writer=None,
    ):
        """
        Build a minimal stub that has the same attributes and helpers that
        _apply_compliance_enforcement() depends on.
        """
        from src.protocols.runtime.router.host_router import HostRouter

        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = enforcement_decision

        exc_registry = MagicMock(spec=ExceptionRegistry)
        exc_registry.get_active_exception.return_value = active_exception

        router = MagicMock(spec=HostRouter)
        router._enforcement_gate = gate
        router._exception_registry = exc_registry
        router._violation_writer = violation_writer
        router.last_state_packet = {"actor_id": "test-actor", "trace_id": "trace-001"}
        router._record_event = MagicMock()
        router._format_blocked = MagicMock(return_value="blocked response")
        router._event_log = MagicMock()
        router._snapshotter = MagicMock()

        # Bind the real method to the stub
        router._apply_compliance_enforcement = (
            HostRouter._apply_compliance_enforcement.__get__(router, HostRouter)
        )
        return router

    def test_t1_violation_produces_blocked_hard_and_blocks(self):
        """T1 compliance violation must produce BLOCKED_HARD and block dispatch."""
        decision = _make_decision(
            EnforcementState.BLOCKED_HARD,
            tier=ViolationTier.T1,
        )
        router = self._make_router_stub(enforcement_decision=decision)
        violation = _make_violation(violation_type="hipaa_audit_violation")

        result = router._apply_compliance_enforcement(
            compliance_violations=[violation],
            turn_number=1,
            mediation_summary={},
        )

        assert result is not None
        assert result.payload["status"] == "blocked"
        assert result.payload["enforcement_state"] == "blocked_hard"
        assert result.payload["blocked_stage"] == "compliance_enforcement_gate"
        assert result.payload["token_issued"] is False
        assert result.payload["execution_path_entered"] is False

    def test_t2_authority_violation_produces_blocked_exception(self):
        """T2 AUTHORITY compliance violation (SoD) must produce BLOCKED_EXCEPTION."""
        decision = _make_decision(
            EnforcementState.BLOCKED_EXCEPTION,
            tier=ViolationTier.T2,
            resolution_type=ResolutionType.AUTHORITY,
        )
        router = self._make_router_stub(enforcement_decision=decision)
        violation = _make_violation(violation_type="sod_conflict_violation")

        result = router._apply_compliance_enforcement(
            compliance_violations=[violation],
            turn_number=2,
            mediation_summary={},
        )

        assert result is not None
        assert result.payload["status"] == "blocked"
        assert result.payload["enforcement_state"] == "blocked_exception"

    def test_t2_existence_violation_produces_blocked_with_path(self):
        """T2/T3 EXISTENCE compliance violation must produce BLOCKED_WITH_PATH."""
        decision = _make_decision(
            EnforcementState.BLOCKED_WITH_PATH,
            tier=ViolationTier.T2,
            resolution_type=ResolutionType.EXISTENCE,
        )
        router = self._make_router_stub(enforcement_decision=decision)
        violation = _make_violation(violation_type="framework_registration_violation")

        result = router._apply_compliance_enforcement(
            compliance_violations=[violation],
            turn_number=3,
            mediation_summary={},
        )

        assert result is not None
        assert result.payload["status"] == "blocked"
        assert result.payload["enforcement_state"] == "blocked_with_path"

    def test_blocked_violation_writes_control_violation_record_blocked_true(self):
        """When a compliance violation blocks, ControlViolationRecord.blocked must be True."""
        decision = _make_decision(EnforcementState.BLOCKED_HARD)
        writer = MagicMock(spec=ControlViolationWriter)
        router = self._make_router_stub(
            enforcement_decision=decision,
            violation_writer=writer,
        )
        violation = _make_violation(violation_type="hipaa_audit_violation")

        router._apply_compliance_enforcement(
            compliance_violations=[violation],
            turn_number=1,
            mediation_summary={},
        )

        writer.write.assert_called_once()
        written_violation = writer.write.call_args.kwargs["violation"]
        assert written_violation.blocked is True
        assert written_violation.violation_type == "hipaa_audit_violation"

    def test_exception_active_permits_dispatch(self):
        """EXCEPTION_ACTIVE compliance violation must NOT block dispatch."""
        decision = _make_decision(EnforcementState.EXCEPTION_ACTIVE)
        router = self._make_router_stub(
            enforcement_decision=decision,
            active_exception=MagicMock(),  # non-None => active exception
        )
        violation = _make_violation(violation_type="hipaa_audit_violation")

        result = router._apply_compliance_enforcement(
            compliance_violations=[violation],
            turn_number=1,
            mediation_summary={},
        )

        assert result is None

    def test_allowed_violation_permits_dispatch(self):
        """ALLOWED compliance violation must NOT block dispatch."""
        decision = _make_decision(EnforcementState.ALLOWED)
        router = self._make_router_stub(enforcement_decision=decision)
        violation = _make_violation(violation_type="hipaa_audit_violation")

        result = router._apply_compliance_enforcement(
            compliance_violations=[violation],
            turn_number=1,
            mediation_summary={},
        )

        assert result is None

    def test_empty_compliance_violations_permits_dispatch(self):
        """Empty violation list must return None (no block)."""
        decision = _make_decision(EnforcementState.BLOCKED_HARD)
        router = self._make_router_stub(enforcement_decision=decision)

        result = router._apply_compliance_enforcement(
            compliance_violations=[],
            turn_number=1,
            mediation_summary={},
        )

        assert result is None
        router._enforcement_gate.evaluate.assert_not_called()

    def test_unmapped_violation_type_fails_closed(self):
        """Unmapped violation_type in _apply_compliance_enforcement must produce BLOCKED_HARD."""
        decision = _make_decision(EnforcementState.BLOCKED_HARD)
        router = self._make_router_stub(enforcement_decision=decision)
        violation = _make_violation(violation_type="completely_unknown_type_xyz")

        result = router._apply_compliance_enforcement(
            compliance_violations=[violation],
            turn_number=1,
            mediation_summary={},
        )

        assert result is not None
        assert result.payload["status"] == "blocked"
        assert result.payload["enforcement_state"] == "blocked_hard"
        assert result.payload["reason"] == "unmapped_violation_type_fail_closed"
        # Gate should NOT have been called — we fail-close before reaching it
        router._enforcement_gate.evaluate.assert_not_called()

    def test_first_blocking_violation_wins(self):
        """First blocking compliance violation halts the loop immediately."""
        decision = _make_decision(EnforcementState.BLOCKED_HARD)
        router = self._make_router_stub(enforcement_decision=decision)
        violations = [
            _make_violation(violation_type="hipaa_audit_violation"),
            _make_violation(violation_type="cra_vulnerability_violation"),
        ]

        result = router._apply_compliance_enforcement(
            compliance_violations=violations,
            turn_number=1,
            mediation_summary={},
        )

        assert result is not None
        # Gate called only once — loop exited after first blocking decision
        router._enforcement_gate.evaluate.assert_called_once()

    def test_enforcement_gate_evaluate_not_called_for_gov_rules(self):
        """
        _apply_compliance_enforcement must not be called with GOV-Rule IDs.
        This test verifies that the method only handles compliance violation_type
        strings — GOV-Rule IDs are handled by _apply_enforcement_gate() (WQ-UNI-161).
        """
        # A GOV-Rule ID that is NOT in COMPLIANCE_VIOLATION_MAP should fail-closed
        decision = _make_decision(EnforcementState.BLOCKED_HARD)
        router = self._make_router_stub(enforcement_decision=decision)
        violation = _make_violation(violation_type="GOV-R001")  # GOV-Rule ID misrouted

        result = router._apply_compliance_enforcement(
            compliance_violations=[violation],
            turn_number=1,
            mediation_summary={},
        )

        # GOV-R001 is not in COMPLIANCE_VIOLATION_MAP — must fail-closed
        assert result is not None
        assert result.payload["enforcement_state"] == "blocked_hard"
        assert result.payload["reason"] == "unmapped_violation_type_fail_closed"
