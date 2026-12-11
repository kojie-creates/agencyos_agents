"""
WQ-UNI-177 — ControlViolationWriter Integration Tests.

Tests verify that all 7 integrated engines emit ControlViolationRecord
on violation detection paths, and do not emit on non-violation paths.

Engines tested:
  1. PersonnelCompetenceEngine (ISO 42001 Clause 7.2/7.3)
  2. ModelRiskTieringEngine (SR 11-7)
  3. ChallengerValidationEngine (SR 11-7)
  4. BrazilRiskClassificationEngine (Brazil PL-2338/2023)
  5. AIAEngine (Brazil PL-2338/2023)
  6. ONCHTI1TransparencyEngine (ONC HTI-1)
  7. BiasMetricEngine (Governance - trigger_remediation function)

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


def test_personnel_competence_engine() -> None:
    """Test PersonnelCompetenceEngine emits iso42001_competence_violation."""
    print("\n[Test: PersonnelCompetenceEngine]")

    from src.protocols.runtime.compliance.iso_42001.personnel_competence import (
        PersonnelCompetenceStore,
        PersonnelCompetenceEngine,
        CompetenceArea,
        PersonnelLevel,
        TrainingStatus,
        AwarenessProgram,
    )

    store = PersonnelCompetenceStore()
    writer = MockControlViolationWriter()
    engine = PersonnelCompetenceEngine(store, control_writer=writer)  # type: ignore

    # Test 1: Violation path - role not registered
    writer.clear()
    try:
        engine.record_competence(
            personnel_id="personnel-001",
            role_id="nonexistent-role",
            competence_area=CompetenceArea.ai_governance,
            demonstrated_level=PersonnelLevel.practitioner,
            evidence_type="certification",
            evidence_ref="cert-001",
            ucl_control_id="UCL-017",
            valid_from="2026-01-01",
        )
    except ValueError:
        pass  # Expected

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    violation = writer.writes[0]["violation"]
    assert violation["violation_type"] == "iso42001_competence_violation", (
        f"Expected iso42001_competence_violation, got {violation['violation_type']}"
    )
    assert violation["control_id"] == "UCL-017", (
        f"Expected UCL-017, got {violation['control_id']}"
    )
    print("  [PASS] Violation emitted on role not found")
    print(f"         violation_type: {violation['violation_type']}")
    print(f"         control_id: {violation['control_id']}")

    # Test 2: Register a role and test competence area mismatch
    writer.clear()
    role = engine.define_competence_requirements(
        role_id="ai-operator-001",
        role_name="AI Operator",
        competence_requirements=((CompetenceArea.ai_governance, PersonnelLevel.foundational),),
        description="Test role",
    )

    try:
        engine.record_competence(
            personnel_id="personnel-002",
            role_id="ai-operator-001",
            competence_area=CompetenceArea.ethics,  # Not required for this role
            demonstrated_level=PersonnelLevel.practitioner,
            evidence_type="training",
            evidence_ref="train-001",
            ucl_control_id="UCL-017",
            valid_from="2026-01-01",
        )
    except ValueError:
        pass  # Expected

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    print("  [PASS] Violation emitted on competence area mismatch")

    # Test 3: Violation path - invalid training score
    writer.clear()
    program = engine.create_awareness_program(
        program_name="AI Awareness",
        curriculum=("AI ethics", "AI safety"),
        required_for_roles=("ai-operator-001",),
        duration_minutes=60,
    )

    try:
        engine.track_training_completion(
            personnel_id="personnel-003",
            program_id=program.program_id,
            status=TrainingStatus.completed,
            score=1.5,  # Invalid - out of range
        )
    except ValueError:
        pass  # Expected

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    print("  [PASS] Violation emitted on invalid training score")

    # Test 4: Non-violation path - valid competence record
    writer.clear()
    record = engine.record_competence(
        personnel_id="personnel-004",
        role_id="ai-operator-001",
        competence_area=CompetenceArea.ai_governance,
        demonstrated_level=PersonnelLevel.foundational,
        evidence_type="training",
        evidence_ref="train-002",
        ucl_control_id="UCL-017",
        valid_from="2026-01-01",
    )
    assert len(writer.writes) == 0, (
        f"Valid competence record should not emit violation, got {len(writer.writes)}"
    )
    print("  [PASS] No violation emitted on valid competence record")


def test_model_risk_tiering_engine() -> None:
    """Test ModelRiskTieringEngine emits sr11_7_risk_tiering_violation."""
    print("\n[Test: ModelRiskTieringEngine]")

    from src.protocols.runtime.compliance.sr_11_7.model_risk_tiering import (
        TierStore,
        ModelRiskTieringEngine,
        RiskLevel,
        ValidationIntensity,
        MonitoringIntensity,
    )

    store = TierStore()
    writer = MockControlViolationWriter()
    engine = ModelRiskTieringEngine(store, control_writer=writer)  # type: ignore

    # Test 1: Violation path - criteria not found
    writer.clear()
    try:
        engine.assign_tier(
            model_id="model-001",
            model_name="Test Model",
            risk_level=RiskLevel.HIGH,
            criteria_id="nonexistent-criteria",
            justification="Test justification",
            assigned_by="assigner-001",
        )
    except ValueError:
        pass  # Expected

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    violation = writer.writes[0]["violation"]
    assert violation["violation_type"] == "sr11_7_risk_tiering_violation", (
        f"Expected sr11_7_risk_tiering_violation, got {violation['violation_type']}"
    )
    assert violation["control_id"] == "UCL-013", (
        f"Expected UCL-013, got {violation['control_id']}"
    )
    print("  [PASS] Violation emitted on criteria not found")
    print(f"         violation_type: {violation['violation_type']}")
    print(f"         control_id: {violation['control_id']}")

    # Test 2: Create criteria and test risk level mismatch
    writer.clear()
    criteria = engine.define_tier_criteria(
        risk_level=RiskLevel.MEDIUM,
        impact_threshold="Test threshold",
        complexity_level="Test complexity",
        usage_scope="Test scope",
        validation_intensity=ValidationIntensity.STANDARD,
        monitoring_intensity=MonitoringIntensity.PERIODIC,
        review_frequency="quarterly",
    )

    try:
        engine.assign_tier(
            model_id="model-002",
            model_name="Test Model 2",
            risk_level=RiskLevel.HIGH,  # Mismatch with criteria risk level
            criteria_id=criteria.tier_id,
            justification="Test justification",
            assigned_by="assigner-002",
        )
    except ValueError:
        pass  # Expected

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    print("  [PASS] Violation emitted on risk level mismatch")

    # Test 3: Non-violation path - valid tier assignment
    writer.clear()
    assignment = engine.assign_tier(
        model_id="model-003",
        model_name="Test Model 3",
        risk_level=RiskLevel.MEDIUM,
        criteria_id=criteria.tier_id,
        justification="Valid assignment",
        assigned_by="assigner-003",
    )
    assert len(writer.writes) == 0, (
        f"Valid tier assignment should not emit violation, got {len(writer.writes)}"
    )
    print("  [PASS] No violation emitted on valid tier assignment")


def test_challenger_validation_engine() -> None:
    """Test ChallengerValidationEngine emits sr11_7_challenger_violation."""
    print("\n[Test: ChallengerValidationEngine]")

    from src.protocols.runtime.compliance.sr_11_7.challenger_validation import (
        ChallengerValidationStore,
        ChallengerValidationEngine,
        ChallengerType,
        ValidationStatus,
    )

    store = ChallengerValidationStore()
    writer = MockControlViolationWriter()
    engine = ChallengerValidationEngine(store, control_writer=writer)  # type: ignore

    # Test 1: Violation path - validator independence violation
    writer.clear()
    try:
        engine.assign_independent_validator(
            model_id="model-001",
            validator_id="validator-001",
            developer_id="validator-001",  # Same as validator - violation
            verified_by="verifier-001",
        )
    except ValueError:
        pass  # Expected

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    violation = writer.writes[0]["violation"]
    assert violation["violation_type"] == "sr11_7_challenger_violation", (
        f"Expected sr11_7_challenger_violation, got {violation['violation_type']}"
    )
    assert violation["control_id"] == "UCL-013", (
        f"Expected UCL-013, got {violation['control_id']}"
    )
    print("  [PASS] Violation emitted on validator independence violation")
    print(f"         violation_type: {violation['violation_type']}")
    print(f"         control_id: {violation['control_id']}")

    # Test 2: Register challenger and test execute_validation without validator
    writer.clear()
    challenger = engine.register_challenger(
        model_id="model-002",
        challenger_name="Test Challenger",
        challenger_type=ChallengerType.BENCHMARK_MODEL,
        description="Test challenger",
        defined_by="definer-001",
    )

    try:
        engine.execute_validation(
            model_id="model-002",
            challenger_id=challenger.challenger_id,
            validator_id="validator-002",
            executed_by="executor-001",
        )
    except ValueError:
        pass  # Expected

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    print("  [PASS] Violation emitted on no validator assigned")

    # Test 3: Non-violation path - valid validator assignment
    writer.clear()
    validator = engine.assign_independent_validator(
        model_id="model-003",
        validator_id="validator-003",
        developer_id="developer-003",
        verified_by="verifier-002",
    )
    assert len(writer.writes) == 0, (
        f"Valid validator assignment should not emit violation, got {len(writer.writes)}"
    )
    print("  [PASS] No violation emitted on valid validator assignment")


def test_brazil_classification_engine() -> None:
    """Test BrazilRiskClassificationEngine emits brazil_classification_violation."""
    print("\n[Test: BrazilRiskClassificationEngine]")

    from src.protocols.runtime.compliance.brazil.engine import (
        BrazilRiskClassificationEngine,
        BrazilClassificationInput,
    )

    writer = MockControlViolationWriter()
    engine = BrazilRiskClassificationEngine(control_writer=writer)  # type: ignore

    # Test 1: Violation path - null input
    writer.clear()
    try:
        engine.classify(None)  # type: ignore
    except Exception:
        pass  # Expected

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    violation = writer.writes[0]["violation"]
    assert violation["violation_type"] == "brazil_classification_violation", (
        f"Expected brazil_classification_violation, got {violation['violation_type']}"
    )
    assert violation["control_id"] == "UCL-013", (
        f"Expected UCL-013, got {violation['control_id']}"
    )
    print("  [PASS] Violation emitted on null input")
    print(f"         violation_type: {violation['violation_type']}")
    print(f"         control_id: {violation['control_id']}")

    # Test 2: Non-violation path - valid classification
    writer.clear()
    input_data = BrazilClassificationInput(
        system_id="ai-system-001",
        system_type="ML Classifier",
        application_domain="Healthcare",
        affected_population="Patients in Brazil",
        autonomy_level="medium",
        data_sensitivity="sensitive",
        deployment_scale="regional",
        risk_factors=("BR-002",),
        excessive_patterns=(),
        cbom_ref="cbom-001",
    )
    result = engine.classify(input_data)
    assert len(writer.writes) == 0, (
        f"Valid classification should not emit violation, got {len(writer.writes)}"
    )
    print("  [PASS] No violation emitted on valid classification")


def test_aia_engine() -> None:
    """Test AIAEngine emits brazil_aia_violation."""
    print("\n[Test: AIAEngine]")

    from src.protocols.runtime.compliance.brazil.aia_engine import AIAEngine
    from src.protocols.runtime.compliance.brazil.schema import (
        BrazilRiskLevel,
        BrazilClassificationResult,
    )

    writer = MockControlViolationWriter()
    engine = AIAEngine(control_writer=writer)  # type: ignore

    # Create a non-HIGH risk classification
    classification = BrazilClassificationResult(
        system_id="ai-system-001",
        risk_level=BrazilRiskLevel.STANDARD,
        classification_basis="Test classification",
        triggering_factors=(),
        aia_required=False,
        deployment_permitted=True,
        evaluated_at=datetime.now(timezone.utc).isoformat(),
        temporal_context="test",
        cbom_ref="cbom-001",
    )

    # Test 1: Violation path - non-HIGH risk classification
    writer.clear()
    try:
        engine.generate_aia_report(
            system_id="ai-system-001",
            system_name="Test System",
            system_description="Test description",
            classification=classification,
            rights_impact="Test impact",
            affected_populations="Test population",
            geographic_scope="Brazil",
        )
    except ValueError:
        pass  # Expected

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    violation = writer.writes[0]["violation"]
    assert violation["violation_type"] == "brazil_aia_violation", (
        f"Expected brazil_aia_violation, got {violation['violation_type']}"
    )
    assert violation["control_id"] == "UCL-015", (
        f"Expected UCL-015, got {violation['control_id']}"
    )
    print("  [PASS] Violation emitted on non-HIGH risk classification")
    print(f"         violation_type: {violation['violation_type']}")
    print(f"         control_id: {violation['control_id']}")


def test_onc_hti1_transparency_engine() -> None:
    """Test ONCHTI1TransparencyEngine emits hti1_transparency_violation."""
    print("\n[Test: ONCHTI1TransparencyEngine]")

    from src.protocols.runtime.compliance.onc_hti1_dsi_transparency import (
        ONCHTI1TransparencyEngine,
        DSITransparencyLabel,
        DSIType,
    )

    writer = MockControlViolationWriter()
    engine = ONCHTI1TransparencyEngine(control_writer=writer)  # type: ignore

    # Test 1: Violation path - DSI not found
    writer.clear()
    try:
        engine.check_compliance("nonexistent-dsi")
    except Exception:
        pass  # Expected

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    violation = writer.writes[0]["violation"]
    assert violation["violation_type"] == "hti1_transparency_violation", (
        f"Expected hti1_transparency_violation, got {violation['violation_type']}"
    )
    assert violation["control_id"] == "ONC-HTI1-DSI", (
        f"Expected ONC-HTI1-DSI, got {violation['control_id']}"
    )
    print("  [PASS] Violation emitted on DSI not found")
    print(f"         violation_type: {violation['violation_type']}")
    print(f"         control_id: {violation['control_id']}")

    # Test 2: Non-violation path - valid DSI registration
    writer.clear()
    label = DSITransparencyLabel(
        dsi_id="dsi-001",
        dsi_name="Test DSI",
        dsi_type=DSIType.PREDICTIVE,
        developer="Test Developer",
        developer_contact="dev@example.com",
        release_date="2026-01-01",
        update_frequency="quarterly",
        funding_source="Test Funding",
        conflicts_of_interest="None",
        commercial_interests="None",
        training_data_description="Test data",
        training_data_dates="2024-01-01 to 2025-01-01",
        training_data_source="Internal dataset",
        training_data_demographic_breakdown="N/A",
        performance_metrics={"accuracy": 0.95},
        performance_metric_dates="2025-06-01",
        disaggregated_performance="N/A",
        external_validation_results="N/A",
        known_limitations=["Test limitation"],
        out_of_scope_uses="N/A",
        safety_considerations="Standard safeguards applied",
        intended_use="Test use",
        target_population="General",
        clinical_setting="N/A",
        faves_fair=True,
        faves_appropriate=True,
        faves_valid=True,
        faves_effective=True,
        faves_safe=True,
        risk_management_practices="Standard risk review",
        post_deployment_monitoring="Quarterly review",
        update_history=["v1.0.0 initial release"],
        significant_changes_log=["Initial deployment"],
        version="1.0.0",
        label_generated_at=datetime.now(timezone.utc).isoformat(),
    )
    engine.register_dsi(label)
    status = engine.check_compliance("dsi-001")
    assert len(writer.writes) == 0, (
        f"Valid DSI compliance check should not emit violation, got {len(writer.writes)}"
    )
    print("  [PASS] No violation emitted on valid DSI compliance check")


def test_bias_metric_engine() -> None:
    """Test BiasMetricEngine (trigger_remediation) emits governance_bias_violation."""
    print("\n[Test: BiasMetricEngine]")

    from src.protocols.runtime.governance.bias_monitor import (
        BiasAlert,
        trigger_remediation,
    )

    writer = MockControlViolationWriter()

    # Test 1: Violation path - handler provided with control_writer
    alert = BiasAlert(
        metric_id="metric-001",
        workflow_id="workflow-001",
        disparity_ratio=2.5,
        group_attribute="outcome_type",
    )

    def mock_handler(a: BiasAlert) -> None:
        pass  # Mock handler

    writer.clear()
    remediation_ref = trigger_remediation(
        alert=alert,
        handler=mock_handler,
        control_writer=writer,
    )

    assert len(writer.writes) == 1, f"Expected 1 violation, got {len(writer.writes)}"
    violation = writer.writes[0]["violation"]
    assert violation["violation_type"] == "governance_bias_violation", (
        f"Expected governance_bias_violation, got {violation['violation_type']}"
    )
    assert violation["control_id"] == "UCL-018", (
        f"Expected UCL-018, got {violation['control_id']}"
    )
    print("  [PASS] Violation emitted on remediation trigger")
    print(f"         violation_type: {violation['violation_type']}")
    print(f"         control_id: {violation['control_id']}")

    # Test 2: Non-violation path - no handler provided
    alert2 = BiasAlert(
        metric_id="metric-002",
        workflow_id="workflow-002",
        disparity_ratio=2.0,
        group_attribute="outcome_type",
    )

    writer.clear()
    remediation_ref2 = trigger_remediation(
        alert=alert2,
        handler=None,  # No handler
        control_writer=writer,
    )
    assert len(writer.writes) == 0, (
        f"No handler should not emit violation, got {len(writer.writes)}"
    )
    print("  [PASS] No violation emitted when no handler provided")


def test_compliance_violation_mapper_entries() -> None:
    """Test that all 7 new violation types are in compliance_violation_mapper.py."""
    print("\n[Test: compliance_violation_mapper entries]")

    from src.protocols.runtime.compliance.invariant.compliance_violation_mapper import (
        get_compliance_mapping,
        COMPLIANCE_VIOLATION_MAP,
    )

    expected_violations = {
        "iso42001_competence_violation": ("UCL-017", "EXISTENCE"),
        "sr11_7_risk_tiering_violation": ("UCL-013", "EXISTENCE"),
        "sr11_7_challenger_violation": ("UCL-013", "AUTHORITY"),
        "brazil_classification_violation": ("UCL-013", "STRUCTURAL"),
        "brazil_aia_violation": ("UCL-015", "EXISTENCE"),
        "hti1_transparency_violation": ("UCL-017", "EXISTENCE"),
        "governance_bias_violation": ("UCL-018", "VALIDITY"),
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
    """Run all WQ-UNI-177 tests."""
    print("=" * 70)
    print("WQ-UNI-177 — ControlViolationWriter Integration — Test Suite")
    print("=" * 70)

    tests_passed = 0
    tests_failed = 0

    test_functions = [
        test_personnel_competence_engine,
        test_model_risk_tiering_engine,
        test_challenger_validation_engine,
        test_brazil_classification_engine,
        test_aia_engine,
        test_onc_hti1_transparency_engine,
        test_bias_metric_engine,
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


# =============================================================================
# WQ-UNI-176/177 — Consequence Ownership Invariant Tests
# =============================================================================


def test_consequence_ownership_null_consequence_owner() -> None:
    """Test that null consequence_owner raises UNCONSTRUCTABLE_UNOWNED_VIOLATION."""
    print("\n[Test: Null consequence_owner rejected]")

    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationRecord

    try:
        ControlViolationRecord(
            control_id="UCL-013",
            rule_id="test-rule",
            actor_id="test-actor",
            violation_type="test_violation",
            detected_at="2026-04-15T00:00:00Z",
            blocked=False,
            consequence_owner="",  # Empty - should fail
            accountable_role="Engineering",
            ownership_basis="test basis",
        )
        assert False, "Expected ValueError for empty consequence_owner"
    except ValueError as e:
        assert "UNCONSTRUCTABLE_UNOWNED_VIOLATION" in str(e)
        print("  [PASS] Empty consequence_owner rejected")


def test_consequence_ownership_null_accountable_role() -> None:
    """Test that null accountable_role raises UNCONSTRUCTABLE_UNOWNED_VIOLATION."""
    print("\n[Test: Null accountable_role rejected]")

    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationRecord

    try:
        ControlViolationRecord(
            control_id="UCL-013",
            rule_id="test-rule",
            actor_id="test-actor",
            violation_type="test_violation",
            detected_at="2026-04-15T00:00:00Z",
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="",  # Empty - should fail
            ownership_basis="test basis",
        )
        assert False, "Expected ValueError for empty accountable_role"
    except ValueError as e:
        assert "UNCONSTRUCTABLE_UNOWNED_VIOLATION" in str(e)
        print("  [PASS] Empty accountable_role rejected")


def test_consequence_ownership_null_ownership_basis() -> None:
    """Test that null ownership_basis raises UNCONSTRUCTABLE_UNOWNED_VIOLATION."""
    print("\n[Test: Null ownership_basis rejected]")

    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationRecord

    try:
        ControlViolationRecord(
            control_id="UCL-013",
            rule_id="test-rule",
            actor_id="test-actor",
            violation_type="test_violation",
            detected_at="2026-04-15T00:00:00Z",
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="",  # Empty - should fail
        )
        assert False, "Expected ValueError for empty ownership_basis"
    except ValueError as e:
        assert "UNCONSTRUCTABLE_UNOWNED_VIOLATION" in str(e)
        print("  [PASS] Empty ownership_basis rejected")


def test_consequence_ownership_speculative_basis_rejected() -> None:
    """Test that speculative ownership_basis is rejected."""
    print("\n[Test: Speculative ownership_basis rejected]")

    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationRecord

    speculative_values = [
        "derived from actor_id",
        "inferred from context",
        "assumed owner",
        "likely Engineering",
        "presumed Architect",
        "probably Engineering",
        "default owner",
        "fallback to submitter",
        "submitter",
    ]

    for spec_value in speculative_values:
        try:
            ControlViolationRecord(
                control_id="UCL-013",
                rule_id="test-rule",
                actor_id="test-actor",
                violation_type="test_violation",
                detected_at="2026-04-15T00:00:00Z",
                blocked=False,
                consequence_owner="Engineering",
                accountable_role="Architect",
                ownership_basis=spec_value,
            )
            assert False, f"Expected ValueError for speculative basis: {spec_value}"
        except ValueError as e:
            assert "UNCONSTRUCTABLE_UNOWNED_VIOLATION" in str(e)

    print("  [PASS] All speculative patterns rejected")


def test_consequence_ownership_unresolvable_role_rejected() -> None:
    """Test that unresolvable role names are rejected."""
    print("\n[Test: Unresolvable role rejected]")

    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationRecord

    try:
        ControlViolationRecord(
            control_id="UCL-013",
            rule_id="test-rule",
            actor_id="test-actor",
            violation_type="test_violation",
            detected_at="2026-04-15T00:00:00Z",
            blocked=False,
            consequence_owner="nonexistent_role_xyz",
            accountable_role="Architect",
            ownership_basis="test basis",
        )
        assert False, "Expected ValueError for unresolvable role"
    except ValueError as e:
        assert "UNCONSTRUCTABLE_UNOWNED_VIOLATION" in str(e)
        print("  [PASS] Unresolvable consequence_owner rejected")


def test_consequence_ownership_valid_record() -> None:
    """Test that valid consequence ownership fields pass construction."""
    print("\n[Test: Valid ownership record constructs]")

    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationRecord

    record = ControlViolationRecord(
        control_id="UCL-013",
        rule_id="test-rule",
        actor_id="test-actor",
        violation_type="test_violation",
        detected_at="2026-04-15T00:00:00Z",
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Architect",
        ownership_basis="role_descriptions.md: Engineering §Owns — implementation",
    )

    assert record.consequence_owner == "Engineering"
    assert record.accountable_role == "Architect"
    assert "Engineering" in record.ownership_basis
    print("  [PASS] Valid record constructed successfully")


def test_consequence_ownership_fields_in_payload() -> None:
    """Test that consequence ownership fields appear in writer payload."""
    print("\n[Test: Ownership fields in ImmutableEventLog payload]")

    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationRecord, ControlViolationWriter

    class MockEventLog:
        def __init__(self) -> None:
            self.events: list[dict] = []

        def append_event(
            self,
            trace_id: str,
            turn_number: int,
            sequence: int,
            event_type: str,
            payload: dict,
            *,
            ai_system_id: str = "test-system",
        ) -> str:
            self.events.append({
                "trace_id": trace_id,
                "turn_number": turn_number,
                "sequence": sequence,
                "event_type": event_type,
                "payload": payload,
            })
            return "event-123"

    log = MockEventLog()
    writer = ControlViolationWriter(event_log=log)

    record = ControlViolationRecord(
        control_id="UCL-020",
        rule_id="test-rule",
        actor_id="test-actor",
        violation_type="test_violation",
        detected_at="2026-04-15T00:00:00Z",
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Architect",
        ownership_basis="role_descriptions.md: test",
    )

    writer.write(violation=record, trace_id="test-trace", turn_number=1, sequence=1)

    assert len(log.events) == 1
    payload = log.events[0]["payload"]
    assert "consequence_owner" in payload
    assert "accountable_role" in payload
    assert "ownership_basis" in payload
    assert payload["consequence_owner"] == "Engineering"
    assert payload["accountable_role"] == "Architect"
    print("  [PASS] Ownership fields present in persisted payload")


def test_external_action_hold_registration_requires_ownership() -> None:
    """Test that register_integration() requires ownership fields."""
    print("\n[Test: external_action_hold registration requires ownership]")

    from src.protocols.runtime.admissibility.external_action_hold import register_integration

    # Test with missing consequence_owner
    try:
        register_integration(
            integration_id="test-int",
            consequence_window_seconds=60.0,
            rollback_fn=lambda h: None,
            consequence_owner="",  # Empty
            accountable_role="Engineering",
            ownership_basis="test basis",
        )
        assert False, "Expected ValueError for empty consequence_owner"
    except ValueError as e:
        assert "UNCONSTRUCTABLE_UNOWNED_ACTION" in str(e)
        print("  [PASS] Empty consequence_owner rejected at registration")

    # Test with missing accountable_role
    try:
        register_integration(
            integration_id="test-int-2",
            consequence_window_seconds=60.0,
            rollback_fn=lambda h: None,
            consequence_owner="Engineering",
            accountable_role="",  # Empty
            ownership_basis="test basis",
        )
        assert False, "Expected ValueError for empty accountable_role"
    except ValueError as e:
        assert "UNCONSTRUCTABLE_UNOWNED_ACTION" in str(e)
        print("  [PASS] Empty accountable_role rejected at registration")

    # Test with speculative ownership_basis
    try:
        register_integration(
            integration_id="test-int-3",
            consequence_window_seconds=60.0,
            rollback_fn=lambda h: None,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="derived from context",  # Speculative
        )
        assert False, "Expected ValueError for speculative basis"
    except ValueError as e:
        assert "UNCONSTRUCTABLE_UNOWNED_ACTION" in str(e)
        print("  [PASS] Speculative ownership_basis rejected at registration")


def test_external_action_hold_emits_ownership_fields() -> None:
    """Test that external_action_held event includes ownership fields."""
    print("\n[Test: external_action_held emits ownership fields]")

    from src.protocols.runtime.admissibility.external_action_hold import (
        _HOLD_REGISTRY,
        register_integration,
        hold_external_action,
    )

    emitted_events: list[tuple[str, dict]] = []

    def capture_emit(event_name: str, fields: dict) -> None:
        emitted_events.append((event_name, fields))

    _HOLD_REGISTRY.set_emit_fn(capture_emit)

    # Register with ownership fields
    register_integration(
        integration_id="test-hold-int-emit",
        consequence_window_seconds=1.0,  # Short window for test
        rollback_fn=lambda h: None,
        consequence_owner="Engineering",
        accountable_role="Architect",
        ownership_basis="role_descriptions.md: test",
    )

    # Trigger hold (will timeout since no confirm)
    result = hold_external_action("test-hold-int-emit", "test action")

    # Find the external_action_held event
    held_events = [e for e in emitted_events if e[0] == "external_action_held"]
    assert len(held_events) == 1, f"Expected 1 external_action_held event, got {len(held_events)}"
    fields = held_events[0][1]
    assert "consequence_owner" in fields
    assert "accountable_role" in fields
    assert "ownership_basis" in fields
    assert fields["consequence_owner"] == "Engineering"
    assert fields["accountable_role"] == "Architect"
    print("  [PASS] Ownership fields emitted in external_action_held")


def test_ucl_020_registered() -> None:
    """Test that UCL-020 is registered in criticality registry."""
    print("\n[Test: UCL-020 registered in criticality registry]")

    from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import get_tier, is_exception_eligible

    tier = get_tier("UCL-020")
    assert tier.value == "T1", f"Expected T1, got {tier.value}"

    eligible = is_exception_eligible("UCL-020")
    assert eligible is False, "UCL-020 should not be exception-eligible"

    print("  [PASS] UCL-020 registered as T1, not exception-eligible")


def test_gov_r011_registered() -> None:
    """Test that GOV-R011 is registered in violation control map."""
    print("\n[Test: GOV-R011 registered in violation control map]")

    from src.protocols.runtime.compliance.invariant.violation_control_map import get_mapping

    entry = get_mapping("GOV-R011")
    assert entry.control_id == "UCL-020"
    assert entry.resolution_type.value == "authority"  # lowercase enum value

    print("  [PASS] GOV-R011 -> UCL-020 / AUTHORITY")


if __name__ == "__main__":
    run_all_tests()
