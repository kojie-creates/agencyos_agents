"""
Tests for WQ-UNI-101 — CFPB Disparate Impact Testing.

Validates all success criteria defined in the ticket:
  - Disparate impact testing methodology defined
  - Protected class attributes enumerated (ProtectedClass enum)
  - Testing cadence specified (CADENCE_DAYS = 90)
  - Adverse impact findings trigger remediation path via control violation
    alerting ref (WQ-UNI-007 integration point)
  - Methodology references Decision Explanation Engine (WQ-UNI-005)
    via decision_explanation_ref field

Regulatory coverage validated:
  - CFPB Circular 2023-03
  - Regulation B §1002.6(b)
  - Four-fifths rule: adverse_impact_ratio < 0.80 triggers finding
"""

import pytest

from src.protocols.runtime.compliance.disparate_impact import (
    ADVERSE_IMPACT_THRESHOLD,
    CADENCE_DAYS,
    REGULATORY_REFS,
    DisparateImpactFinding,
    DisparateImpactInputError,
    DisparateImpactTestResult,
    GroupApprovalRate,
    ProtectedClass,
    run_disparate_impact_test,
)


# ---------------------------------------------------------------------------
# ProtectedClass enumeration — Regulation B §1002.6(b)
# ---------------------------------------------------------------------------

class TestProtectedClassEnum:
    def test_all_regulation_b_classes_present(self):
        """All nine Regulation B §1002.6(b) protected classes must be enumerable."""
        expected = {
            "race",
            "color",
            "religion",
            "national_origin",
            "sex",
            "marital_status",
            "age",
            "public_assistance_income",
            "exercise_of_ecoa_rights",
        }
        actual = {pc.value for pc in ProtectedClass}
        assert actual == expected

    def test_protected_class_is_string_enum(self):
        """ProtectedClass values must be strings for clean serialisation."""
        assert isinstance(ProtectedClass.RACE.value, str)
        assert isinstance(ProtectedClass.SEX.value, str)


# ---------------------------------------------------------------------------
# Constants — cadence and threshold
# ---------------------------------------------------------------------------

class TestConstants:
    def test_cadence_days_is_90(self):
        """Testing cadence must be quarterly (90 days) per SR 11-7."""
        assert CADENCE_DAYS == 90

    def test_adverse_impact_threshold_is_80_percent(self):
        """Four-fifths rule threshold must be 0.80."""
        assert ADVERSE_IMPACT_THRESHOLD == 0.80

    def test_regulatory_refs_include_cfpb_circular_2023_03(self):
        assert any("CFPB Circular 2023-03" in ref for ref in REGULATORY_REFS)

    def test_regulatory_refs_include_regulation_b(self):
        assert any("Regulation B" in ref for ref in REGULATORY_REFS)

    def test_regulatory_refs_include_ecoa(self):
        assert any("ECOA" in ref for ref in REGULATORY_REFS)


# ---------------------------------------------------------------------------
# GroupApprovalRate validation
# ---------------------------------------------------------------------------

class TestGroupApprovalRateValidation:
    def test_valid_group_rate(self):
        gr = GroupApprovalRate(group_label="sex:female", approval_rate=0.75, sample_size=100)
        assert gr.group_label == "sex:female"
        assert gr.approval_rate == 0.75
        assert gr.sample_size == 100

    def test_empty_group_label_raises(self):
        with pytest.raises(DisparateImpactInputError, match="group_label"):
            GroupApprovalRate(group_label="", approval_rate=0.75, sample_size=100)

    def test_approval_rate_below_zero_raises(self):
        with pytest.raises(DisparateImpactInputError, match="approval_rate"):
            GroupApprovalRate(group_label="race:A", approval_rate=-0.01, sample_size=50)

    def test_approval_rate_above_one_raises(self):
        with pytest.raises(DisparateImpactInputError, match="approval_rate"):
            GroupApprovalRate(group_label="race:A", approval_rate=1.01, sample_size=50)

    def test_approval_rate_boundary_zero(self):
        gr = GroupApprovalRate(group_label="race:A", approval_rate=0.0, sample_size=10)
        assert gr.approval_rate == 0.0

    def test_approval_rate_boundary_one(self):
        gr = GroupApprovalRate(group_label="race:A", approval_rate=1.0, sample_size=10)
        assert gr.approval_rate == 1.0

    def test_sample_size_zero_raises(self):
        with pytest.raises(DisparateImpactInputError, match="sample_size"):
            GroupApprovalRate(group_label="race:A", approval_rate=0.5, sample_size=0)

    def test_sample_size_negative_raises(self):
        with pytest.raises(DisparateImpactInputError, match="sample_size"):
            GroupApprovalRate(group_label="race:A", approval_rate=0.5, sample_size=-1)


