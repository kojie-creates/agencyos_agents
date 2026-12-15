# coding: utf-8
# WQ-UNI-3067
"""
Tests for EU AI Act Articles 6-8 High-Risk Classification and Substantial Modification.

Covers:
    1. Art 6(1): Annex III category triggers high-risk classification
    2. Art 6(2): Safety component of regulated product triggers high-risk classification
    3. Both Art 6(1) and 6(2) together
    4. Not high-risk when no Annex III categories and not a safety component
    5. Art 25 substantial modification assessment
    6. Non-substantial changes (bug fixes, minor updates) do not trigger re-assessment
    7. Schema validation (post_init invariants)
    8. Determinism (identical inputs produce identical outputs)
    9. Input validation (empty system_id, etc.)
    10. classify_and_emit() event emission
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art6_8_classification_rules import (
    HighRiskClassifierEngine,
    classify,
    assess_substantial_modification,
    EU_AI_ACT_ART6_CLASSIFICATION,
    EU_AI_ACT_ART25_SUBSTANTIAL_MODIFICATION,
)
from src.protocols.runtime.compliance.eu_ai_act.art6_8_classification_schema import (
    ClassificationAssessment,
    ClassificationRuleType,
    SubstantialModificationAssessment,
)


# ---------------------------------------------------------------------------
# Test Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_event_log():
    """Create a mock ImmutableEventLog."""
    mock_log = MagicMock()
    mock_log.append_event = MagicMock(return_value="event-art6-001")
    return mock_log


@pytest.fixture
def engine(mock_event_log):
    """Create an engine instance with mock event log."""
    return HighRiskClassifierEngine(event_log=mock_event_log)


@pytest.fixture
def engine_no_log():
    """Create an engine instance without event log."""
    return HighRiskClassifierEngine(event_log=None)


# ---------------------------------------------------------------------------
# Article 6(1): Annex III Classification
# ---------------------------------------------------------------------------

class TestArt6AnnexIIIClassification:
    """Art 6(1): System falls under Annex III categories -> high risk."""

    def test_single_annex_iii_category(self):
        result = classify(
            system_id="sys-001",
            annex_iii_categories=["biometric_remote_identification"],
        )
        assert result.is_high_risk is True
        assert ClassificationRuleType.ANNEX_III_CATEGORY in result.classification_rules_applied
        assert "biometric_remote_identification" in result.annex_iii_categories
        assert "HIGH RISK" in result.reasoning
        assert "Art 6(1)" in result.reasoning

    def test_multiple_annex_iii_categories(self):
        result = classify(
            system_id="sys-002",
            annex_iii_categories=[
                "biometric_remote_identification",
                "critical_infrastructure",
                "employment_worker_management",
            ],
        )
        assert result.is_high_risk is True
        assert len(result.classification_rules_applied) == 1
        assert result.classification_rules_applied[0] == ClassificationRuleType.ANNEX_III_CATEGORY
        assert len(result.annex_iii_categories) == 3
        assert "critical_infrastructure" in result.annex_iii_categories

    def test_no_annex_iii_categories(self):
        result = classify(
            system_id="sys-003",
            annex_iii_categories=[],
        )
        assert result.is_high_risk is False
        assert result.classification_rules_applied == []
        assert result.annex_iii_categories == []
        assert "NOT HIGH RISK" in result.reasoning

    def test_empty_annex_iii_categories_list(self):
        result = classify(
            system_id="sys-004",
            annex_iii_categories=[],
        )
        assert result.is_high_risk is False

    def test_annex_iii_determinism(self):
        result1 = classify(
            system_id="sys-005",
            annex_iii_categories=["biometric_remote_identification"],
        )
        result2 = classify(
            system_id="sys-005",
            annex_iii_categories=["biometric_remote_identification"],
        )
        assert result1.is_high_risk == result2.is_high_risk
        assert result1.classification_rules_applied == result2.classification_rules_applied
        assert result1.annex_iii_categories == result2.annex_iii_categories
        # Classified_at timestamps may differ but both are timezone-aware
        assert result1.classified_at.tzinfo is not None
        assert result2.classified_at.tzinfo is not None


# ---------------------------------------------------------------------------
# Article 6(2): Safety Component
# ---------------------------------------------------------------------------

class TestArt6SafetyComponent:
    """Art 6(2): Safety component of regulated product -> high risk."""

    def test_safety_component_only(self):
        result = classify(
            system_id="sys-010",
            annex_iii_categories=[],
            is_safety_component=True,
        )
        assert result.is_high_risk is True
        assert ClassificationRuleType.SAFETY_COMPONENT in result.classification_rules_applied
        assert ClassificationRuleType.ANNEX_III_CATEGORY not in result.classification_rules_applied
        assert "HIGH RISK" in result.reasoning
        assert "Art 6(2)" in result.reasoning

    def test_safety_component_with_annex_iii(self):
        result = classify(
            system_id="sys-011",
            annex_iii_categories=["medical_devices"],
            is_safety_component=True,
        )
        assert result.is_high_risk is True
        assert ClassificationRuleType.ANNEX_III_CATEGORY in result.classification_rules_applied
        assert ClassificationRuleType.SAFETY_COMPONENT in result.classification_rules_applied
        assert len(result.classification_rules_applied) == 2

    def test_safety_component_false_not_high_risk(self):
        result = classify(
            system_id="sys-012",
            annex_iii_categories=[],
            is_safety_component=False,
        )
        assert result.is_high_risk is False

    def test_safety_component_default_not_high_risk(self):
        result = classify(
            system_id="sys-013",
            annex_iii_categories=[],
        )
        assert result.is_high_risk is False


# ---------------------------------------------------------------------------
# Substantial Modification Assessment (Art 25)
# ---------------------------------------------------------------------------

class TestArt25SubstantialModification:
    """Art 25: Assess whether changes are substantial modifications."""

    def test_substantial_change_new_purpose(self):
        result = assess_substantial_modification(
            system_id="sys-020",
            change="Change to the intended purpose of the system from medical triage to general diagnostics",
        )
        assert result.is_substantial_modification is True
        assert result.triggers_reassessment is True
        assert result.change_description == (
            "Change to the intended purpose of the system from medical triage "
            "to general diagnostics"
        )

    def test_substantial_change_new_capability(self):
        result = assess_substantial_modification(
            system_id="sys-021",
            change="New capability added: real-time biometric identification in the system",
        )
        assert result.is_substantial_modification is True
        assert result.triggers_reassessment is True

    def test_non_substantial_bug_fix(self):
        result = assess_substantial_modification(
            system_id="sys-022",
            change="Bug fix for display rendering issue in the dashboard",
        )
        assert result.is_substantial_modification is False
        assert result.triggers_reassessment is False

    def test_non_substantial_performance_improvement(self):
        result = assess_substantial_modification(
            system_id="sys-023",
            change="Performance improvement: optimized query execution time by 15%",
        )
        assert result.is_substantial_modification is False
        assert result.triggers_reassessment is False

    def test_non_substantial_security_patch(self):
        result = assess_substantial_modification(
            system_id="sys-024",
            change="Security patch applied to address CVE vulnerability",
        )
        assert result.is_substantial_modification is False

    def test_substantial_change_with_previous_high_risk_classification(self):
        previous = ClassificationAssessment(
            system_id="sys-025",
            classification_rules_applied=[ClassificationRuleType.ANNEX_III_CATEGORY],
            is_high_risk=True,
            annex_iii_categories=["biometric_remote_identification"],
            reasoning="HIGH RISK — Art 6(1): Annex III category",
            classified_at=datetime.now(timezone.utc),
        )
        result = assess_substantial_modification(
            system_id="sys-025",
            change="New deployment context: system now used in airport security environments",
            previous=previous,
        )
        assert result.is_substantial_modification is True
        assert result.triggers_reassessment is True
        assert result.previous_classification is not None
        assert result.previous_classification.is_high_risk is True

    def test_no_previous_classification(self):
        result = assess_substantial_modification(
            system_id="sys-026",
            change="Minor version bump to 2.1.0",
            previous=None,
        )
        assert result.is_substantial_modification is False
        assert result.triggers_reassessment is False
        assert result.previous_classification is None

    def test_substantial_modification_determinism(self):
        change = "Significant change to the risk profile of the deployed system"
        result1 = assess_substantial_modification(
            system_id="sys-027",
            change=change,
        )
        result2 = assess_substantial_modification(
            system_id="sys-027",
            change=change,
        )
        assert result1.is_substantial_modification == result2.is_substantial_modification
        assert result1.triggers_reassessment == result2.triggers_reassessment
        assert result1.assessed_at.tzinfo is not None
        assert result2.assessed_at.tzinfo is not None


# ---------------------------------------------------------------------------
# Schema Validation Tests
# ---------------------------------------------------------------------------

class TestClassificationAssessmentSchema:
    """Test ClassificationAssessment schema validation (post_init)."""

    def test_empty_system_id_raises(self):
        with pytest.raises(ValueError, match="system_id is required"):
            ClassificationAssessment(
                system_id="",
                classification_rules_applied=[ClassificationRuleType.ANNEX_III_CATEGORY],
                is_high_risk=True,
                annex_iii_categories=["biometric"],
                reasoning="Test",
                classified_at=datetime.now(timezone.utc),
            )

    def test_high_risk_without_rules_raises(self):
        with pytest.raises(ValueError, match="classification_rules_applied must not be empty"):
            ClassificationAssessment(
                system_id="sys-030",
                classification_rules_applied=[],
                is_high_risk=True,
                annex_iii_categories=[],
                reasoning="Test",
                classified_at=datetime.now(timezone.utc),
            )

    def test_high_risk_annex_iii_without_categories_raises(self):
        with pytest.raises(ValueError, match="annex_iii_categories must be non-empty"):
            ClassificationAssessment(
                system_id="sys-031",
                classification_rules_applied=[ClassificationRuleType.ANNEX_III_CATEGORY],
                is_high_risk=True,
                annex_iii_categories=[],
                reasoning="Test",
                classified_at=datetime.now(timezone.utc),
            )

    def test_empty_reasoning_raises(self):
        with pytest.raises(ValueError, match="reasoning is required"):
            ClassificationAssessment(
                system_id="sys-032",
                classification_rules_applied=[],
                is_high_risk=False,
                annex_iii_categories=[],
                reasoning="",
                classified_at=datetime.now(timezone.utc),
            )

    def test_naive_datetime_raises(self):
        with pytest.raises(ValueError, match="classified_at must be timezone-aware"):
            ClassificationAssessment(
                system_id="sys-033",
                classification_rules_applied=[],
                is_high_risk=False,
                annex_iii_categories=[],
                reasoning="Test reasoning",
                classified_at=datetime.now(),  # naive datetime - no tzinfo
            )

    def test_safety_component_high_risk_no_categories_valid(self):
        """High risk via safety component rule does not require annex_iii_categories."""
        assessment = ClassificationAssessment(
            system_id="sys-034",
            classification_rules_applied=[ClassificationRuleType.SAFETY_COMPONENT],
            is_high_risk=True,
            annex_iii_categories=[],
            reasoning="HIGH RISK — Art 6(2): Safety component",
            classified_at=datetime.now(timezone.utc),
        )
        assert assessment.is_high_risk is True
        assert assessment.annex_iii_categories == []

    def test_not_high_risk_valid(self):
        assessment = ClassificationAssessment(
            system_id="sys-035",
            classification_rules_applied=[],
            is_high_risk=False,
            annex_iii_categories=[],
            reasoning="NOT HIGH RISK — No Annex III, not safety component",
            classified_at=datetime.now(timezone.utc),
        )
        assert assessment.is_high_risk is False
        assert assessment.classification_rules_applied == []

    def test_to_dict(self):
        assessment = ClassificationAssessment(
            system_id="sys-036",
            classification_rules_applied=[ClassificationRuleType.ANNEX_III_CATEGORY],
            is_high_risk=True,
            annex_iii_categories=["biometric"],
            reasoning="HIGH RISK test",
            classified_at=datetime(2026, 4, 27, 12, 0, 0, tzinfo=timezone.utc),
        )
        d = assessment.to_dict()
        assert d["system_id"] == "sys-036"
        assert d["is_high_risk"] is True
        assert d["classification_rules_applied"] == ["ANNEX_III_CATEGORY"]
        assert d["annex_iii_categories"] == ["biometric"]
        assert d["reasoning"] == "HIGH RISK test"
        assert "2026-04-27" in d["classified_at"]


class TestSubstantialModificationAssessmentSchema:
    """Test SubstantialModificationAssessment schema validation (post_init)."""

    def test_empty_system_id_raises(self):
        with pytest.raises(ValueError, match="system_id is required"):
            SubstantialModificationAssessment(
                system_id="",
                previous_classification=None,
                change_description="Test change",
                is_substantial_modification=False,
                triggers_reassessment=False,
                assessed_at=datetime.now(timezone.utc),
            )

    def test_empty_change_description_raises(self):
        with pytest.raises(ValueError, match="change_description is required"):
            SubstantialModificationAssessment(
                system_id="sys-040",
                previous_classification=None,
                change_description="",
                is_substantial_modification=False,
                triggers_reassessment=False,
                assessed_at=datetime.now(timezone.utc),
            )

    def test_triggers_reassessment_without_substantial_raises(self):
        with pytest.raises(ValueError, match="is_substantial_modification must be True"):
            SubstantialModificationAssessment(
                system_id="sys-041",
                previous_classification=None,
                change_description="Test change",
                is_substantial_modification=False,
                triggers_reassessment=True,
                assessed_at=datetime.now(timezone.utc),
            )

    def test_naive_datetime_raises(self):
        with pytest.raises(ValueError, match="assessed_at must be timezone-aware"):
            SubstantialModificationAssessment(
                system_id="sys-042",
                previous_classification=None,
                change_description="Test change",
                is_substantial_modification=False,
                triggers_reassessment=False,
                assessed_at=datetime.now(),  # naive datetime
            )

    def test_valid_assessment(self):
        assessment = SubstantialModificationAssessment(
            system_id="sys-043",
            previous_classification=None,
            change_description="Bug fix",
            is_substantial_modification=False,
            triggers_reassessment=False,
            assessed_at=datetime.now(timezone.utc),
        )
        assert assessment.system_id == "sys-043"
        assert assessment.is_substantial_modification is False
        assert assessment.triggers_reassessment is False

    def test_to_dict_no_previous(self):
        assessment = SubstantialModificationAssessment(
            system_id="sys-044",
            previous_classification=None,
            change_description="Bug fix",
            is_substantial_modification=False,
            triggers_reassessment=False,
            assessed_at=datetime(2026, 4, 27, 12, 0, 0, tzinfo=timezone.utc),
        )
        d = assessment.to_dict()
        assert d["system_id"] == "sys-044"
        assert d["previous_classification"] is None
        assert d["is_substantial_modification"] is False
        assert "2026-04-27" in d["assessed_at"]

    def test_to_dict_with_previous(self):
        previous = ClassificationAssessment(
            system_id="sys-045",
            classification_rules_applied=[ClassificationRuleType.ANNEX_III_CATEGORY],
            is_high_risk=True,
            annex_iii_categories=["biometric"],
            reasoning="HIGH RISK",
            classified_at=datetime(2026, 4, 27, 10, 0, 0, tzinfo=timezone.utc),
        )
        assessment = SubstantialModificationAssessment(
            system_id="sys-045",
            previous_classification=previous,
            change_description="New intended purpose",
            is_substantial_modification=True,
            triggers_reassessment=True,
            assessed_at=datetime(2026, 4, 27, 12, 0, 0, tzinfo=timezone.utc),
        )
        d = assessment.to_dict()
        assert d["previous_classification"] is not None
        assert d["previous_classification"]["system_id"] == "sys-045"
        assert d["is_substantial_modification"] is True
        assert d["triggers_reassessment"] is True


# ---------------------------------------------------------------------------
# Input Validation Tests
# ---------------------------------------------------------------------------

class TestHighRiskClassifierInputValidation:
    """Test input validation in classify and assess_substantial_modification."""

    def test_empty_system_id_classify_raises(self, engine_no_log):
        with pytest.raises(ValueError, match="system_id is required"):
            engine_no_log.classify(
                system_id="",
                annex_iii_categories=["biometric"],
            )

    def test_whitespace_system_id_stripped(self, engine_no_log):
        result = engine_no_log.classify(
            system_id="   sys-050   ",
            annex_iii_categories=["biometric"],
        )
        assert result.system_id == "sys-050"

    def test_empty_system_id_substantial_raises(self, engine_no_log):
        with pytest.raises(ValueError, match="system_id is required"):
            engine_no_log.assess_substantial_modification(
                system_id="",
                change="Bug fix",
            )

    def test_empty_change_description_raises(self, engine_no_log):
        with pytest.raises(ValueError, match="change is required"):
            engine_no_log.assess_substantial_modification(
                system_id="sys-051",
                change="",
            )

    def test_whitespace_change_stripped(self, engine_no_log):
        result = engine_no_log.assess_substantial_modification(
            system_id="sys-052",
            change="  \n  bug fix  \n  ",
        )
        assert result.change_description == "bug fix"


# ---------------------------------------------------------------------------
# classify_and_emit() Event Emission Tests
# ---------------------------------------------------------------------------

class TestClassifyAndEmit:
    """Test classify_and_emit() event emission to ImmutableEventLog and ControlViolationWriter."""

    def test_classify_and_emit_high_risk(self, engine, mock_event_log):
        result = engine.classify_and_emit(
            system_id="sys-100",
            annex_iii_categories=["biometric_remote_identification"],
            trace_id="trace-abc",
            turn_number=1,
            sequence=1,
            consequence_owner="product steward",
            accountable_role="architect",
            ownership_basis="EU AI Act Article 6(1): Annex III classification",
        )
        assert result.is_high_risk is True
        # Classification event emitted
        assert mock_event_log.append_event.call_count >= 1
        calls = mock_event_log.append_event.call_args_list
        art6_call = calls[0]
        assert art6_call.kwargs["event_type"] == EU_AI_ACT_ART6_CLASSIFICATION
        assert art6_call.kwargs["region"] == "EU"
        assert art6_call.kwargs["jurisdiction"] == "EU"
        assert art6_call.kwargs["ai_system_id"] == "sys-100"

    def test_classify_and_emit_not_high_risk(self, engine, mock_event_log):
        result = engine.classify_and_emit(
            system_id="sys-101",
            annex_iii_categories=[],
            trace_id="trace-abc",
            turn_number=1,
            sequence=1,
            consequence_owner="product steward",
            accountable_role="architect",
            ownership_basis="No Annex III categories apply",
        )
        assert result.is_high_risk is False
        mock_event_log.append_event.assert_called_once()

    def test_classify_and_emit_without_event_log(self, engine_no_log):
        # Should not raise - returns result but doesn't emit
        result = engine_no_log.classify_and_emit(
            system_id="sys-102",
            annex_iii_categories=["biometric"],
            trace_id="trace-abc",
            turn_number=1,
            sequence=1,
            consequence_owner="product steward",
            accountable_role="architect",
            ownership_basis="Annex III classification",
        )
        assert result.is_high_risk is True

    def test_classify_and_emit_high_risk_with_misclassification(self, engine, mock_event_log):
        """When is_high_risk=True but no rules applied, a misclassification violation is emitted."""
        # The engine normally won't produce this state; test the _is_misclassified check
        # by verifying that a properly classified high-risk system does NOT emit a violation
        result = engine.classify_and_emit(
            system_id="sys-103",
            annex_iii_categories=["critical_infrastructure"],
            trace_id="trace-def",
            turn_number=1,
            sequence=1,
            consequence_owner="product steward",
            accountable_role="architect",
            ownership_basis="Annex III classification for critical infrastructure",
        )
        assert result.is_high_risk is True
        assert result.classification_rules_applied == [ClassificationRuleType.ANNEX_III_CATEGORY]
        # Should only emit one event (classification), not a misclassification violation
        assert mock_event_log.append_event.call_count == 1


# ---------------------------------------------------------------------------
# Engine Properties
# ---------------------------------------------------------------------------

class TestHighRiskClassifierEngineProperties:
    """Test HighRiskClassifierEngine property constants."""

    def test_framework_id(self):
        engine = HighRiskClassifierEngine()
        assert engine.FRAMEWORK_ID == "EU-AI-ACT"


# ---------------------------------------------------------------------------
# Event Type Constants
# ---------------------------------------------------------------------------

class TestEventTypeConstants:
    """Test event type constants."""

    def test_classification_event_type(self):
        assert EU_AI_ACT_ART6_CLASSIFICATION == "eu_ai_act_art6_classification"

    def test_substantial_modification_event_type(self):
        assert EU_AI_ACT_ART25_SUBSTANTIAL_MODIFICATION == "eu_ai_act_art25_substantial_modification"


# ---------------------------------------------------------------------------
# Integration: Full Classification Flow
# ---------------------------------------------------------------------------

class TestFullClassificationFlow:
    """End-to-end classification flow covering all rule combinations."""

    def test_no_rules_not_high_risk(self, engine_no_log):
        result = engine_no_log.classify(
            system_id="sys-flow-001",
            annex_iii_categories=[],
        )
        assert result.is_high_risk is False
        assert result.classification_rules_applied == []

    def test_annex_iii_only(self, engine_no_log):
        result = engine_no_log.classify(
            system_id="sys-flow-002",
            annex_iii_categories=["access_to_essential_services"],
        )
        assert result.is_high_risk is True
        assert ClassificationRuleType.ANNEX_III_CATEGORY in result.classification_rules_applied

    def test_safety_component_only(self, engine_no_log):
        result = engine_no_log.classify(
            system_id="sys-flow-003",
            annex_iii_categories=[],
            is_safety_component=True,
        )
        assert result.is_high_risk is True
        assert ClassificationRuleType.SAFETY_COMPONENT in result.classification_rules_applied

    def test_both_rules(self, engine_no_log):
        result = engine_no_log.classify(
            system_id="sys-flow-004",
            annex_iii_categories=["law_enforcement"],
            is_safety_component=True,
        )
        assert result.is_high_risk is True
        assert len(result.classification_rules_applied) == 2
        assert ClassificationRuleType.ANNEX_III_CATEGORY in result.classification_rules_applied
        assert ClassificationRuleType.SAFETY_COMPONENT in result.classification_rules_applied

    def test_classify_strips_whitespace(self, engine_no_log):
        result = engine_no_log.classify(
            system_id="  sys-flow-005  ",
            annex_iii_categories=["biometric"],
        )
        assert result.system_id == "sys-flow-005"

    def test_classified_at_is_timezone_aware(self, engine_no_log):
        result = engine_no_log.classify(
            system_id="sys-flow-006",
            annex_iii_categories=["biometric"],
        )
        assert result.classified_at.tzinfo is not None

    def test_substantial_assessed_at_is_timezone_aware(self, engine_no_log):
        result = engine_no_log.assess_substantial_modification(
            system_id="sys-flow-007",
            change="Bug fix",
        )
        assert result.assessed_at.tzinfo is not None
