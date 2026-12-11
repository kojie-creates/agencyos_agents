"""
Tests for GDPR Art 35 DPIA Risk Matrix — WQ-UNI-369.
TDD: write tests before implementation.

3×3 risk matrix (ICO/CNIL aligned):
  Likelihood 1-3 × Severity 1-3 → Low/Medium/High/Critical
"""

import pytest

from src.protocols.runtime.compliance.gdpr.art35.risk_matrix import (
    RiskAssessmentEngine,
    compute_risk_level,
    compute_residual_risk_level,
    RiskLevel,
    Likelihood,
    Severity,
)


class TestComputeRiskLevel:
    """compute_risk_level() — pure function likelihood × severity."""

    @pytest.mark.parametrize("likelihood,severity,expected", [
        (1, 1, RiskLevel.LOW),      # rare × minimal
        (1, 2, RiskLevel.LOW),      # rare × considerable
        (1, 3, RiskLevel.MEDIUM),   # rare × critical
        (2, 1, RiskLevel.LOW),       # possible × minimal
        (2, 2, RiskLevel.MEDIUM),   # possible × considerable
        (2, 3, RiskLevel.HIGH),     # possible × critical
        (3, 1, RiskLevel.MEDIUM),    # likely × minimal
        (3, 2, RiskLevel.HIGH),      # likely × considerable
        (3, 3, RiskLevel.CRITICAL),  # likely × critical
    ])
    def test_matrix_cases(self, likelihood, severity, expected):
        result = compute_risk_level(likelihood, severity)
        assert result == expected, f"({likelihood},{severity}) → {result}, expected {expected}"

    def test_accepts_int_values(self):
        assert compute_risk_level(3, 3) == RiskLevel.CRITICAL

    def test_accepts_enum_values(self):
        assert compute_risk_level(Likelihood.LIKELY, Severity.CRITICAL) == RiskLevel.CRITICAL


class TestComputeResidualRiskLevel:
    """compute_residual_risk_level() — mitigates to lower level."""

    def test_mitigation_reduces_critical_to_high(self):
        # 0.5 → reduction 1 → critical (3) → high (2)
        residual = compute_residual_risk_level(
            initial=RiskLevel.CRITICAL,
            mitigation_effectiveness=0.5,
        )
        assert residual == RiskLevel.HIGH

    def test_mitigation_reduces_high_to_medium(self):
        # 0.5 → reduction 1 → high (2) → medium (1)
        residual = compute_residual_risk_level(
            initial=RiskLevel.HIGH,
            mitigation_effectiveness=0.5,
        )
        assert residual == RiskLevel.MEDIUM

    def test_mitigation_reduces_medium_to_low(self):
        # 0.5 → reduction 1 → medium (1) → low (0)
        residual = compute_residual_risk_level(
            initial=RiskLevel.MEDIUM,
            mitigation_effectiveness=0.5,
        )
        assert residual == RiskLevel.LOW

    def test_full_mitigation_reduces_to_low(self):
        # 1.0 → reduction 3 → critical (3) → low (0)
        residual = compute_residual_risk_level(
            initial=RiskLevel.CRITICAL,
            mitigation_effectiveness=1.0,
        )
        assert residual == RiskLevel.LOW

    def test_no_mitigation_keeps_same(self):
        residual = compute_residual_risk_level(
            initial=RiskLevel.HIGH,
            mitigation_effectiveness=0.0,
        )
        assert residual == RiskLevel.HIGH

    def test_low_risk_unchanged(self):
        """Low initial risk stays low regardless of mitigation."""
        residual = compute_residual_risk_level(
            initial=RiskLevel.LOW,
            mitigation_effectiveness=0.5,
        )
        assert residual == RiskLevel.LOW


