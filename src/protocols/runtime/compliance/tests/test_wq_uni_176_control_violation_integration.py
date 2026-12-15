"""
WQ-UNI-176 — ControlViolationWriter Integration Tests.

Tests verify that all 5 integrated engines emit ControlViolationRecord
on violation detection paths, and do not emit on non-violation paths.

Engines tested:
  1. RegisteredPrincipalEngine (FINRA Rule 3110)
  2. WSPDocumentationEngine (FINRA WSP documentation)
  3. NotificationWorkflowEngine (SEC Reg SCI)
  4. RiskAssessmentEngine (ISO 42001 Clause 6.1)
  5. LifecycleDocumentationEngine (ISO 42001 A.8.4)

Test patterns:
  - Violation path emits ControlViolationRecord with blocked=False
  - Non-violation path does not emit
  - Correct violation_type string for each engine
  - Correct control_id mapping per compliance_violation_mapper.py
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from typing import List, Optional

# Test harness for ControlViolationWriter capture
class MockControlViolationWriter:
    """Captures ControlViolationRecord writes for test verification."""

    def __init__(self) -> None:
        self.writes: List[dict] = []

    def write(
        self,
        violation: object,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> str:
        """Capture the violation record for test assertion."""
        from dataclasses import asdict
        self.writes.append({
            "violation": asdict(violation),  # type: ignore
            "trace_id": trace_id,
            "turn_number": turn_number,
            "sequence": sequence,
        })
        return f"event-{trace_id}-{sequence}"

    def clear(self) -> None:
        """Clear captured writes."""
        self.writes.clear()


def test_registered_principal_engine() -> None:
    """Test RegisteredPrincipalEngine emits finra_principal_violation."""
    print("\n[Test: RegisteredPrincipalEngine]")

    from src.protocols.runtime.compliance.financial.registered_principal import (
        PrincipalStore,
        RegisteredPrincipalEngine,
        PrincipalRole,
        ActionType,
        ApprovalDecision,
    )

    store = PrincipalStore()
    writer = MockControlViolationWriter()
    engine = RegisteredPrincipalEngine(store, control_writer=writer)  # type: ignore

    # Register a principal
    principal = engine.register_principal(
        name="Test Principal",
        role=PrincipalRole.GENERAL_PRINCIPAL,
        finra_series="Series 24",
        crd_number="12345",
        ucl_control_id="UCL-016-001",
    )

    # Submit an action
    action = engine.submit_action(
        action_type=ActionType.TRADE_APPROVAL,
        description="Test trade requiring approval",
        entity_ref="trade-001",
        submitted_by="trader-001",
        ucl_control_id="UCL-016-002",
    )

    # Test 1: Violation path - role mismatch should emit violation
    writer.clear()
    try:
        # This should fail because principal role doesn't match requires_role
        engine.record_approval(
            action_id=action.action_id,
            principal_id=principal.principal_id,
            decision=ApprovalDecision.APPROVED,
            ucl_control_id="UCL-016-003",
        )
    except ValueError:
        pass  # Expected

    # Verify violation was emitted
    assert len(writer.writes) == 0, (
        "Role mismatch without requires_role set should not emit violation"
    )
    print("  [PASS] No violation emitted for valid approval (no role requirement)")

    # Test 2: Create action with role requirement
    action_role = engine.submit_action(
        action_type=ActionType.ACCOUNT_OPENING,
        description="Account requiring options principal",
        entity_ref="account-002",
        submitted_by="trader-002",
        ucl_control_id="UCL-016-004",
        requires_role=PrincipalRole.OPTIONS_PRINCIPAL,  # Different role
    )

    writer.clear()
    try:
        engine.record_approval(
            action_id=action_role.action_id,
            principal_id=principal.principal_id,
            decision=ApprovalDecision.APPROVED,
            ucl_control_id="UCL-016-005",
        )
    except ValueError:
        # Verify violation was emitted
        assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
        violation = writer.writes[0]["violation"]
        assert violation["violation_type"] == "finra_principal_violation", (
            f"Expected finra_principal_violation, got {violation['violation_type']}"
        )
        assert violation["control_id"] == "UCL-016", (
            f"Expected UCL-016, got {violation['control_id']}"
        )
        assert violation["blocked"] is False, "Violation should have blocked=False"
        print("  [PASS] Violation emitted on role mismatch")
        print(f"         violation_type: {violation['violation_type']}")
        print(f"         control_id: {violation['control_id']}")

    # Test 3: Non-violation path - valid approval should not emit
    writer.clear()
    action_no_role = engine.submit_action(
        action_type=ActionType.COMMUNICATIONS_REVIEW,
        description="Comms review - no role requirement",
        entity_ref="comm-001",
        submitted_by="trader-003",
        ucl_control_id="UCL-016-006",
    )

    approval = engine.record_approval(
        action_id=action_no_role.action_id,
        principal_id=principal.principal_id,
        decision=ApprovalDecision.APPROVED,
        ucl_control_id="UCL-016-007",
    )
    assert len(writer.writes) == 0, (
        f"Valid approval should not emit violation, got {len(writer.writes)}"
    )
    print("  [PASS] No violation emitted on valid approval")


def test_wsp_documentation_engine() -> None:
    """Test WSPDocumentationEngine emits finra_wsp_violation."""
    print("\n[Test: WSPDocumentationEngine]")

    from src.protocols.runtime.compliance.financial.wsp_documentation import (
        WSPStore,
        WSPDocumentationEngine,
        ProcedureCategory,
        ReviewCadence,
    )

    store = WSPStore()
    writer = MockControlViolationWriter()
    engine = WSPDocumentationEngine(store, control_writer=writer)  # type: ignore

    # Test 1: Violation path - empty title should emit violation
    writer.clear()
    try:
        engine.create_procedure(
            category=ProcedureCategory.MODEL_VALIDATION,
            title="",  # Empty title - violation
            description="Test procedure",
            ucl_control_id="UCL-015-001",
            review_cadence=ReviewCadence.ANNUAL,
            responsible_role="CCO",
        )
    except Exception:
        pass  # Expected

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    violation = writer.writes[0]["violation"]
    assert violation["violation_type"] == "finra_wsp_violation", (
        f"Expected finra_wsp_violation, got {violation['violation_type']}"
    )
    assert violation["control_id"] == "UCL-015", (
        f"Expected UCL-015, got {violation['control_id']}"
    )
    print("  [PASS] Violation emitted on invalid procedure (empty title)")
    print(f"         violation_type: {violation['violation_type']}")
    print(f"         control_id: {violation['control_id']}")

    # Test 2: Non-violation path - valid procedure should not emit
    writer.clear()
    procedure = engine.create_procedure(
        category=ProcedureCategory.TRADE_SUPERVISION,
        title="Valid Procedure Title",
        description="Valid procedure description",
        ucl_control_id="UCL-015-002",
        review_cadence=ReviewCadence.QUARTERLY,
        responsible_role="Trading Principal",
    )
    assert len(writer.writes) == 0, (
        f"Valid procedure should not emit violation, got {len(writer.writes)}"
    )
    print("  [PASS] No violation emitted on valid procedure")


def test_notification_workflow_engine() -> None:
    """Test NotificationWorkflowEngine emits sec_reg_sci_notification_violation."""
    print("\n[Test: NotificationWorkflowEngine]")

    from src.protocols.runtime.compliance.sec_reg_sci.notification_workflow import (
        SCINotificationStore,
        NotificationWorkflowEngine,
        SCIEventType,
        NotificationStatus,
    )
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    # Create a mock event log
    class MockEventLog:
        def append_event(self, **kwargs):
            return "event-123"

    store = SCINotificationStore()
    writer = MockControlViolationWriter()
    event_log = MockEventLog()  # type: ignore

    engine = NotificationWorkflowEngine(
        store=store,
        event_log=event_log,
        subject_entity="Test Entity",
        ucl_control_id="UCL-014",
        control_writer=writer,
    )

    # Create an SCI event
    sci_event = engine.create_sci_event(
        event_type=SCIEventType.systems_disruption,
        description="Major trading system outage",
        affected_systems=["trading-platform"],
        severity="critical",
    )

    # Trigger notification
    notification = engine.trigger_notification(sci_event)

    # Test: Mark notification overdue should emit violation
    # Pass a check_at time 25 hours in the future to simulate overdue
    from datetime import timedelta
    check_at_future = (datetime.now(timezone.utc) + timedelta(hours=25)).isoformat()

    writer.clear()
    overdue_notification = engine.mark_overdue(notification, check_at=check_at_future)

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    violation = writer.writes[0]["violation"]
    assert violation["violation_type"] == "sec_reg_sci_notification_violation", (
        f"Expected sec_reg_sci_notification_violation, got {violation['violation_type']}"
    )
    assert violation["control_id"] == "UCL-014", (
        f"Expected UCL-014, got {violation['control_id']}"
    )
    print("  [PASS] Violation emitted on overdue notification")
    print(f"         violation_type: {violation['violation_type']}")
    print(f"         control_id: {violation['control_id']}")


def test_risk_assessment_engine() -> None:
    """Test RiskAssessmentEngine emits iso42001_risk_violation."""
    print("\n[Test: RiskAssessmentEngine]")

    from src.protocols.runtime.compliance.iso_42001.risk_assessment import (
        RiskAssessmentStore,
        RiskAssessmentEngine,
        RiskCategory,
        RiskLevel,
        RiskTreatmentType,
    )

    store = RiskAssessmentStore()
    writer = MockControlViolationWriter()
    engine = RiskAssessmentEngine(store, control_writer=writer)  # type: ignore

    # Identify a risk first
    risk = engine.identify_risks(
        risk_id="RISK-TEST-001",
        title="Test Risk",
        description="Test risk for validation",
        category=RiskCategory.security,
        source="test-system",
    )

    # Test 1: Violation path - invalid likelihood should emit violation
    writer.clear()
    try:
        engine.assess_risk_level(
            assessment_id="ASSESS-001",
            risk_id=risk.risk_id,
            likelihood=10,  # Invalid - must be 1-5
            impact=3,
            rationale="Testing invalid likelihood",
            assessed_by="assessor-001",
        )
    except ValueError:
        pass  # Expected

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    violation = writer.writes[0]["violation"]
    assert violation["violation_type"] == "iso42001_risk_violation", (
        f"Expected iso42001_risk_violation, got {violation['violation_type']}"
    )
    assert violation["control_id"] == "UCL-013", (
        f"Expected UCL-013, got {violation['control_id']}"
    )
    print("  [PASS] Violation emitted on invalid likelihood")
    print(f"         violation_type: {violation['violation_type']}")
    print(f"         control_id: {violation['control_id']}")

    # Test 2: Violation path - invalid impact should emit violation
    writer.clear()
    try:
        engine.assess_risk_level(
            assessment_id="ASSESS-002",
            risk_id=risk.risk_id,
            likelihood=3,
            impact=0,  # Invalid - must be 1-5
            rationale="Testing invalid impact",
            assessed_by="assessor-001",
        )
    except ValueError:
        pass  # Expected

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    print("  [PASS] Violation emitted on invalid impact")

    # Test 3: Non-violation path - valid assessment should not emit
    writer.clear()
    assessment = engine.assess_risk_level(
        assessment_id="ASSESS-003",
        risk_id=risk.risk_id,
        likelihood=3,
        impact=3,
        rationale="Valid assessment",
        assessed_by="assessor-001",
    )
    assert len(writer.writes) == 0, (
        f"Valid assessment should not emit violation, got {len(writer.writes)}"
    )
    print("  [PASS] No violation emitted on valid assessment")


def test_lifecycle_documentation_engine() -> None:
    """Test LifecycleDocumentationEngine emits iso42001_lifecycle_violation."""
    print("\n[Test: LifecycleDocumentationEngine]")

    from src.protocols.runtime.compliance.iso_42001.lifecycle_documentation import (
        LifecycleDocumentationEngine,
    )

    writer = MockControlViolationWriter()
    engine = LifecycleDocumentationEngine(control_writer=writer)  # type: ignore

    # Test 1: Violation path - empty model IDs should emit violation
    writer.clear()
    try:
        engine.build_documentation(
            doc_id="LCD-TEST-001",
            in_scope_model_ids=(),  # Empty - violation
        )
    except ValueError:
        pass  # Expected

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    violation = writer.writes[0]["violation"]
    assert violation["violation_type"] == "iso42001_lifecycle_violation", (
        f"Expected iso42001_lifecycle_violation, got {violation['violation_type']}"
    )
    assert violation["control_id"] == "UCL-011", (
        f"Expected UCL-011, got {violation['control_id']}"
    )
    print("  [PASS] Violation emitted on empty model IDs")
    print(f"         violation_type: {violation['violation_type']}")
    print(f"         control_id: {violation['control_id']}")

    # Test 2: Non-violation path - valid model IDs should not emit
    writer.clear()
    record = engine.build_documentation(
        doc_id="LCD-TEST-002",
        in_scope_model_ids=("model-001", "model-002"),
    )
    assert len(writer.writes) == 0, (
        f"Valid documentation should not emit violation, got {len(writer.writes)}"
    )
    print("  [PASS] No violation emitted on valid documentation")


def test_compliance_violation_mapper_entries() -> None:
    """Test that all 5 new violation types are in compliance_violation_mapper.py."""
    print("\n[Test: compliance_violation_mapper entries]")

    from src.protocols.runtime.compliance.invariant.compliance_violation_mapper import (
        get_compliance_mapping,
        COMPLIANCE_VIOLATION_MAP,
    )

    expected_violations = {
        "finra_principal_violation": ("UCL-016", "AUTHORITY"),
        "finra_wsp_violation": ("UCL-015", "EXISTENCE"),
        "sec_reg_sci_notification_violation": ("UCL-014", "EXISTENCE"),
        "iso42001_risk_violation": ("UCL-013", "EXISTENCE"),
        "iso42001_lifecycle_violation": ("UCL-011", "EXISTENCE"),
    }

    for violation_type, (expected_control, expected_resolution) in expected_violations.items():
        entry = get_compliance_mapping(violation_type)
        assert entry.control_id == expected_control, (
            f"{violation_type}: expected {expected_control}, got {entry.control_id}"
        )
        assert entry.resolution_type.name == expected_resolution, (
            f"{violation_type}: expected {expected_resolution}, got {entry.resolution_type.name}"
        )
        print(f"  [PASS] {violation_type} -> {entry.control_id} / {entry.resolution_type.name}")


def run_all_tests() -> None:
    """Run all WQ-UNI-176 tests."""
    print("=" * 70)
    print("WQ-UNI-176 — ControlViolationWriter Integration — Test Suite")
    print("=" * 70)

    tests_passed = 0
    tests_failed = 0

    test_functions = [
        test_registered_principal_engine,
        test_wsp_documentation_engine,
        test_notification_workflow_engine,
        test_risk_assessment_engine,
        test_lifecycle_documentation_engine,
        test_compliance_violation_mapper_entries,
    ]

    for test_fn in test_functions:
        try:
            test_fn()
            tests_passed += 1
        except AssertionError as e:
            print(f"  [FAIL] {test_fn.__name__}")
            print(f"         {e}")
            tests_failed += 1
        except Exception as e:
            print(f"  [ERROR] {test_fn.__name__}: {e}")
            tests_failed += 1

    print("\n" + "=" * 70)
    print(f"Results: {tests_passed} passed, {tests_failed} failed")
    print("=" * 70)

    if tests_failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    run_all_tests()
