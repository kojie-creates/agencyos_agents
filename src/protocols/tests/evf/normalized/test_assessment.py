"""
Tests for WQ-UNI-1000: build_article_assessment() real verdict path.

REQ-1000-009: Verdict derivation from risk_signal.
REQ-1000-010: FRIA domain uses ART29FRIAAssessment.
REQ-1000-011: evidence_refs populated from domain response data.
REQ-1000-012: Deterministic (identical inputs produce identical outputs).
REQ-1000-013: Blocking logic per domain type.
"""

import copy
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.evf.normalized.assessment import (
    ArticleAssessment,
    build_article_assessment,
    build_eu_ai_act_assessment,
    _RISK_SIGNAL_TO_VERDICT,
    _is_blocking,
)


class TestVerdictDerivation:
    """REQ-1000-009: Verdict derivation from risk_signal."""

    @pytest.mark.parametrize("risk_signal,expected_verdict", [
        ("indicator_present", "compliant"),
        ("partial_unclear", "partial"),
        ("not_present", "non_compliant"),
        ("unknown_signal", "not_assessed"),
        ("", "not_assessed"),
    ])
    def test_risk_signal_to_verdict(self, risk_signal, expected_verdict):
        """Each risk_signal value produces the correct verdict."""
        assessment = build_article_assessment(
            "eu_ai_act_art10",
            {"risk_signal": risk_signal},
        )
        assert assessment.verdict == expected_verdict, (
            f"risk_signal='{risk_signal}': expected '{expected_verdict}', "
            f"got '{assessment.verdict}'"
        )

    def test_none_domain_responses_returns_not_assessed(self):
        """None domain_responses returns not_assessed."""
        assessment = build_article_assessment("eu_ai_act_art10")
        assert assessment.verdict == "not_assessed"
        assert not assessment.blocking
        assert assessment.evidence_refs == []


class TestFRIAVerdict:
    """REQ-1000-010: FRIA domain uses ART29FRIAAssessment."""

    def test_fria_passed_returns_compliant(self):
        """ART29FRIAAssessment with passed=True gives verdict='compliant' and blocking=False."""
        mock_assessment = MagicMock()
        mock_assessment.passed = True
        mock_assessment.risk_to_rights_assessed = True
        mock_assessment.mitigation_measures_defined = True
        mock_assessment.stakeholder_consultation_done = True
        mock_assessment.constraint_records = ()
        mock_assessment.gap_description = ""

        assessment = build_article_assessment(
            "eu_ai_act_art27",
            {"risk_signal": "indicator_present"},
            fria_assessment=mock_assessment,
        )
        assert assessment.verdict == "compliant"
        assert not assessment.blocking
        assert "fria_passed=True" in assessment.evidence_refs

    def test_fria_not_passed_returns_non_compliant(self):
        """ART29FRIAAssessment with passed=False gives verdict='non_compliant' and blocking=True."""
        mock_assessment = MagicMock()
        mock_assessment.passed = False
        mock_assessment.risk_to_rights_assessed = False
        mock_assessment.mitigation_measures_defined = True
        mock_assessment.stakeholder_consultation_done = True
        mock_assessment.constraint_records = ()
        mock_assessment.gap_description = "risk_to_rights_not_assessed"

        assessment = build_article_assessment(
            "eu_ai_act_art27",
            {"risk_signal": "indicator_present"},
            fria_assessment=mock_assessment,
        )
        assert assessment.verdict == "non_compliant"
        assert assessment.blocking
        assert assessment.details is not None
        assert "fria_gaps" in assessment.details
        assert "risk_to_rights_not_assessed" in assessment.details["fria_gaps"]

    def test_fria_assessment_none_uses_risk_signal(self):
        """When fria_assessment is None, FRIA article falls back to risk_signal."""
        assessment = build_article_assessment(
            "eu_ai_act_art27",
            {"risk_signal": "indicator_present"},
            fria_assessment=None,
        )
        # art27 with no fria_assessment goes through _is_blocking which returns False for art27
        assert assessment.verdict == "compliant"
        assert not assessment.blocking

    def test_fria_gaps_propagated_to_details(self):
        """FRIA constraint gap descriptions propagate into ArticleAssessment.details['fria_gaps']."""
        from dataclasses import dataclass

        @dataclass(frozen=True)
        class MockConstraintRecord:
            constraint_id: str
            required_control: str
            enforceability: str
            severity_if_unmet: str
            gap_description: str | None
            required_remediation: str | None

        mock_assessment = MagicMock()
        mock_assessment.passed = False
        mock_assessment.risk_to_rights_assessed = False
        mock_assessment.mitigation_measures_defined = False
        mock_assessment.stakeholder_consultation_done = False
        mock_assessment.constraint_records = (
            MockConstraintRecord(
                constraint_id="FRIA-001",
                required_control="block_execution",
                enforceability="not_enforceable",
                severity_if_unmet="critical",
                gap_description="No execution block capability in current deployment",
                required_remediation="Deploy execution block mechanism",
            ),
        )
        mock_assessment.gap_description = "risk_to_rights_not_assessed; mitigation_measures_not_defined; stakeholder_consultation_not_done"

        assessment = build_article_assessment(
            "eu_ai_act_art27",
            {"risk_signal": "not_present"},
            fria_assessment=mock_assessment,
        )
        assert assessment.details is not None
        assert "fria_gaps" in assessment.details
        assert len(assessment.details["fria_gaps"]) > 0