# ---------------------------------------------------------------------------
# run_disparate_impact_test — no adverse impact (all groups above threshold)
# ---------------------------------------------------------------------------

class TestNoAdverseImpact:
    def _make_rates(self):
        return [
            GroupApprovalRate("sex:male", 0.80, 200),
            GroupApprovalRate("sex:female", 0.70, 180),
        ]

    def test_no_finding_when_all_above_threshold(self):
        # female rate / male rate = 0.70 / 0.80 = 0.875 > 0.80 → no finding
        result = run_disparate_impact_test(
            model_id="model_credit_v1",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.SEX,
            group_rates=self._make_rates(),
        )
        assert result.adverse_impact_detected is False
        assert len(result.findings) == 0

    def test_result_carries_correct_most_favored_group(self):
        result = run_disparate_impact_test(
            model_id="model_credit_v1",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.SEX,
            group_rates=self._make_rates(),
        )
        assert result.most_favored_group_label == "sex:male"
        assert result.most_favored_group_rate == 0.80

    def test_result_carries_cadence_days(self):
        result = run_disparate_impact_test(
            model_id="model_credit_v1",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.SEX,
            group_rates=self._make_rates(),
        )
        assert result.cadence_days == CADENCE_DAYS

    def test_result_carries_regulatory_refs(self):
        result = run_disparate_impact_test(
            model_id="model_credit_v1",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.SEX,
            group_rates=self._make_rates(),
        )
        assert "CFPB Circular 2023-03" in result.regulatory_refs

    def test_result_serialises_to_dict(self):
        result = run_disparate_impact_test(
            model_id="model_credit_v1",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.SEX,
            group_rates=self._make_rates(),
        )
        d = result.to_dict()
        assert d["model_id"] == "model_credit_v1"
        assert d["decision_type"] == "credit_approval"
        assert d["protected_class_dimension"] == "sex"
        assert d["adverse_impact_detected"] is False
        assert d["cadence_days"] == 90


# ---------------------------------------------------------------------------
# run_disparate_impact_test — adverse impact detected (below four-fifths rule)
# ---------------------------------------------------------------------------

class TestAdverseImpactDetected:
    def _make_rates_with_adverse(self):
        # race:Black: 0.60 / 0.90 = 0.667 < 0.80 → adverse finding
        return [
            GroupApprovalRate("race:white", 0.90, 300),
            GroupApprovalRate("race:Black", 0.60, 120),
            GroupApprovalRate("race:Hispanic", 0.75, 150),
        ]

    def test_adverse_impact_detected_flag(self):
        result = run_disparate_impact_test(
            model_id="credit_model_v2",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.RACE,
            group_rates=self._make_rates_with_adverse(),
        )
        assert result.adverse_impact_detected is True

    def test_finding_produced_for_affected_group(self):
        result = run_disparate_impact_test(
            model_id="credit_model_v2",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.RACE,
            group_rates=self._make_rates_with_adverse(),
        )
        affected_labels = [f.affected_group_label for f in result.findings]
        assert "race:Black" in affected_labels

    def test_finding_adverse_impact_ratio_correct(self):
        result = run_disparate_impact_test(
            model_id="credit_model_v2",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.RACE,
            group_rates=self._make_rates_with_adverse(),
        )
        black_findings = [
            f for f in result.findings if f.affected_group_label == "race:Black"
        ]
        assert len(black_findings) == 1
        ratio = black_findings[0].adverse_impact_ratio
        assert abs(ratio - (0.60 / 0.90)) < 1e-9

    def test_finding_remediation_required_is_true(self):
        result = run_disparate_impact_test(
            model_id="credit_model_v2",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.RACE,
            group_rates=self._make_rates_with_adverse(),
        )
        for finding in result.findings:
            assert finding.remediation_required is True

    def test_finding_carries_control_violation_ref(self):
        """Findings must carry a control_violation_ref for WQ-UNI-007 routing."""
        result = run_disparate_impact_test(
            model_id="credit_model_v2",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.RACE,
            group_rates=self._make_rates_with_adverse(),
        )
        for finding in result.findings:
            assert finding.control_violation_ref
            assert "CFPB-DI-" in finding.control_violation_ref

    def test_no_finding_for_group_above_threshold(self):
        # race:Hispanic: 0.75 / 0.90 = 0.833 > 0.80 → no finding
        result = run_disparate_impact_test(
            model_id="credit_model_v2",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.RACE,
            group_rates=self._make_rates_with_adverse(),
        )
        hispanic_findings = [
            f for f in result.findings if f.affected_group_label == "race:Hispanic"
        ]
        assert len(hispanic_findings) == 0

    def test_most_favored_group_never_in_findings(self):
        result = run_disparate_impact_test(
            model_id="credit_model_v2",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.RACE,
            group_rates=self._make_rates_with_adverse(),
        )
        for finding in result.findings:
            assert finding.affected_group_label != result.most_favored_group_label

    def test_finding_carries_regulatory_refs(self):
        result = run_disparate_impact_test(
            model_id="credit_model_v2",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.RACE,
            group_rates=self._make_rates_with_adverse(),
        )
        for finding in result.findings:
            assert "CFPB Circular 2023-03" in finding.regulatory_refs
            assert any("Regulation B" in r for r in finding.regulatory_refs)

    def test_finding_serialises_to_dict(self):
        result = run_disparate_impact_test(
            model_id="credit_model_v2",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.RACE,
            group_rates=self._make_rates_with_adverse(),
        )
        for finding in result.findings:
            d = finding.to_dict()
            assert "finding_id" in d
            assert "test_id" in d
            assert d["remediation_required"] is True
            assert d["control_violation_ref"]
            assert "regulatory_refs" in d


