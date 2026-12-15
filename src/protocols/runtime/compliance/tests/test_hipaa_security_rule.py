"""
Tests for WQ-UNI-396 — HIPAA Security Rule Assessment Engine.

Covers:
  - Happy-path composite assessment: all safeguards True → is_ready == True
  - Administrative safeguard gap detection
  - Physical safeguard gap detection
  - Technical safeguard gap detection
  - Overall is_ready requires all three categories pass
  - Store save/retrieve for assessments and reports
  - SafeguardSpecResult field completeness
  - UCL control traceability on all assessment records
  - No PHI fields on any record type
  - Thread-safety of SecurityRuleStore
  - All requirement fields exercised in tests
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.hipaa_security_rule import (
    AdministrativeSafeguardAssessment,
    PhysicalSafeguardAssessment,
    SecurityRuleAssessment,
    SecurityRuleAssessmentEngine,
    SecurityRuleReadinessReport,
    SecurityRuleStore,
    TechnicalSafeguardAssessment,
    SafeguardSpecResult,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_admin(
    assessment_id: str,
    *,
    all_true: bool = True,
    security_management_process: bool | None = None,
    assigned_security_officer: bool | None = None,
    workforce_security_established: bool | None = None,
    information_access_management: bool | None = None,
    security_awareness_training_program: bool | None = None,
    security_incident_procedures: bool | None = None,
    contingency_plan_evaluation: bool | None = None,
    assessed_at: str | None = None,
    assessed_by: str = "compliance-officer",
) -> AdministrativeSafeguardAssessment:
    """Factory for AdministrativeSafeguardAssessment with configurable fields."""
    if all_true:
        fields = dict(
            security_management_process=True,
            assigned_security_officer=True,
            workforce_security_established=True,
            information_access_management=True,
            security_awareness_training_program=True,
            security_incident_procedures=True,
            contingency_plan_evaluation=True,
        )
    else:
        fields = dict(
            security_management_process=security_management_process if security_management_process is not None else True,
            assigned_security_officer=assigned_security_officer if assigned_security_officer is not None else True,
            workforce_security_established=workforce_security_established if workforce_security_established is not None else True,
            information_access_management=information_access_management if information_access_management is not None else True,
            security_awareness_training_program=security_awareness_training_program if security_awareness_training_program is not None else True,
            security_incident_procedures=security_incident_procedures if security_incident_procedures is not None else True,
            contingency_plan_evaluation=contingency_plan_evaluation if contingency_plan_evaluation is not None else True,
        )
    return AdministrativeSafeguardAssessment(
        assessment_id=assessment_id,
        ucl_control_refs=("UCL-007", "UCL-013", "UCL-014", "UCL-011"),
        assessed_at=assessed_at or "2026-04-21T00:00:00Z",
        assessed_by=assessed_by,
        **fields,
    )


def _make_physical(
    assessment_id: str,
    *,
    all_true: bool = True,
    facility_access_controls_policy: bool | None = None,
    workstation_use_policy: bool | None = None,
    workstation_security_policy: bool | None = None,
    device_and_media_controls_policy: bool | None = None,
    assessed_at: str | None = None,
    assessed_by: str = "compliance-officer",
) -> PhysicalSafeguardAssessment:
    """Factory for PhysicalSafeguardAssessment with configurable fields."""
    if all_true:
        fields = dict(
            facility_access_controls_policy=True,
            workstation_use_policy=True,
            workstation_security_policy=True,
            device_and_media_controls_policy=True,
        )
    else:
        fields = dict(
            facility_access_controls_policy=facility_access_controls_policy if facility_access_controls_policy is not None else True,
            workstation_use_policy=workstation_use_policy if workstation_use_policy is not None else True,
            workstation_security_policy=workstation_security_policy if workstation_security_policy is not None else True,
            device_and_media_controls_policy=device_and_media_controls_policy if device_and_media_controls_policy is not None else True,
        )
    return PhysicalSafeguardAssessment(
        assessment_id=assessment_id,
        ucl_control_refs=("UCL-003",),
        assessed_at=assessed_at or "2026-04-21T00:00:00Z",
        assessed_by=assessed_by,
        **fields,
    )


def _make_technical(
    assessment_id: str,
    *,
    all_true: bool = True,
    access_control_required: bool | None = None,
    unique_user_identification: bool | None = None,
    emergency_access_procedure: bool | None = None,
    audit_controls_implemented: bool | None = None,
    integrity_controls_implemented: bool | None = None,
    transmission_security_implemented: bool | None = None,
    assessed_at: str | None = None,
    assessed_by: str = "compliance-officer",
) -> TechnicalSafeguardAssessment:
    """Factory for TechnicalSafeguardAssessment with configurable fields."""
    if all_true:
        fields = dict(
            access_control_required=True,
            unique_user_identification=True,
            emergency_access_procedure=True,
            audit_controls_implemented=True,
            integrity_controls_implemented=True,
            transmission_security_implemented=True,
        )
    else:
        fields = dict(
            access_control_required=access_control_required if access_control_required is not None else True,
            unique_user_identification=unique_user_identification if unique_user_identification is not None else True,
            emergency_access_procedure=emergency_access_procedure if emergency_access_procedure is not None else True,
            audit_controls_implemented=audit_controls_implemented if audit_controls_implemented is not None else True,
            integrity_controls_implemented=integrity_controls_implemented if integrity_controls_implemented is not None else True,
            transmission_security_implemented=transmission_security_implemented if transmission_security_implemented is not None else True,
        )
    return TechnicalSafeguardAssessment(
        assessment_id=assessment_id,
        ucl_control_refs=("UCL-003", "UCL-007", "UCL-008", "UCL-009", "UCL-010", "UCL-011", "UCL-014"),
        assessed_at=assessed_at or "2026-04-21T00:00:00Z",
        assessed_by=assessed_by,
        **fields,
    )


def _make_composite(
    assessment_id: str,
    system_id: str = "sys-001",
    admin: AdministrativeSafeguardAssessment | None = None,
    physical: PhysicalSafeguardAssessment | None = None,
    technical: TechnicalSafeguardAssessment | None = None,
    all_true: bool = True,
) -> SecurityRuleAssessment:
    """Factory for full SecurityRuleAssessment."""
    if admin is None:
        admin = _make_admin(assessment_id, all_true=all_true)
    if physical is None:
        physical = _make_physical(assessment_id, all_true=all_true)
    if technical is None:
        technical = _make_technical(assessment_id, all_true=all_true)
    return SecurityRuleAssessment(
        assessment_id=assessment_id,
        system_id=system_id,
        administrative=admin,
        physical=physical,
        technical=technical,
        framework_id="HIPAA-AI",
        assessed_at="2026-04-21T00:00:00Z",
    )


def _make_engine_and_store() -> tuple[SecurityRuleAssessmentEngine, SecurityRuleStore]:
    store = SecurityRuleStore()
    engine = SecurityRuleAssessmentEngine(store)
    return engine, store


# ---------------------------------------------------------------------------
# Happy-path composite assessment
# ---------------------------------------------------------------------------

class TestHappyPathCompositeAssessment:

    def test_all_safeguards_true_is_ready_true(self) -> None:
        engine, _ = _make_engine_and_store()
        assessment = _make_composite(" assess-001", all_true=True)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.is_ready is True
        assert report.administrative_result.passed is True
        assert report.physical_result.passed is True
        assert report.technical_result.passed is True

    def test_report_contains_assessment_id_and_system_id(self) -> None:
        engine, _ = _make_engine_and_store()
        assessment = _make_composite("assess-002", system_id="sys-pper")
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.assessment_id == "assess-002"
        assert report.system_id == "sys-pper"

    def test_report_evaluated_at_is_iso8601(self) -> None:
        engine, _ = _make_engine_and_store()
        assessment = _make_composite("assess-003")
        report = engine.evaluate_security_rule_compliance(assessment)

        # Should be parseable as ISO8601
        datetime.fromisoformat(report.evaluated_at)
        assert "T" in report.evaluated_at

    def test_framework_id_hippi_ai(self) -> None:
        engine, _ = _make_engine_and_store()
        assessment = _make_composite("assess-004")
        assert assessment.framework_id == "HIPAA-AI"

    def test_requirements_met_counts_all_satisfied(self) -> None:
        engine, _ = _make_engine_and_store()
        assessment = _make_composite("assess-005")
        report = engine.evaluate_security_rule_compliance(assessment)

        # Administrative: 7 fields
        assert report.administrative_result.requirements_met == 7
        assert report.administrative_result.requirements_total == 7
        # Physical: 4 fields
        assert report.physical_result.requirements_met == 4
        assert report.physical_result.requirements_total == 4
        # Technical: 6 fields
        assert report.technical_result.requirements_met == 6
        assert report.technical_result.requirements_total == 6

    def test_overall_summary_indicates_ready(self) -> None:
        engine, _ = _make_engine_and_store()
        assessment = _make_composite("assess-006")
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.is_ready is True
        assert "ready" in report.overall_summary.lower()


# ---------------------------------------------------------------------------
# Administrative safeguard gap
# ---------------------------------------------------------------------------

class TestAdministrativeSafeguardGap:

    def test_security_management_process_false_causes_admin_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        admin = _make_admin("assess-101", all_true=False, security_management_process=False)
        assessment = _make_composite("assess-100", admin=admin)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.administrative_result.passed is False
        assert report.is_ready is False
        errors = report.administrative_result.errors
        assert any("security_management_process" in e for e in errors)

    def test_assigned_security_officer_false_causes_admin_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        admin = _make_admin("assess-102", all_true=False, assigned_security_officer=False)
        assessment = _make_composite("assess-100", admin=admin)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.administrative_result.passed is False
        assert any("assigned_security_officer" in e for e in report.administrative_result.errors)

    def test_workforce_security_established_false_causes_admin_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        admin = _make_admin("assess-103", all_true=False, workforce_security_established=False)
        assessment = _make_composite("assess-100", admin=admin)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.administrative_result.passed is False
        assert any("workforce_security_established" in e for e in report.administrative_result.errors)

    def test_information_access_management_false_causes_admin_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        admin = _make_admin("assess-104", all_true=False, information_access_management=False)
        assessment = _make_composite("assess-100", admin=admin)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.administrative_result.passed is False
        assert any("information_access_management" in e for e in report.administrative_result.errors)

    def test_security_awareness_training_program_false_causes_admin_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        admin = _make_admin("assess-105", all_true=False, security_awareness_training_program=False)
        assessment = _make_composite("assess-100", admin=admin)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.administrative_result.passed is False
        assert any("security_awareness_training_program" in e for e in report.administrative_result.errors)

    def test_security_incident_procedures_false_causes_admin_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        admin = _make_admin("assess-106", all_true=False, security_incident_procedures=False)
        assessment = _make_composite("assess-100", admin=admin)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.administrative_result.passed is False
        assert any("security_incident_procedures" in e for e in report.administrative_result.errors)

    def test_contingency_plan_evaluation_false_causes_admin_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        admin = _make_admin("assess-107", all_true=False, contingency_plan_evaluation=False)
        assessment = _make_composite("assess-100", admin=admin)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.administrative_result.passed is False
        assert any("contingency_plan_evaluation" in e for e in report.administrative_result.errors)

    def test_admin_ucl_control_refs_include_correct_controls(self) -> None:
        admin = _make_admin("assess-108")
        assert "UCL-007" in admin.ucl_control_refs
        assert "UCL-013" in admin.ucl_control_refs
        assert "UCL-014" in admin.ucl_control_refs
        assert "UCL-011" in admin.ucl_control_refs


# ---------------------------------------------------------------------------
# Physical safeguard gap
# ---------------------------------------------------------------------------

class TestPhysicalSafeguardGap:

    def test_facility_access_controls_policy_false_causes_physical_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        physical = _make_physical("assess-201", all_true=False, facility_access_controls_policy=False)
        assessment = _make_composite("assess-200", physical=physical)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.physical_result.passed is False
        assert report.is_ready is False
        assert any("facility_access_controls_policy" in e for e in report.physical_result.errors)

    def test_workstation_use_policy_false_causes_physical_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        physical = _make_physical("assess-202", all_true=False, workstation_use_policy=False)
        assessment = _make_composite("assess-200", physical=physical)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.physical_result.passed is False
        assert any("workstation_use_policy" in e for e in report.physical_result.errors)

    def test_workstation_security_policy_false_causes_physical_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        physical = _make_physical("assess-203", all_true=False, workstation_security_policy=False)
        assessment = _make_composite("assess-200", physical=physical)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.physical_result.passed is False
        assert any("workstation_security_policy" in e for e in report.physical_result.errors)

    def test_device_and_media_controls_policy_false_causes_physical_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        physical = _make_physical("assess-204", all_true=False, device_and_media_controls_policy=False)
        assessment = _make_composite("assess-200", physical=physical)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.physical_result.passed is False
        assert any("device_and_media_controls_policy" in e for e in report.physical_result.errors)

    def test_physical_ucl_control_refs_include_ucl_003(self) -> None:
        physical = _make_physical("assess-205")
        assert "UCL-003" in physical.ucl_control_refs


# ---------------------------------------------------------------------------
# Technical safeguard gap
# ---------------------------------------------------------------------------

class TestTechnicalSafeguardGap:

    def test_access_control_required_false_causes_technical_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        technical = _make_technical("assess-301", all_true=False, access_control_required=False)
        assessment = _make_composite("assess-300", technical=technical)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.technical_result.passed is False
        assert report.is_ready is False
        assert any("access_control_required" in e for e in report.technical_result.errors)

    def test_unique_user_identification_false_causes_technical_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        technical = _make_technical("assess-302", all_true=False, unique_user_identification=False)
        assessment = _make_composite("assess-300", technical=technical)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.technical_result.passed is False
        assert any("unique_user_identification" in e for e in report.technical_result.errors)

    def test_emergency_access_procedure_false_causes_technical_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        technical = _make_technical("assess-303", all_true=False, emergency_access_procedure=False)
        assessment = _make_composite("assess-300", technical=technical)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.technical_result.passed is False
        assert any("emergency_access_procedure" in e for e in report.technical_result.errors)

    def test_audit_controls_implemented_false_causes_technical_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        technical = _make_technical("assess-304", all_true=False, audit_controls_implemented=False)
        assessment = _make_composite("assess-300", technical=technical)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.technical_result.passed is False
        assert any("audit_controls_implemented" in e for e in report.technical_result.errors)
        # UCL-014 traceability
        assert "UCL-014" in technical.ucl_control_refs

    def test_integrity_controls_implemented_false_causes_technical_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        technical = _make_technical("assess-305", all_true=False, integrity_controls_implemented=False)
        assessment = _make_composite("assess-300", technical=technical)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.technical_result.passed is False
        assert any("integrity_controls_implemented" in e for e in report.technical_result.errors)

    def test_transmission_security_implemented_false_causes_technical_fail(self) -> None:
        engine, _ = _make_engine_and_store()
        technical = _make_technical("assess-306", all_true=False, transmission_security_implemented=False)
        assessment = _make_composite("assess-300", technical=technical)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.technical_result.passed is False
        assert any("transmission_security_implemented" in e for e in report.technical_result.errors)

    def test_technical_ucl_control_refs_complete(self) -> None:
        technical = _make_technical("assess-307")
        for ref in ("UCL-003", "UCL-007", "UCL-008", "UCL-009", "UCL-010", "UCL-011", "UCL-014"):
            assert ref in technical.ucl_control_refs


# ---------------------------------------------------------------------------
# Overall is_ready requires all three
# ---------------------------------------------------------------------------

class TestIsReadyRequiresAllThree:

    def test_admin_fail_yields_is_ready_false(self) -> None:
        engine, _ = _make_engine_and_store()
        admin = _make_admin("assess-401", all_true=False, security_management_process=False)
        assessment = _make_composite("assess-400", admin=admin)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.is_ready is False
        assert report.administrative_result.passed is False
        assert report.physical_result.passed is True
        assert report.technical_result.passed is True

    def test_physical_fail_yields_is_ready_false(self) -> None:
        engine, _ = _make_engine_and_store()
        physical = _make_physical("assess-402", all_true=False, workstation_use_policy=False)
        assessment = _make_composite("assess-400", physical=physical)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.is_ready is False
        assert report.administrative_result.passed is True
        assert report.physical_result.passed is False
        assert report.technical_result.passed is True

    def test_technical_fail_yields_is_ready_false(self) -> None:
        engine, _ = _make_engine_and_store()
        technical = _make_technical("assess-403", all_true=False, audit_controls_implemented=False)
        assessment = _make_composite("assess-400", technical=technical)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.is_ready is False
        assert report.administrative_result.passed is True
        assert report.physical_result.passed is True
        assert report.technical_result.passed is False

    def test_two_categories_fail_yields_is_ready_false(self) -> None:
        engine, _ = _make_engine_and_store()
        admin = _make_admin("assess-404", all_true=False, security_management_process=False)
        technical = _make_technical("assess-404", all_true=False, audit_controls_implemented=False)
        assessment = _make_composite("assess-400", admin=admin, technical=technical)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.is_ready is False
        assert "administrative" in report.overall_summary
        assert "technical" in report.overall_summary

    def test_all_three_pass_yields_is_ready_true(self) -> None:
        engine, _ = _make_engine_and_store()
        admin = _make_admin("assess-405", all_true=True)
        physical = _make_physical("assess-405", all_true=True)
        technical = _make_technical("assess-405", all_true=True)
        assessment = _make_composite("assess-400", admin=admin, physical=physical, technical=technical)
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.is_ready is True
        assert "ready" in report.overall_summary.lower()


# ---------------------------------------------------------------------------
# Store retrieval
# ---------------------------------------------------------------------------

class TestStoreRetrieval:

    def test_save_assessment_and_retrieve(self) -> None:
        engine, store = _make_engine_and_store()
        assessment = _make_composite("assess-501")
        engine.evaluate_security_rule_compliance(assessment)

        retrieved = store.get_assessment("assess-501")
        assert retrieved.assessment_id == "assess-501"
        assert retrieved.system_id == assessment.system_id

    def test_save_report_and_retrieve(self) -> None:
        engine, store = _make_engine_and_store()
        assessment = _make_composite("assess-502")
        report = engine.evaluate_security_rule_compliance(assessment)

        retrieved = store.get_report("assess-502")
        assert retrieved.assessment_id == "assess-502"
        assert retrieved.is_ready == report.is_ready

    def test_get_assessment_unknown_raises_keyerror(self) -> None:
        _, store = _make_engine_and_store()
        with pytest.raises(KeyError):
            store.get_assessment("nonexistent")

    def test_get_report_unknown_raises_keyerror(self) -> None:
        _, store = _make_engine_and_store()
        with pytest.raises(KeyError):
            store.get_report("nonexistent")

    def test_list_assessments_returns_all(self) -> None:
        engine, store = _make_engine_and_store()
        for i in range(3):
            assessment = _make_composite(f"assess-50{i}")
            engine.evaluate_security_rule_compliance(assessment)

        listings = store.list_assessments()
        assert len(listings) == 3
        ids = {a.assessment_id for a in listings}
        assert ids == {"assess-500", "assess-501", "assess-502"}

    def test_list_reports_returns_all(self) -> None:
        engine, store = _make_engine_and_store()
        for i in range(3):
            assessment = _make_composite(f"assess-60{i}")
            engine.evaluate_security_rule_compliance(assessment)

        listings = store.list_reports()
        assert len(listings) == 3

    def test_get_readiness_report_via_engine(self) -> None:
        engine, _ = _make_engine_and_store()
        assessment = _make_composite("assess-503")
        engine.evaluate_security_rule_compliance(assessment)

        report = engine.get_readiness_report("assess-503")
        assert report.assessment_id == "assess-503"


# ---------------------------------------------------------------------------
# SafeguardSpecResult field completeness
# ---------------------------------------------------------------------------

class TestSafeguardSpecResultFields:

    def test_administrative_result_fields_complete(self) -> None:
        engine, _ = _make_engine_and_store()
        admin = _make_admin("assess-701", all_true=False, security_management_process=False)
        assessment = _make_composite("assess-700", admin=admin)
        report = engine.evaluate_security_rule_compliance(assessment)
        result = report.administrative_result

        assert result.category == "administrative"
        assert result.spec_ref == "§164.308"
        assert result.requirements_total == 7
        assert result.requirements_met == 6  # one failure
        assert result.passed is False
        assert len(result.errors) == 1

    def test_physical_result_fields_complete(self) -> None:
        engine, _ = _make_engine_and_store()
        physical = _make_physical("assess-702", all_true=False, workstation_use_policy=False)
        assessment = _make_composite("assess-700", physical=physical)
        report = engine.evaluate_security_rule_compliance(assessment)
        result = report.physical_result

        assert result.category == "physical"
        assert result.spec_ref == "§164.310"
        assert result.requirements_total == 4
        assert result.requirements_met == 3
        assert result.passed is False
        assert len(result.errors) == 1

    def test_technical_result_fields_complete(self) -> None:
        engine, _ = _make_engine_and_store()
        technical = _make_technical("assess-703", all_true=False, audit_controls_implemented=False)
        assessment = _make_composite("assess-700", technical=technical)
        report = engine.evaluate_security_rule_compliance(assessment)
        result = report.technical_result

        assert result.category == "technical"
        assert result.spec_ref == "§164.312"
        assert result.requirements_total == 6
        assert result.requirements_met == 5
        assert result.passed is False
        assert len(result.errors) == 1


# ---------------------------------------------------------------------------
# SecurityRuleReadinessReport field completeness
# ---------------------------------------------------------------------------

class TestReadinessReportFieldsComplete:

    def test_report_contains_all_required_fields(self) -> None:
        engine, _ = _make_engine_and_store()
        assessment = _make_composite("assess-801")
        report = engine.evaluate_security_rule_compliance(assessment)

        assert report.assessment_id
        assert report.system_id
        assert report.evaluated_at
        assert report.administrative_result
        assert report.physical_result
        assert report.technical_result
        assert isinstance(report.is_ready, bool)
        assert report.overall_summary


# ---------------------------------------------------------------------------
# No PHI fields
# ---------------------------------------------------------------------------

class TestNoPHIFields:

    def test_composite_assessment_has_no_phi_fields(self) -> None:
        assessment = _make_composite("assess-901")
        d = {
            "assessment_id": assessment.assessment_id,
            "system_id": assessment.system_id,
            "framework_id": assessment.framework_id,
            "assessed_at": assessment.assessed_at,
        }
        for val in d.values():
            assert "phi" not in str(val).lower()
            assert "ssn" not in str(val).lower()
            assert "dob" not in str(val).lower()

    def test_readiness_report_has_no_phi_fields(self) -> None:
        engine, _ = _make_engine_and_store()
        assessment = _make_composite("assess-902")
        report = engine.evaluate_security_rule_compliance(assessment)
        d = {
            "assessment_id": report.assessment_id,
            "system_id": report.system_id,
            "evaluated_at": report.evaluated_at,
            "overall_summary": report.overall_summary,
        }
        for val in d.values():
            assert "phi" not in str(val).lower()
            assert "ssn" not in str(val).lower()
            assert "dob" not in str(val).lower()

    def test_assessed_by_is_role_not_name(self) -> None:
        admin = _make_admin("assess-903")
        assert admin.assessed_by in ("compliance-officer", "role-admin")


# ---------------------------------------------------------------------------
# Thread-safety
# ---------------------------------------------------------------------------

class TestStoreThreadSafety:

    def test_concurrent_assessment_saves(self) -> None:
        store = SecurityRuleStore()
        n = 50

        def write(i: int) -> None:
            assessment = _make_composite(f"assess-thr-{i}")
            store.save_assessment(assessment)

        threads = [threading.Thread(target=write, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(store.list_assessments()) == n

    def test_concurrent_report_saves(self) -> None:
        store = SecurityRuleStore()
        n = 50

        def write(i: int) -> None:
            assessment = _make_composite(f"assess-rpt-{i}")
            report = SecurityRuleReadinessReport(
                assessment_id=f"assess-rpt-{i}",
                system_id="sys-thread",
                evaluated_at=datetime.now(timezone.utc).isoformat(),
                administrative_result=SafeguardSpecResult(
                    category="administrative",
                    spec_ref="§164.308",
                    requirements_met=7,
                    requirements_total=7,
                    passed=True,
                    errors=(),
                ),
                physical_result=SafeguardSpecResult(
                    category="physical",
                    spec_ref="§164.310",
                    requirements_met=4,
                    requirements_total=4,
                    passed=True,
                    errors=(),
                ),
                technical_result=SafeguardSpecResult(
                    category="technical",
                    spec_ref="§164.312",
                    requirements_met=6,
                    requirements_total=6,
                    passed=True,
                    errors=(),
                ),
                is_ready=True,
                overall_summary="Thread test.",
            )
            store.save_assessment(assessment)
            store.save_report(report)

        threads = [threading.Thread(target=write, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(store.list_assessments()) == n
        assert len(store.list_reports()) == n