class TestEvidenceRefs:
    """REQ-1000-011: evidence_refs populated from domain response data."""

    def test_evidence_refs_include_system_index(self):
        """For per-system domains, evidence_refs includes the system index."""
        assessment = build_article_assessment(
            "eu_ai_act_art10",
            {"risk_signal": "indicator_present", "tdg_provider_data_disclosure": "yes"},
            system_index=2,
        )
        assert "system_2" in assessment.evidence_refs
        assert any("tdg_provider_data_disclosure" in ref for ref in assessment.evidence_refs)

    def test_evidence_refs_no_system_index(self):
        """For org-wide domains without system_index, evidence_refs omits it."""
        assessment = build_article_assessment(
            "eu_ai_act_art4",
            {"risk_signal": "indicator_present", "ail_literacy_baseline": "documented"},
        )
        assert not any(ref.startswith("system_") for ref in assessment.evidence_refs)
        assert any("ail_literacy_baseline" in ref for ref in assessment.evidence_refs)

    def test_empty_domain_responses_returns_empty_refs(self):
        """Empty domain_responses dict returns empty evidence_refs."""
        assessment = build_article_assessment(
            "eu_ai_act_art10",
            {},
        )
        assert assessment.evidence_refs == []


class TestDeterminism:
    """REQ-1000-012: Identical inputs produce identical outputs."""

    def test_deterministic_output(self):
        """Two calls with identical inputs produce identical ArticleAssessment instances."""
        domain_responses = {"risk_signal": "partial_unclear", "tdg_bias_assessment": "in_progress"}
        a1 = build_article_assessment(
            "eu_ai_act_art10",
            domain_responses,
            system_index=1,
        )
        a2 = build_article_assessment(
            "eu_ai_act_art10",
            copy.deepcopy(domain_responses),
            system_index=1,
        )
        assert a1 == a2

    def test_all_fields_populated(self):
        """All ArticleAssessment fields are populated (no None defaults except details)."""
        assessment = build_article_assessment(
            "eu_ai_act_art10",
            {"risk_signal": "indicator_present"},
        )
        assert assessment.article_id == "eu_ai_act_art10"
        assert assessment.verdict in ("compliant", "non_compliant", "partial", "not_assessed")
        assert isinstance(assessment.evidence_refs, list)
        assert isinstance(assessment.blocking, bool)
        # details may be None (explicitly allowed)


class TestBlockingLogic:
    """REQ-1000-013: Blocking logic per domain type."""

    def test_ai_literacy_never_blocking(self):
        """AI Literacy (art4) never blocks regardless of risk_signal."""
        assert not _is_blocking("eu_ai_act_art4", "not_present")
        assert not _is_blocking("eu_ai_act_art4", "indicator_present")

    def test_per_system_blocking_only_when_not_present(self):
        """Per-system domains (art10-15) block only when risk_signal is 'not_present'."""
        assert _is_blocking("eu_ai_act_art10", "not_present")
        assert not _is_blocking("eu_ai_act_art10", "indicator_present")
        assert not _is_blocking("eu_ai_act_art10", "partial_unclear")

    def test_fria_blocking_by_fria_assessment_not_risk_signal(self):
        """FRIA (art27) blocking is driven by fria_assessment, not risk_signal."""
        # _is_blocking always returns False for art27 — blocking is handled in the FRIA branch
        assert not _is_blocking("eu_ai_act_art27", "not_present")
        assert not _is_blocking("eu_ai_act_art27", "indicator_present")


class TestEUAIActAssessment:
    """Tests for build_eu_ai_act_assessment aggregation."""

    def test_overall_verdict_worst(self):
        """Overall verdict is the worst across all articles."""
        assessments = {
            "eu_ai_act_art10": ArticleAssessment(
                article_id="eu_ai_act_art10",
                verdict="compliant",
                evidence_refs=[],
                blocking=False,
            ),
            "eu_ai_act_art4": ArticleAssessment(
                article_id="eu_ai_act_art4",
                verdict="non_compliant",
                evidence_refs=[],
                blocking=False,
            ),
        }
        result = build_eu_ai_act_assessment(assessments)
        assert result.overall_verdict == "non_compliant"

    def test_blocking_articles_collected(self):
        """Blocking articles are collected correctly."""
        assessments = {
            "eu_ai_act_art10": ArticleAssessment(
                article_id="eu_ai_act_art10",
                verdict="non_compliant",
                evidence_refs=[],
                blocking=True,
            ),
            "eu_ai_act_art4": ArticleAssessment(
                article_id="eu_ai_act_art4",
                verdict="compliant",
                evidence_refs=[],
                blocking=False,
            ),
        }
        result = build_eu_ai_act_assessment(assessments)
        assert "eu_ai_act_art10" in result.blocking_articles

    def test_empty_assessments(self):
        """Empty assessments produce not_assessed overall."""
        result = build_eu_ai_act_assessment({})
        assert result.overall_verdict == "not_assessed"
        assert result.blocking_articles == []