# ---------------------------------------------------------------------------
# run_disparate_impact_test — boundary: exactly at threshold
# ---------------------------------------------------------------------------

class TestThresholdBoundary:
    def test_exactly_at_threshold_produces_no_finding(self):
        # ratio = 0.80 / 1.00 = 0.80 — exactly at threshold, not below it
        rates = [
            GroupApprovalRate("age:>=40", 1.00, 100),
            GroupApprovalRate("age:<40", 0.80, 100),
        ]
        result = run_disparate_impact_test(
            model_id="model_v1",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.AGE,
            group_rates=rates,
        )
        assert result.adverse_impact_detected is False
        assert len(result.findings) == 0

    def test_just_below_threshold_produces_finding(self):
        # ratio = 0.799 / 1.00 = 0.799 < 0.80
        rates = [
            GroupApprovalRate("age:>=40", 1.00, 100),
            GroupApprovalRate("age:<40", 0.799, 100),
        ]
        result = run_disparate_impact_test(
            model_id="model_v1",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.AGE,
            group_rates=rates,
        )
        assert result.adverse_impact_detected is True
        assert len(result.findings) == 1


# ---------------------------------------------------------------------------
# run_disparate_impact_test — WQ-UNI-005 Decision Explanation Engine linkage
# ---------------------------------------------------------------------------

class TestDecisionExplanationLinkage:
    def test_decision_explanation_ref_propagated_to_finding(self):
        """decision_explanation_ref links findings to WQ-UNI-005 outputs."""
        rates = [
            GroupApprovalRate("sex:male", 0.90, 200),
            GroupApprovalRate("sex:female", 0.60, 150),
        ]
        explanation_ref = "DEC-006-abc123"
        result = run_disparate_impact_test(
            model_id="credit_model_v3",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.SEX,
            group_rates=rates,
            decision_explanation_ref=explanation_ref,
        )
        assert result.adverse_impact_detected is True
        for finding in result.findings:
            assert finding.decision_explanation_ref == explanation_ref

    def test_decision_explanation_ref_none_by_default(self):
        rates = [
            GroupApprovalRate("sex:male", 0.90, 200),
            GroupApprovalRate("sex:female", 0.85, 150),
        ]
        result = run_disparate_impact_test(
            model_id="credit_model_v3",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.SEX,
            group_rates=rates,
        )
        for finding in result.findings:
            assert finding.decision_explanation_ref is None


# ---------------------------------------------------------------------------
# run_disparate_impact_test — input validation
# ---------------------------------------------------------------------------

