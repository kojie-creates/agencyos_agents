"""
WQ-UNI-3083 — FedRAMP schema tests.

Verifies:
1. Enum values are correct and match expected strings.
2. Frozen dataclass instantiation and immutability.
3. to_dict() round-trip on all dataclasses.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.fedramp.schema import (
    FedRAMPAssessmentResult,
    FedRAMPBaseline,
    FedRAMPBaselineProfile,
    FedRAMPControl,
    FedRAMPControlFamily,
    FedRAMPControlStatus,
    FedRAMPCrossReference,
    FedRAMPPackageType,
)


class TestFedRAMPPackageType:
    """Test FedRAMPPackageType enum."""

    def test_values(self) -> None:
        assert FedRAMPPackageType.READINESS_ASSESSMENT.value == "readiness_assessment"
        assert FedRAMPPackageType.PROVISIONAL_AUTHORIZATION.value == "provisional_authorization"
        assert FedRAMPPackageType.AGENCY_AUTHORIZATION.value == "agency_authorization"
        assert FedRAMPPackageType.CONTINUOUS_MONITORING.value == "continuous_monitoring"

    def test_members_count(self) -> None:
        assert len(FedRAMPPackageType) == 4


class TestFedRAMPBaseline:
    """Test FedRAMPBaseline enum."""

    def test_values(self) -> None:
        assert FedRAMPBaseline.LOW.value == "low"
        assert FedRAMPBaseline.MODERATE.value == "moderate"
        assert FedRAMPBaseline.HIGH.value == "high"

    def test_members_count(self) -> None:
        assert len(FedRAMPBaseline) == 3


class TestFedRAMPControlStatus:
    """Test FedRAMPControlStatus enum."""

    def test_values(self) -> None:
        assert FedRAMPControlStatus.SATISFIED.value == "satisfied"
        assert FedRAMPControlStatus.NOT_SATISFIED.value == "not_satisfied"
        assert FedRAMPControlStatus.PARTIALLY_SATISFIED.value == "partially_satisfied"
        assert FedRAMPControlStatus.NOT_APPLICABLE.value == "not_applicable"
        assert FedRAMPControlStatus.NOT_ASSESSED.value == "not_assessed"
        assert FedRAMPControlStatus.INHERITED.value == "inherited"
        assert FedRAMPControlStatus.PLANNED.value == "planned"

    def test_members_count(self) -> None:
        assert len(FedRAMPControlStatus) == 7


class TestFedRAMPControlFamily:
    """Test FedRAMPControlFamily enum."""

    def test_values(self) -> None:
        assert FedRAMPControlFamily.AC.value == "Access Control"
        assert FedRAMPControlFamily.SI.value == "System and Information Integrity"
        assert FedRAMPControlFamily.SR.value == "Supply Chain Risk Management"

    def test_all_20_families_present(self) -> None:
        families = set(FedRAMPControlFamily)
        expected_titles = {
            "Access Control",
            "Awareness and Training",
            "Audit and Accountability",
            "Assessment, Authorization, and Monitoring",
            "Configuration Management",
            "Contingency Planning",
            "Identification and Authentication",
            "Incident Response",
            "Maintenance",
            "Media Protection",
            "Physical and Environmental Protection",
            "Planning",
            "Program Management",
            "Personnel Security",
            "Personally Identifiable Information Processing and Transparency",
            "Risk Assessment",
            "System and Services Acquisition",
            "System and Communications Protection",
            "System and Information Integrity",
            "Supply Chain Risk Management",
        }
        titles = {f.value for f in families}
        assert titles == expected_titles

    def test_members_count(self) -> None:
        assert len(FedRAMPControlFamily) == 20


class TestFedRAMPControl:
    """Test FedRAMPControl frozen dataclass."""

    def test_instantiation(self) -> None:
        ctrl = FedRAMPControl(
            control_id="AC-1",
            family=FedRAMPControlFamily.AC,
            title="Access Control Policy and Procedures",
            description="Test description",
            baseline_low=True,
            baseline_moderate=True,
            baseline_high=True,
        )
        assert ctrl.control_id == "AC-1"
        assert ctrl.family == FedRAMPControlFamily.AC
        assert ctrl.title == "Access Control Policy and Procedures"
        assert ctrl.description == "Test description"
        assert ctrl.baseline_low is True
        assert ctrl.baseline_moderate is True
        assert ctrl.baseline_high is True
        assert ctrl.fedramp_enhancement is False
        assert ctrl.enhancement_notes == ""

    def test_immutable(self) -> None:
        ctrl = FedRAMPControl(
            control_id="AC-1",
            family=FedRAMPControlFamily.AC,
            title="Test",
            description="Test",
            baseline_low=True,
            baseline_moderate=False,
            baseline_high=False,
        )
        with pytest.raises(AttributeError):
            ctrl.control_id = "AC-2"  # type: ignore[misc]

    def test_to_dict(self) -> None:
        ctrl = FedRAMPControl(
            control_id="AC-1",
            family=FedRAMPControlFamily.AC,
            title="Access Control Policy",
            description="Test description",
            baseline_low=True,
            baseline_moderate=True,
            baseline_high=True,
            fedramp_enhancement=True,
            enhancement_notes="90-day review required.",
        )
        d = ctrl.to_dict()
        assert d["control_id"] == "AC-1"
        assert d["family"] == "Access Control"
        assert d["title"] == "Access Control Policy"
        assert d["baseline_low"] is True
        assert d["baseline_moderate"] is True
        assert d["baseline_high"] is True
        assert d["fedramp_enhancement"] is True
        assert d["enhancement_notes"] == "90-day review required."

    def test_enhancement_defaults(self) -> None:
        """fedramp_enhancement and enhancement_notes have sensible defaults."""
        ctrl = FedRAMPControl(
            control_id="CM-1",
            family=FedRAMPControlFamily.CM,
            title="CM Policy",
            description="Test",
            baseline_low=True,
            baseline_moderate=True,
            baseline_high=True,
        )
        assert ctrl.fedramp_enhancement is False
        assert ctrl.enhancement_notes == ""


class TestFedRAMPCrossReference:
    """Test FedRAMPCrossReference frozen dataclass."""

    def test_instantiation(self) -> None:
        ref = FedRAMPCrossReference(
            source_control_id="AC-2",
            target_framework="SOC_2",
            target_control_id="CC6.1",
            mapping_notes="Account management maps to logical access.",
        )
        assert ref.source_control_id == "AC-2"
        assert ref.target_framework == "SOC_2"
        assert ref.target_control_id == "CC6.1"
        assert ref.mapping_notes == "Account management maps to logical access."

    def test_immutable(self) -> None:
        ref = FedRAMPCrossReference(
            source_control_id="AC-1",
            target_framework="SOC_2",
            target_control_id="CC6.1",
        )
        with pytest.raises(AttributeError):
            ref.source_control_id = "AC-2"  # type: ignore[misc]

    def test_to_dict(self) -> None:
        ref = FedRAMPCrossReference(
            source_control_id="AC-2",
            target_framework="ISO_27001",
            target_control_id="A.9.1.1",
            mapping_notes="Access control policy.",
        )
        d = ref.to_dict()
        assert d["source_control_id"] == "AC-2"
        assert d["target_framework"] == "ISO_27001"
        assert d["target_control_id"] == "A.9.1.1"
        assert d["mapping_notes"] == "Access control policy."

    def test_empty_notes_default(self) -> None:
        ref = FedRAMPCrossReference(
            source_control_id="AC-1",
            target_framework="NIST_CSF",
            target_control_id="ID.GV-1",
        )
        assert ref.mapping_notes == ""


class TestFedRAMPBaselineProfile:
    """Test FedRAMPBaselineProfile frozen dataclass."""

    def test_instantiation(self) -> None:
        control = FedRAMPControl(
            control_id="AC-1",
            family=FedRAMPControlFamily.AC,
            title="Test",
            description="Test",
            baseline_low=True,
            baseline_moderate=True,
            baseline_high=True,
        )
        profile = FedRAMPBaselineProfile(
            baseline=FedRAMPBaseline.LOW,
            controls=(control,),
            control_count=1,
        )
        assert profile.baseline == FedRAMPBaseline.LOW
        assert len(profile.controls) == 1
        assert profile.control_count == 1


class TestFedRAMPAssessmentResult:
    """Test FedRAMPAssessmentResult frozen dataclass."""

    def test_instantiation(self) -> None:
        control = FedRAMPControl(
            control_id="AC-1",
            family=FedRAMPControlFamily.AC,
            title="Test",
            description="Test",
            baseline_low=True,
            baseline_moderate=True,
            baseline_high=True,
        )
        result = FedRAMPAssessmentResult(
            assessment_id="test-001",
            system_id="sys-001",
            package_type=FedRAMPPackageType.PROVISIONAL_AUTHORIZATION,
            baseline=FedRAMPBaseline.MODERATE,
            control_assessments=((control, FedRAMPControlStatus.SATISFIED),),
        )
        assert result.assessment_id == "test-001"
        assert result.system_id == "sys-001"
        assert result.package_type == FedRAMPPackageType.PROVISIONAL_AUTHORIZATION
        assert result.baseline == FedRAMPBaseline.MODERATE
        assert len(result.control_assessments) == 1
        assert result.overall_status == "not_assessed"
        assert result.provider_name == ""

    def test_immutable(self) -> None:
        result = FedRAMPAssessmentResult(
            assessment_id="test-001",
            system_id="sys-001",
            package_type=FedRAMPPackageType.CONTINUOUS_MONITORING,
            baseline=FedRAMPBaseline.HIGH,
            control_assessments=(),
        )
        with pytest.raises(AttributeError):
            result.assessment_id = "test-002"  # type: ignore[misc]