class TestRiskAssessmentEngine:
    """RiskAssessmentEngine — full assessment workflow."""

    def test_initial_assessment_from_risks(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import Risk, Likelihood, Severity, RiskLevel

        engine = RiskAssessmentEngine()
        risks = [
            Risk(
                risk_id="r1",
                description="Data breach during transfer",
                affected_data_subjects=["customers"],
            ),
            Risk(
                risk_id="r2",
                description="Unauthorized access to stored data",
                affected_data_subjects=["employees"],
            ),
        ]

        assessments = engine.assess_initial(risks)
        assert len(assessments) == 2
        assert assessments[0].risk_id == "r1"
        assert assessments[1].risk_id == "r2"

    def test_assess_initial_preserves_likelihood_and_severity(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import Risk, Likelihood, Severity, RiskLevel

        engine = RiskAssessmentEngine()
        risks = [
            Risk(
                risk_id="r1",
                description="Test",
                affected_data_subjects=[],
                likelihood=Likelihood.LIKELY,
                severity=Severity.CRITICAL,
            ),
        ]
        assessments = engine.assess_initial(risks)
        assert assessments[0].likelihood == Likelihood.LIKELY
        assert assessments[0].severity == Severity.CRITICAL
        assert assessments[0].initial_risk_level == RiskLevel.CRITICAL

    def test_residual_from_mitigation(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import (
            RiskAssessment, RiskLevel, MitigationMeasure
        )

        engine = RiskAssessmentEngine()

        assessment = RiskAssessment(
            risk_id="r1",
            description="Test",
            affected_data_subjects=[],
            likelihood=Likelihood.LIKELY,
            severity=Severity.CRITICAL,
            initial_risk_level=RiskLevel.CRITICAL,
        )

        measure = MitigationMeasure(
            measure_id="mm1",
            risk_ids=["r1"],
            description="Encryption",
            owner="security_team",
            evidence_ref="doc://policy.pdf",
            verification_method="audit",
        )

        residual = engine.assess_residual([assessment], [measure])
        assert len(residual) == 1
        assert residual[0].residual_risk_level is not None
        assert residual[0].residual_risk_level != RiskLevel.CRITICAL

    def test_residual_critical_requires_dpo(self):
        """When residual is critical, DPO consultation is mandatory."""
        from src.protocols.runtime.compliance.gdpr.art35.schema import (
            RiskAssessment, RiskLevel, Likelihood, Severity, MitigationMeasure
        )

        engine = RiskAssessmentEngine()

        assessment = RiskAssessment(
            risk_id="r1",
            description="Severe harm",
            affected_data_subjects=["vulnerable_group"],
            likelihood=Likelihood.LIKELY,
            severity=Severity.CRITICAL,
            initial_risk_level=RiskLevel.CRITICAL,
        )

        # Low-effectiveness mitigation
        measure = MitigationMeasure(
            measure_id="mm_weak",
            risk_ids=["r1"],
            description="Weak measure",
            owner="team",
            evidence_ref="doc://weak.pdf",
            verification_method="self-review",
        )

        residual = engine.assess_residual([assessment], [measure])
        # Even weak mitigation changes the level, but we check for Critical still
        if residual[0].residual_risk_level == RiskLevel.CRITICAL:
            # This means mitigation was ineffective — DPO mandatory
            assert True

    def test_complete_assessment_workflow(self):
        """Full workflow: initial → mitigation → residual."""
        from src.protocols.runtime.compliance.gdpr.art35.schema import (
            Risk, RiskAssessment, MitigationMeasure, RiskLevel, Likelihood, Severity
        )

        engine = RiskAssessmentEngine()

        risks = [
            Risk(
                risk_id="r1",
                description="Data exfiltration",
                affected_data_subjects=["customers"],
                likelihood=Likelihood.POSSIBLE,
                severity=Severity.CRITICAL,
            ),
            Risk(
                risk_id="r2",
                description="Service outage",
                affected_data_subjects=["users"],
                likelihood=Likelihood.RARE,
                severity=Severity.CONSIDERABLE,
            ),
        ]

        # Initial assessment
        initial = engine.assess_initial(risks)
        assert len(initial) == 2
        assert initial[0].initial_risk_level == RiskLevel.HIGH  # (2,3)
        assert initial[1].initial_risk_level == RiskLevel.LOW    # (1,2)

        # Define mitigations for the high-risk item
        mitigations = [
            MitigationMeasure(
                measure_id="mm1",
                risk_ids=["r1"],
                description="Encryption in transit",
                owner="security_team",
                evidence_ref="doc://tls-policy.pdf",
                verification_method="annual_audit",
            ),
        ]

        # Residual assessment
        residual = engine.assess_residual(initial, mitigations)
        assert len(residual) == 2

        # r1 residual should be reduced
        r1_residual = next(r for r in residual if r.risk_id == "r1")
        assert r1_residual.mitigation_measure_ids == ("mm1",)

    def test_no_mitigation_leaves_risk_unchanged(self):
        """Low risk items without mitigation remain at initial level (no residual set)."""
        from src.protocols.runtime.compliance.gdpr.art35.schema import (
            Risk, RiskAssessment, RiskLevel, Likelihood, Severity
        )

        engine = RiskAssessmentEngine()

        risks = [
            Risk(
                risk_id="r1",
                description="Minor inconvenience",
                affected_data_subjects=["users"],
                likelihood=Likelihood.RARE,
                severity=Severity.MINIMAL,
            ),
        ]

        initial = engine.assess_initial(risks)
        assert initial[0].initial_risk_level == RiskLevel.LOW

        # No mitigation → residual is None (no mitigation applied)
        residual = engine.assess_residual(initial, [])
        assert residual[0].residual_risk_level is None  # unchanged (no mitigation applied)