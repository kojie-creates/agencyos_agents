# WQ-UNI-390
"""
Tests for PIPEDA Fair Principles Enforcement Engine.

Covers:
    1. All 10 PIPEDA Schedule 1 fair information principles
    2. assess_all_principles() returns 10 assessments
    3. assess_principle() individual assessment
    4. PIPEDAFairnessAssessment schema validation
    5. Determinism (identical inputs produce identical outputs)
    6. Edge cases

Author: WQ-UNI-390 Engineering
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.canada.pipeda.fair_principles_engine import (
    PIPEDAFairPrinciplesEngine,
)
from src.protocols.runtime.compliance.canada.pipeda.fair_principles_schema import (
    PIPEDAPrinciple,
    PIPEDAComplianceStatus,
    PIPEDAFairnessAssessment,
)


# ---------------------------------------------------------------------------
# Test Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def engine():
    """Create a PIPEDA fair principles engine instance."""
    return PIPEDAFairPrinciplesEngine()


@pytest.fixture
def sample_context():
    """Sample system context with privacy-relevant keywords."""
    return {
        "privacy_policy": (
            "Our privacy policy outlines accountability and identified purposes "
            "for data collection. We obtain consent and limit collection to "
            "necessary data only."
        ),
        "data_practices": (
            "Data retention follows established limits. We maintain accuracy "
            "and implement safeguards including encryption."
        ),
        "consent_mechanism": (
            "We use explicit opt-in consent for all data processing purposes. "
            "Users can withdraw consent at any time."
        ),
        "safeguards": (
            "We implement security safeguards including encryption, access controls, "
            "and regular security reviews."
        ),
    }


# ---------------------------------------------------------------------------
# All Ten Principles Tests
# ---------------------------------------------------------------------------

class TestPIPEDAAllPrinciples:
    """Test that all 10 PIPEDA Schedule 1 principles are assessed."""

    def test_assess_all_principles_returns_ten_assessments(self, engine, sample_context):
        assessments = engine.assess_all_principles(
            system_id="sys-pipeda-001",
            system_context=sample_context,
        )
        assert len(assessments) == 10

    def test_assess_all_principles_covers_all_enum_values(self, engine, sample_context):
        assessments = engine.assess_all_principles(
            system_id="sys-pipeda-002",
            system_context=sample_context,
        )
        assessed_principles = {a.principle for a in assessments}
        expected_principles = set(PIPEDAPrinciple)
        assert assessed_principles == expected_principles

    def test_assess_all_principles_preserves_order(self, engine, sample_context):
        assessments = engine.assess_all_principles(
            system_id="sys-pipeda-003",
            system_context=sample_context,
        )
        principles = [a.principle for a in assessments]
        assert principles == list(PIPEDAPrinciple)


# ---------------------------------------------------------------------------
# Individual Principle Assessment Tests
# ---------------------------------------------------------------------------

class TestPIPEDAIndividualPrinciples:
    """Test individual PIPEDA principle assessments."""

    def test_accountability_principle(self, engine, sample_context):
        assessment = engine.assess_principle(
            system_id="sys-001",
            principle=PIPEDAPrinciple.ACCOUNTABILITY,
            system_context=sample_context,
        )
        assert isinstance(assessment, PIPEDAFairnessAssessment)
        assert assessment.principle == PIPEDAPrinciple.ACCOUNTABILITY
        assert assessment.assessed_at is not None
        assert assessment.assessor_id == "PIPEDAFairPrinciplesEngine"

    def test_identifying_purposes_principle(self, engine, sample_context):
        assessment = engine.assess_principle(
            system_id="sys-002",
            principle=PIPEDAPrinciple.IDENTIFYING_PURPOSES,
            system_context=sample_context,
        )
        assert assessment.principle == PIPEDAPrinciple.IDENTIFYING_PURPOSES

    def test_consent_principle(self, engine, sample_context):
        assessment = engine.assess_principle(
            system_id="sys-003",
            principle=PIPEDAPrinciple.CONSENT,
            system_context=sample_context,
        )
        assert assessment.principle == PIPEDAPrinciple.CONSENT

    def test_limiting_collection_principle(self, engine, sample_context):
        assessment = engine.assess_principle(
            system_id="sys-004",
            principle=PIPEDAPrinciple.LIMITING_COLLECTION,
            system_context=sample_context,
        )
        assert assessment.principle == PIPEDAPrinciple.LIMITING_COLLECTION

    def test_limiting_use_principle(self, engine, sample_context):
        assessment = engine.assess_principle(
            system_id="sys-005",
            principle=PIPEDAPrinciple.LIMITING_USE,
            system_context=sample_context,
        )
        assert assessment.principle == PIPEDAPrinciple.LIMITING_USE

    def test_accuracy_principle(self, engine, sample_context):
        assessment = engine.assess_principle(
            system_id="sys-006",
            principle=PIPEDAPrinciple.ACCURACY,
            system_context=sample_context,
        )
        assert assessment.principle == PIPEDAPrinciple.ACCURACY

    def test_safeguards_principle(self, engine, sample_context):
        assessment = engine.assess_principle(
            system_id="sys-007",
            principle=PIPEDAPrinciple.SAFEGUARDS,
            system_context=sample_context,
        )
        assert assessment.principle == PIPEDAPrinciple.SAFEGUARDS

    def test_openness_principle(self, engine, sample_context):
        assessment = engine.assess_principle(
            system_id="sys-008",
            principle=PIPEDAPrinciple.OPENNESS,
            system_context=sample_context,
        )
        assert assessment.principle == PIPEDAPrinciple.OPENNESS

    def test_individual_access_principle(self, engine, sample_context):
        assessment = engine.assess_principle(
            system_id="sys-009",
            principle=PIPEDAPrinciple.INDIVIDUAL_ACCESS,
            system_context=sample_context,
        )
        assert assessment.principle == PIPEDAPrinciple.INDIVIDUAL_ACCESS

    def test_challenging_compliance_principle(self, engine, sample_context):
        assessment = engine.assess_principle(
            system_id="sys-010",
            principle=PIPEDAPrinciple.CHALLENGING_COMPLIANCE,
            system_context=sample_context,
        )
        assert assessment.principle == PIPEDAPrinciple.CHALLENGING_COMPLIANCE


# ---------------------------------------------------------------------------
# Keyword-Based Compliance Detection
# ---------------------------------------------------------------------------

class TestPIPEDAKeywordCompliance:
    """Test keyword-based compliance detection."""

    def test_accountability_keywords_detected(self, engine):
        context = {"privacy_policy": "designated privacy officer accountability governance"}
        assessment = engine.assess_principle(
            system_id="sys-key-001",
            principle=PIPEDAPrinciple.ACCOUNTABILITY,
            system_context=context,
        )
        assert assessment.compliant is True

    def test_accountability_keywords_not_detected(self, engine):
        # Text with no accountability keywords
        context = {"privacy_policy": "information is collected and stored in a database"}
        assessment = engine.assess_principle(
            system_id="sys-key-002",
            principle=PIPEDAPrinciple.ACCOUNTABILITY,
            system_context=context,
        )
        assert assessment.compliant is False
        assert len(assessment.gaps) > 0

    def test_safeguards_keywords_detected(self, engine):
        context = {"safeguards": "encryption access control security protection"}
        assessment = engine.assess_principle(
            system_id="sys-key-003",
            principle=PIPEDAPrinciple.SAFEGUARDS,
            system_context=context,
        )
        assert assessment.compliant is True

    def test_consent_keywords_detected(self, engine):
        context = {"consent_mechanism": "explicit opt-in consent agreement"}
        assessment = engine.assess_principle(
            system_id="sys-key-004",
            principle=PIPEDAPrinciple.CONSENT,
            system_context=context,
        )
        assert assessment.compliant is True

    def test_no_matching_keywords(self, engine):
        # Text with no accountability keywords
        context = {"privacy_policy": "personal information is kept secure in our systems"}
        assessment = engine.assess_principle(
            system_id="sys-key-005",
            principle=PIPEDAPrinciple.ACCOUNTABILITY,
            system_context=context,
        )
        assert assessment.compliant is False


# ---------------------------------------------------------------------------
# Compliance Status Tests
# ---------------------------------------------------------------------------

class TestPIPEDAComplianceStatus:
    """Test PIPEDAComplianceStatus mapping."""

    def test_get_principle_status_compliant(self, engine, sample_context):
        status = engine.get_principle_status(
            system_id="sys-status-001",
            principle=PIPEDAPrinciple.ACCOUNTABILITY,
            system_context=sample_context,
        )
        # sample_context has accountability keywords
        assert status == PIPEDAComplianceStatus.COMPLIANT

    def test_get_principle_status_non_compliant(self, engine):
        context = {"privacy_policy": "no policies in place"}
        status = engine.get_principle_status(
            system_id="sys-status-002",
            principle=PIPEDAPrinciple.ACCOUNTABILITY,
            system_context=context,
        )
        assert status == PIPEDAComplianceStatus.NON_COMPLIANT


# ---------------------------------------------------------------------------
# Schema Validation Tests
# ---------------------------------------------------------------------------

class TestPIPEDASchemaValidation:
    """Test PIPEDAFairnessAssessment schema validation."""

    def test_assessment_to_dict(self, engine, sample_context):
        assessment = engine.assess_principle(
            system_id="sys-schema-001",
            principle=PIPEDAPrinciple.ACCOUNTABILITY,
            system_context=sample_context,
        )
        d = assessment.to_dict()
        assert d["principle"] == "accountability"
        assert "compliant" in d
        assert "gaps" in d
        assert "remediation_required" in d
        assert "assessed_at" in d

    def test_assessment_gaps_when_non_compliant(self, engine):
        context = {"privacy_policy": "random text"}
        assessment = engine.assess_principle(
            system_id="sys-schema-002",
            principle=PIPEDAPrinciple.ACCOUNTABILITY,
            system_context=context,
        )
        assert assessment.compliant is False
        assert len(assessment.gaps) > 0
        assert len(assessment.remediation_required) > 0


# ---------------------------------------------------------------------------
# Input Validation Tests
# ---------------------------------------------------------------------------

class TestPIPEDAInputValidation:
    """Test input validation."""

    def test_empty_system_id_raises(self, engine):
        with pytest.raises(ValueError, match="system_id is required"):
            engine.assess_principle(
                system_id="",
                principle=PIPEDAPrinciple.ACCOUNTABILITY,
                system_context={"privacy_policy": "test"},
            )

    def test_empty_system_context_principle(self, engine):
        """Empty context should still run keyword matching (no keywords = non-compliant)."""
        assessment = engine.assess_principle(
            system_id="sys-iv-001",
            principle=PIPEDAPrinciple.ACCOUNTABILITY,
            system_context={},
        )
        assert assessment.compliant is False


# ---------------------------------------------------------------------------
# Determinism Tests
# ---------------------------------------------------------------------------

class TestPIPEDADeterminism:
    """Test deterministic outputs for identical inputs."""

    def test_determinism(self, engine, sample_context):
        result1 = engine.assess_principle(
            system_id="sys-det-001",
            principle=PIPEDAPrinciple.ACCOUNTABILITY,
            system_context=sample_context,
        )
        result2 = engine.assess_principle(
            system_id="sys-det-001",
            principle=PIPEDAPrinciple.ACCOUNTABILITY,
            system_context=sample_context,
        )
        assert result1.compliant == result2.compliant
        assert result1.principle == result2.principle
        assert result1.assessed_at is not None
        assert result2.assessed_at is not None

    def test_assess_all_determinism(self, engine, sample_context):
        results1 = engine.assess_all_principles(
            system_id="sys-det-002",
            system_context=sample_context,
        )
        results2 = engine.assess_all_principles(
            system_id="sys-det-002",
            system_context=sample_context,
        )
        for r1, r2 in zip(results1, results2):
            assert r1.compliant == r2.compliant
            assert r1.principle == r2.principle


# ---------------------------------------------------------------------------
# PIPEDA Principle Keywords Tests
# ---------------------------------------------------------------------------

class TestPIPEDAPrincipleKeywords:
    """Test that specific keywords trigger specific principle compliance."""

    def test_purpose_keyword_triggers_identifying_purposes(self, engine):
        context = {"privacy_policy": "identified purpose specified purpose"}
        assessment = engine.assess_principle(
            system_id="sys-kw-001",
            principle=PIPEDAPrinciple.IDENTIFYING_PURPOSES,
            system_context=context,
        )
        assert assessment.compliant is True

    def test_collection_limitation_keyword(self, engine):
        context = {"data_practices": "collection limitation data minimization necessary"}
        assessment = engine.assess_principle(
            system_id="sys-kw-002",
            principle=PIPEDAPrinciple.LIMITING_COLLECTION,
            system_context=context,
        )
        assert assessment.compliant is True

    def test_retention_keyword(self, engine):
        context = {"data_practices": "retention limit deletion purging retention period"}
        assessment = engine.assess_principle(
            system_id="sys-kw-003",
            principle=PIPEDAPrinciple.LIMITING_USE,
            system_context=context,
        )
        assert assessment.compliant is True

    def test_openness_keyword(self, engine):
        context = {"privacy_policy": "openness transparency disclosure available"}
        assessment = engine.assess_principle(
            system_id="sys-kw-004",
            principle=PIPEDAPrinciple.OPENNESS,
            system_context=context,
        )
        assert assessment.compliant is True

    def test_access_keyword(self, engine):
        context = {"data_practices": "individual access data access portability"}
        assessment = engine.assess_principle(
            system_id="sys-kw-005",
            principle=PIPEDAPrinciple.INDIVIDUAL_ACCESS,
            system_context=context,
        )
        assert assessment.compliant is True

    def test_challenge_keyword(self, engine):
        context = {"data_practices": "challenge complaint recourse redress dispute"}
        assessment = engine.assess_principle(
            system_id="sys-kw-006",
            principle=PIPEDAPrinciple.CHALLENGING_COMPLIANCE,
            system_context=context,
        )
        assert assessment.compliant is True