class TestInputValidation:
    def test_empty_model_id_raises(self):
        rates = [GroupApprovalRate("sex:male", 0.80, 100)]
        with pytest.raises(DisparateImpactInputError, match="model_id"):
            run_disparate_impact_test(
                model_id="",
                decision_type="credit_approval",
                protected_class_dimension=ProtectedClass.SEX,
                group_rates=rates,
            )

    def test_empty_decision_type_raises(self):
        rates = [GroupApprovalRate("sex:male", 0.80, 100)]
        with pytest.raises(DisparateImpactInputError, match="decision_type"):
            run_disparate_impact_test(
                model_id="model_v1",
                decision_type="",
                protected_class_dimension=ProtectedClass.SEX,
                group_rates=rates,
            )

    def test_empty_group_rates_raises(self):
        with pytest.raises(DisparateImpactInputError, match="group_rates"):
            run_disparate_impact_test(
                model_id="model_v1",
                decision_type="credit_approval",
                protected_class_dimension=ProtectedClass.SEX,
                group_rates=[],
            )

    def test_all_groups_zero_approval_rate_raises(self):
        rates = [
            GroupApprovalRate("sex:male", 0.0, 50),
            GroupApprovalRate("sex:female", 0.0, 50),
        ]
        with pytest.raises(DisparateImpactInputError, match="0.0"):
            run_disparate_impact_test(
                model_id="model_v1",
                decision_type="credit_approval",
                protected_class_dimension=ProtectedClass.SEX,
                group_rates=rates,
            )

    def test_invalid_threshold_zero_raises(self):
        rates = [GroupApprovalRate("sex:male", 0.80, 100)]
        with pytest.raises(DisparateImpactInputError, match="threshold"):
            run_disparate_impact_test(
                model_id="model_v1",
                decision_type="credit_approval",
                protected_class_dimension=ProtectedClass.SEX,
                group_rates=rates,
                threshold=0.0,
            )

    def test_invalid_threshold_above_one_raises(self):
        rates = [GroupApprovalRate("sex:male", 0.80, 100)]
        with pytest.raises(DisparateImpactInputError, match="threshold"):
            run_disparate_impact_test(
                model_id="model_v1",
                decision_type="credit_approval",
                protected_class_dimension=ProtectedClass.SEX,
                group_rates=rates,
                threshold=1.01,
            )


# ---------------------------------------------------------------------------
# run_disparate_impact_test — immutability / determinism
# ---------------------------------------------------------------------------

class TestImmutabilityAndDeterminism:
    def test_result_is_frozen(self):
        rates = [
            GroupApprovalRate("sex:male", 0.80, 100),
            GroupApprovalRate("sex:female", 0.75, 80),
        ]
        result = run_disparate_impact_test(
            model_id="model_v1",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.SEX,
            group_rates=rates,
        )
        with pytest.raises((AttributeError, TypeError)):
            result.model_id = "tampered"  # type: ignore[misc]

    def test_finding_is_frozen(self):
        rates = [
            GroupApprovalRate("sex:male", 0.90, 200),
            GroupApprovalRate("sex:female", 0.60, 150),
        ]
        result = run_disparate_impact_test(
            model_id="model_v1",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.SEX,
            group_rates=rates,
        )
        finding = result.findings[0]
        with pytest.raises((AttributeError, TypeError)):
            finding.remediation_required = False  # type: ignore[misc]

    def test_result_test_id_is_uuid(self):
        import uuid as uuid_mod
        rates = [GroupApprovalRate("sex:male", 0.80, 100)]
        result = run_disparate_impact_test(
            model_id="model_v1",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.SEX,
            group_rates=rates,
        )
        parsed = uuid_mod.UUID(result.test_id)
        assert str(parsed) == result.test_id

    def test_tested_at_override_is_preserved(self):
        rates = [GroupApprovalRate("sex:male", 0.80, 100)]
        fixed_ts = "2026-04-14T12:00:00+00:00"
        result = run_disparate_impact_test(
            model_id="model_v1",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.SEX,
            group_rates=rates,
            tested_at=fixed_ts,
        )
        assert result.tested_at == fixed_ts


# ---------------------------------------------------------------------------
# Custom threshold
# ---------------------------------------------------------------------------

class TestCustomThreshold:
    def test_stricter_threshold_produces_more_findings(self):
        # female: 0.85 / 0.90 = 0.944 — above 0.80 but below 0.95
        rates = [
            GroupApprovalRate("sex:male", 0.90, 200),
            GroupApprovalRate("sex:female", 0.85, 180),
        ]
        result_default = run_disparate_impact_test(
            model_id="model_v1",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.SEX,
            group_rates=rates,
            threshold=0.80,
        )
        result_strict = run_disparate_impact_test(
            model_id="model_v1",
            decision_type="credit_approval",
            protected_class_dimension=ProtectedClass.SEX,
            group_rates=rates,
            threshold=0.95,
        )
        assert result_default.adverse_impact_detected is False
        assert result_strict.adverse_impact_detected is True
