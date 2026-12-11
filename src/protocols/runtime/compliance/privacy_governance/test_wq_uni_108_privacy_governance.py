# WQ-UNI-108
"""
WQ-UNI-108 — Tests for SOC 2 Privacy Governance Module.

Covers:
  - Schema types: instantiation, frozen immutability, to_dict serialization.
  - PrivacyScope enum: all values explicit (no assumptions).
  - PrivacyCriterionId enum: all P1.x criteria present.
  - PrivacyGovernanceEngine.assess_scope(): explicit scope determination.
  - PrivacyGovernanceEngine.map_criteria(): catalogue lookups and errors.
  - PrivacyGovernanceEngine.generate_assessment(): full report generation.
  - HIPAA alignment: references to WQ-UNI-090 documented.
  - Overall posture derivation: compliant, non_compliant, partial, scope_limited.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.compliance.privacy_governance.schema import (
    ControlStatus,
    PrivacyAssessment,
    PrivacyControlMapping,
    PrivacyCriterion,
    PrivacyCriterionId,
    PrivacyScope,
    PrivacyScopeAssessment,
)
from src.protocols.runtime.compliance.privacy_governance.engine import (
    PrivacyGovernanceEngine,
    _derive_overall_privacy_posture,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def engine() -> PrivacyGovernanceEngine:
    return PrivacyGovernanceEngine()


# ---------------------------------------------------------------------------
# Schema tests: PrivacyScope enum
# ---------------------------------------------------------------------------

class TestPrivacyScope:
    def test_all_values_present(self):
        values = {s.value for s in PrivacyScope}
        assert values == {"in_scope", "out_of_scope", "undetermined"}

    def test_is_str_enum(self):
        assert isinstance(PrivacyScope.in_scope, str)
        assert PrivacyScope.in_scope == "in_scope"

    def test_explicit_no_assumptions(self):
        """Scope must be explicit — no implicit in-scope assumptions."""
        assert PrivacyScope.undetermined in PrivacyScope
        # undetermined exists to prevent assumptions


# ---------------------------------------------------------------------------
# Schema tests: PrivacyCriterionId enum
# ---------------------------------------------------------------------------

class TestPrivacyCriterionId:
    def test_all_p1x_criteria_present(self):
        values = {c.value for c in PrivacyCriterionId}
        expected = {"P1.1", "P1.2", "P1.3", "P1.4", "P1.5", "P1.6", "P1.7", "P1.8", "P1.9",
                    "P5.1", "P5.2", "P5.3"}
        assert values == expected

    def test_is_str_enum(self):
        assert isinstance(PrivacyCriterionId.P1_1, str)
        assert PrivacyCriterionId.P1_1 == "P1.1"


# ---------------------------------------------------------------------------
# Schema tests: ControlStatus enum
# ---------------------------------------------------------------------------

class TestControlStatus:
    def test_all_values_present(self):
        values = {s.value for s in ControlStatus}
        assert values == {"compliant", "non_compliant", "partial", "not_applicable"}

    def test_is_str_enum(self):
        assert isinstance(ControlStatus.compliant, str)


# ---------------------------------------------------------------------------
# Schema tests: PrivacyCriterion
# ---------------------------------------------------------------------------

class TestPrivacyCriterion:
    def test_instantiation(self):
        c = PrivacyCriterion(
            criterion_id=PrivacyCriterionId.P1_1,
            title="Notice",
            description="Test description.",
            hipaa_ref="45 CFR 164.520",
            existing_control_ref="hipaa_npp.py",
        )
        assert c.criterion_id == PrivacyCriterionId.P1_1
        assert c.title == "Notice"
        assert c.hipaa_ref == "45 CFR 164.520"

    def test_frozen(self):
        c = PrivacyCriterion(
            criterion_id=PrivacyCriterionId.P1_1,
            title="Notice",
            description="Test.",
        )
        with pytest.raises((AttributeError, TypeError)):
            c.title = "Modified"  # type: ignore[misc]

    def test_to_dict(self):
        c = PrivacyCriterion(
            criterion_id=PrivacyCriterionId.P1_5,
            title="Access",
            description="Test description.",
            hipaa_ref="45 CFR 164.524",
            existing_control_ref=None,
        )
        d = c.to_dict()
        assert d["criterion_id"] == "P1.5"
        assert d["title"] == "Access"
        assert d["hipaa_ref"] == "45 CFR 164.524"
        assert d["existing_control_ref"] is None

    def test_hipaa_alignment_optional(self):
        """HIPAA reference is optional for criteria without direct HIPAA overlap."""
        c = PrivacyCriterion(
            criterion_id=PrivacyCriterionId.P1_7,
            title="Quality",
            description="Test.",
            hipaa_ref=None,
            existing_control_ref=None,
        )
        assert c.hipaa_ref is None


# ---------------------------------------------------------------------------
# Schema tests: PrivacyControlMapping
# ---------------------------------------------------------------------------

class TestPrivacyControlMapping:
    def test_instantiation(self):
        m = PrivacyControlMapping(
            control_id="hipaa_npp",
            criterion=PrivacyCriterionId.P1_1,
            scope=PrivacyScope.in_scope,
            status=ControlStatus.compliant,
            rationale="HIPAA NPP satisfies notice requirement.",
            hipaa_alignment="45 CFR 164.520",
        )
        assert m.control_id == "hipaa_npp"
        assert m.criterion == PrivacyCriterionId.P1_1
        assert m.scope == PrivacyScope.in_scope
        assert m.hipaa_alignment == "45 CFR 164.520"

    def test_frozen(self):
        m = PrivacyControlMapping(
            control_id="test",
            criterion=PrivacyCriterionId.P1_1,
            scope=PrivacyScope.in_scope,
            status=ControlStatus.compliant,
            rationale="Test.",
        )
        with pytest.raises((AttributeError, TypeError)):
            m.status = ControlStatus.non_compliant  # type: ignore[misc]

    def test_to_dict(self):
        m = PrivacyControlMapping(
            control_id="test_control",
            criterion=PrivacyCriterionId.P1_4,
            scope=PrivacyScope.in_scope,
            status=ControlStatus.partial,
            rationale="Partial implementation.",
            hipaa_alignment="45 CFR 164.310",
        )
        d = m.to_dict()
        assert d["control_id"] == "test_control"
        assert d["criterion"] == "P1.4"
        assert d["scope"] == "in_scope"
        assert d["status"] == "partial"

    def test_scope_is_explicit(self):
        """Scope must be explicitly set — no defaults."""
        m = PrivacyControlMapping(
            control_id="test",
            criterion=PrivacyCriterionId.P1_1,
            scope=PrivacyScope.out_of_scope,
            status=ControlStatus.not_applicable,
            rationale="Does not apply to this system.",
        )
        assert m.scope == PrivacyScope.out_of_scope


# ---------------------------------------------------------------------------
# Schema tests: PrivacyScopeAssessment
# ---------------------------------------------------------------------------

class TestPrivacyScopeAssessment:
    def test_instantiation(self):
        a = PrivacyScopeAssessment(
            criterion_id=PrivacyCriterionId.P1_2,
            scope=PrivacyScope.in_scope,
            rationale="System collects personal data with consent.",
            assessed_at="2026-04-14T00:00:00+00:00",
            assessor_id="agent-test",
        )
        assert a.criterion_id == PrivacyCriterionId.P1_2
        assert a.scope == PrivacyScope.in_scope
        assert a.assessor_id == "agent-test"

    def test_frozen(self):
        a = PrivacyScopeAssessment(
            criterion_id=PrivacyCriterionId.P1_1,
            scope=PrivacyScope.in_scope,
            rationale="Test.",
            assessed_at="2026-04-14T00:00:00+00:00",
            assessor_id="agent",
        )
        with pytest.raises((AttributeError, TypeError)):
            a.scope = PrivacyScope.out_of_scope  # type: ignore[misc]

    def test_to_dict(self):
        a = PrivacyScopeAssessment(
            criterion_id=PrivacyCriterionId.P1_6,
            scope=PrivacyScope.out_of_scope,
            rationale="No third-party disclosures occur.",
            assessed_at="2026-04-14T00:00:00+00:00",
            assessor_id="product-steward",
        )
        d = a.to_dict()
        assert d["criterion_id"] == "P1.6"
        assert d["scope"] == "out_of_scope"
        assert d["rationale"] == "No third-party disclosures occur."


# ---------------------------------------------------------------------------
# Schema tests: PrivacyAssessment
# ---------------------------------------------------------------------------

class TestPrivacyAssessment:
    def _make_mapping(self, criterion: PrivacyCriterionId, status: ControlStatus) -> PrivacyControlMapping:
        return PrivacyControlMapping(
            control_id="test",
            criterion=criterion,
            scope=PrivacyScope.in_scope,
            status=status,
            rationale="Test.",
        )

    def _make_scope_assessment(self, criterion: PrivacyCriterionId, scope: PrivacyScope) -> PrivacyScopeAssessment:
        return PrivacyScopeAssessment(
            criterion_id=criterion,
            scope=scope,
            rationale="Test rationale.",
            assessed_at="2026-04-14T00:00:00+00:00",
            assessor_id="agent",
        )

    def test_instantiation(self):
        m = self._make_mapping(PrivacyCriterionId.P1_1, ControlStatus.compliant)
        s = self._make_scope_assessment(PrivacyCriterionId.P1_1, PrivacyScope.in_scope)
        report = PrivacyAssessment(
            mappings=(m,),
            scope_assessments=(s,),
            generated_at="2026-04-14T00:00:00+00:00",
            overall_privacy_posture="compliant",
        )
        assert len(report.mappings) == 1
        assert report.overall_privacy_posture == "compliant"

    def test_frozen(self):
        m = self._make_mapping(PrivacyCriterionId.P1_1, ControlStatus.compliant)
        s = self._make_scope_assessment(PrivacyCriterionId.P1_1, PrivacyScope.in_scope)
        report = PrivacyAssessment(
            mappings=(m,),
            scope_assessments=(s,),
            generated_at="2026-04-14T00:00:00+00:00",
            overall_privacy_posture="compliant",
        )
        with pytest.raises((AttributeError, TypeError)):
            report.overall_privacy_posture = "non_compliant"  # type: ignore[misc]

    def test_to_dict(self):
        m = self._make_mapping(PrivacyCriterionId.P1_1, ControlStatus.compliant)
        s = self._make_scope_assessment(PrivacyCriterionId.P1_1, PrivacyScope.in_scope)
        report = PrivacyAssessment(
            mappings=(m,),
            scope_assessments=(s,),
            generated_at="2026-04-14T00:00:00+00:00",
            overall_privacy_posture="compliant",
        )
        d = report.to_dict()
        assert "mappings" in d
        assert "scope_assessments" in d
        assert d["overall_privacy_posture"] == "compliant"
        assert len(d["mappings"]) == 1


# ---------------------------------------------------------------------------
# Engine tests: assess_scope()
# ---------------------------------------------------------------------------

class TestAssessScope:
    def test_assess_in_scope(self, engine: PrivacyGovernanceEngine):
        assessment = engine.assess_scope(
            criterion_id=PrivacyCriterionId.P1_1,
            scope=PrivacyScope.in_scope,
            rationale="System processes PHI requiring notice.",
            assessor_id="test-agent",
        )
        assert assessment.criterion_id == PrivacyCriterionId.P1_1
        assert assessment.scope == PrivacyScope.in_scope
        assert "PHI" in assessment.rationale

    def test_assess_out_of_scope(self, engine: PrivacyGovernanceEngine):
        assessment = engine.assess_scope(
            criterion_id=PrivacyCriterionId.P1_6,
            scope=PrivacyScope.out_of_scope,
            rationale="No third-party disclosures in scope.",
            assessor_id="test-agent",
        )
        assert assessment.scope == PrivacyScope.out_of_scope

    def test_undetermined_raises_value_error(self, engine: PrivacyGovernanceEngine):
        """assess_scope() rejects undetermined — must be explicit."""
        with pytest.raises(ValueError) as exc_info:
            engine.assess_scope(
                criterion_id=PrivacyCriterionId.P1_3,
                scope=PrivacyScope.undetermined,
                rationale="Not yet decided.",
                assessor_id="test",
            )
        assert "explicit scope determination" in str(exc_info.value)

    def test_get_scope_assessment(self, engine: PrivacyGovernanceEngine):
        engine.assess_scope(
            criterion_id=PrivacyCriterionId.P1_1,
            scope=PrivacyScope.in_scope,
            rationale="Test.",
            assessor_id="agent",
        )
        result = engine.get_scope_assessment(PrivacyCriterionId.P1_1)
        assert result is not None
        assert result.scope == PrivacyScope.in_scope

    def test_get_unassessed_returns_none(self, engine: PrivacyGovernanceEngine):
        result = engine.get_scope_assessment(PrivacyCriterionId.P1_9)
        assert result is None

    def test_list_scope_assessments(self, engine: PrivacyGovernanceEngine):
        engine.assess_scope(
            criterion_id=PrivacyCriterionId.P1_1,
            scope=PrivacyScope.in_scope,
            rationale="Test 1.",
            assessor_id="agent",
        )
        engine.assess_scope(
            criterion_id=PrivacyCriterionId.P1_2,
            scope=PrivacyScope.out_of_scope,
            rationale="Test 2.",
            assessor_id="agent",
        )
        assessments = engine.list_scope_assessments()
        assert len(assessments) == 2


# ---------------------------------------------------------------------------
# Engine tests: map_criteria()
# ---------------------------------------------------------------------------

class TestMapCriteria:
    def test_map_hipaa_npp_to_p1_1(self, engine: PrivacyGovernanceEngine):
        mapping = engine.map_criteria("hipaa_npp", PrivacyCriterionId.P1_1)
        assert mapping.control_id == "hipaa_npp"
        assert mapping.criterion == PrivacyCriterionId.P1_1
        assert mapping.hipaa_alignment == "45 CFR 164.520"

    def test_map_hipaa_contingency_to_p1_4(self, engine: PrivacyGovernanceEngine):
        mapping = engine.map_criteria("hipaa_contingency", PrivacyCriterionId.P1_4)
        assert mapping.control_id == "hipaa_contingency"
        assert mapping.hipaa_alignment == "45 CFR 164.310(d)(2)(iv)"

    def test_map_compliance_monitor_to_p1_8(self, engine: PrivacyGovernanceEngine):
        mapping = engine.map_criteria("compliance_monitor", PrivacyCriterionId.P1_8)
        assert mapping.control_id == "compliance_monitor"

    def test_unknown_control_raises_key_error(self, engine: PrivacyGovernanceEngine):
        with pytest.raises(KeyError):
            engine.map_criteria("nonexistent_control", PrivacyCriterionId.P1_1)

    def test_list_mappings_for_criterion(self, engine: PrivacyGovernanceEngine):
        mappings = engine.list_mappings_for_criterion(PrivacyCriterionId.P1_1)
        assert len(mappings) >= 1
        for m in mappings:
            assert m.criterion == PrivacyCriterionId.P1_1

    def test_list_all_criteria_returns_p1x(self, engine: PrivacyGovernanceEngine):
        criteria = engine.list_all_criteria()
        assert len(criteria) == 12  # P1.1-P1.9 + P5.1-P5.3
        criterion_ids = {c.criterion_id.value for c in criteria}
        assert criterion_ids == {"P1.1", "P1.2", "P1.3", "P1.4", "P1.5", "P1.6", "P1.7", "P1.8", "P1.9",
                                "P5.1", "P5.2", "P5.3"}


# ---------------------------------------------------------------------------
# Engine tests: generate_assessment()
# ---------------------------------------------------------------------------

class TestGenerateAssessment:
    def test_generate_full_assessment(self, engine: PrivacyGovernanceEngine):
        assessment = engine.generate_assessment()
        assert assessment.generated_at is not None
        # Should include all criteria
        assert len(assessment.scope_assessments) == 12  # P1.1-P1.9 + P5.1-P5.3

    def test_generate_subset_assessment(self, engine: PrivacyGovernanceEngine):
        assessment = engine.generate_assessment(
            criterion_ids=[PrivacyCriterionId.P1_1, PrivacyCriterionId.P1_2]
        )
        assert len(assessment.scope_assessments) == 2

    def test_generated_at_is_iso8601(self, engine: PrivacyGovernanceEngine):
        assessment = engine.generate_assessment()
        parsed = datetime.fromisoformat(assessment.generated_at)
        assert parsed.tzinfo is not None

    def test_assessment_is_frozen(self, engine: PrivacyGovernanceEngine):
        assessment = engine.generate_assessment()
        with pytest.raises((AttributeError, TypeError)):
            assessment.overall_privacy_posture = "compliant"  # type: ignore[misc]

    def test_scope_assessments_include_rationale(self, engine: PrivacyGovernanceEngine):
        assessment = engine.generate_assessment()
        for s in assessment.scope_assessments:
            assert s.rationale is not None
            assert len(s.rationale) > 0


# ---------------------------------------------------------------------------
# HIPAA alignment tests (WQ-UNI-090 reference)
# ---------------------------------------------------------------------------

class TestHIPAAAlignment:
    def test_p1_1_references_hipaa_npp(self, engine: PrivacyGovernanceEngine):
        """P1.1 (Notice) aligns with HIPAA NPP (WQ-UNI-090)."""
        criterion = engine.get_criterion(PrivacyCriterionId.P1_1)
        assert criterion is not None
        assert criterion.hipaa_ref == "45 CFR 164.520 (Notice of Privacy Practices)"
        assert criterion.existing_control_ref == "hipaa_npp.py (WQ-UNI-090)"

    def test_p1_4_references_hipaa_contingency(self, engine: PrivacyGovernanceEngine):
        """P1.4 (Use, Retention, Disposal) aligns with HIPAA contingency."""
        criterion = engine.get_criterion(PrivacyCriterionId.P1_4)
        assert criterion is not None
        assert "164.310" in criterion.hipaa_ref

    def test_p1_8_references_compliance_monitor(self, engine: PrivacyGovernanceEngine):
        """P1.8 (Monitoring) aligns with existing compliance monitor."""
        criterion = engine.get_criterion(PrivacyCriterionId.P1_8)
        assert criterion is not None
        assert criterion.existing_control_ref == "compliance_monitor.py (WQ-327)"


# ---------------------------------------------------------------------------
# Overall posture derivation tests
# ---------------------------------------------------------------------------

class TestDeriveOverallPrivacyPosture:
    def _make_mapping(
        self,
        criterion: PrivacyCriterionId = PrivacyCriterionId.P1_1,
        scope: PrivacyScope = PrivacyScope.in_scope,
        status: ControlStatus = ControlStatus.compliant,
    ) -> PrivacyControlMapping:
        return PrivacyControlMapping(
            control_id="test",
            criterion=criterion,
            scope=scope,
            status=status,
            rationale="Test.",
        )

    def _make_scope_assessment(
        self,
        criterion: PrivacyCriterionId,
        scope: PrivacyScope,
    ) -> PrivacyScopeAssessment:
        return PrivacyScopeAssessment(
            criterion_id=criterion,
            scope=scope,
            rationale="Test.",
            assessed_at="2026-04-14T00:00:00+00:00",
            assessor_id="agent",
        )

    def test_all_compliant(self):
        mappings = [self._make_mapping(status=ControlStatus.compliant)] * 3
        assessments = [
            self._make_scope_assessment(PrivacyCriterionId.P1_1, PrivacyScope.in_scope),
            self._make_scope_assessment(PrivacyCriterionId.P1_2, PrivacyScope.in_scope),
            self._make_scope_assessment(PrivacyCriterionId.P1_3, PrivacyScope.in_scope),
        ]
        assert _derive_overall_privacy_posture(mappings, assessments) == "compliant"

    def test_any_non_compliant(self):
        mappings = [
            self._make_mapping(status=ControlStatus.compliant),
            self._make_mapping(status=ControlStatus.non_compliant),
        ]
        assessments = [
            self._make_scope_assessment(PrivacyCriterionId.P1_1, PrivacyScope.in_scope),
            self._make_scope_assessment(PrivacyCriterionId.P1_2, PrivacyScope.in_scope),
        ]
        assert _derive_overall_privacy_posture(mappings, assessments) == "non_compliant"

    def test_mix_compliant_partial(self):
        mappings = [
            self._make_mapping(status=ControlStatus.compliant),
            self._make_mapping(status=ControlStatus.partial),
        ]
        assessments = [
            self._make_scope_assessment(PrivacyCriterionId.P1_1, PrivacyScope.in_scope),
            self._make_scope_assessment(PrivacyCriterionId.P1_2, PrivacyScope.in_scope),
        ]
        assert _derive_overall_privacy_posture(mappings, assessments) == "partial"

    def test_scope_limited(self):
        """Most criteria out of scope returns scope_limited."""
        mappings = [
            self._make_mapping(status=ControlStatus.compliant),
        ]
        assessments = [
            self._make_scope_assessment(PrivacyCriterionId.P1_1, PrivacyScope.in_scope),
            self._make_scope_assessment(PrivacyCriterionId.P1_2, PrivacyScope.out_of_scope),
            self._make_scope_assessment(PrivacyCriterionId.P1_3, PrivacyScope.out_of_scope),
            self._make_scope_assessment(PrivacyCriterionId.P1_4, PrivacyScope.out_of_scope),
            self._make_scope_assessment(PrivacyCriterionId.P1_5, PrivacyScope.out_of_scope),
        ]
        assert _derive_overall_privacy_posture(mappings, assessments) == "scope_limited"

    def test_empty_in_scope_is_compliant(self):
        mappings = []
        assessments = [
            self._make_scope_assessment(PrivacyCriterionId.P1_1, PrivacyScope.in_scope),
        ]
        assert _derive_overall_privacy_posture(mappings, assessments) == "compliant"

    def test_out_of_scope_mappings_excluded(self):
        """Out-of-scope mappings don't affect posture calculation."""
        mappings = [
            self._make_mapping(
                criterion=PrivacyCriterionId.P1_1,
                scope=PrivacyScope.out_of_scope,
                status=ControlStatus.non_compliant,  # Would fail if counted
            ),
            self._make_mapping(
                criterion=PrivacyCriterionId.P1_2,
                scope=PrivacyScope.in_scope,
                status=ControlStatus.compliant,
            ),
        ]
        assessments = [
            self._make_scope_assessment(PrivacyCriterionId.P1_1, PrivacyScope.out_of_scope),
            self._make_scope_assessment(PrivacyCriterionId.P1_2, PrivacyScope.in_scope),
        ]
        # P1.1 is out of scope, so its non_compliant status shouldn't count
        result = _derive_overall_privacy_posture(mappings, assessments)
        assert result == "compliant"  # Only P1.2 (compliant) is in scope
