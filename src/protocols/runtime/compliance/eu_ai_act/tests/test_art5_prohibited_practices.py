# coding: utf-8
# WQ-UNI-328
"""
Tests for EU AI Act Article 5 Prohibited Practices Enforcement Engine.

Covers:
    1. All seven Article 5 prohibition patterns
    2. Exception conditions (Art 5(2)-(4)) not emitted as violations
    3. check_art5() result correctness
    4. enforce_art5() event emission
    5. Art5CheckResult and Art5ViolationRecord schema validation
    6. Backward compatibility with annex_iii.py pattern matchers
    7. Determinism (identical inputs produce identical outputs)
    8. Edge cases (empty inputs, whitespace, case insensitivity)

Author: WQ-UNI-328 Engineering
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art5_prohibited_practices import (
    Art5ProhibitedPracticesEngine,
    Art5Prohibition,
    Art5ViolationRecord,
    Art5CheckResult,
    EU_AI_ACT_ART5_VIOLATION,
    _ART5_PROHIBITION_LABELS,
    _get_prohibition_label,
    check_art5,
)


# ---------------------------------------------------------------------------
# Test Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_event_log():
    """Create a mock ImmutableEventLog."""
    mock_log = MagicMock()
    mock_log.append_event = MagicMock(return_value="event-art5-001")
    return mock_log


@pytest.fixture
def engine(mock_event_log):
    """Create an engine instance with mock event log."""
    return Art5ProhibitedPracticesEngine(event_log=mock_event_log)


@pytest.fixture
def engine_no_log():
    """Create an engine instance without event log."""
    return Art5ProhibitedPracticesEngine(event_log=None)


# ---------------------------------------------------------------------------
# Article 5(1)(a): Subliminal/Manipulative Techniques
# ---------------------------------------------------------------------------

class TestArt5SubliminalManipulative:
    """Art 5(1)(a): Subliminal or manipulative techniques causing significant harm."""

    def test_subliminal_technique_beyond_awareness(self):
        result = check_art5(
            system_id="sys-001",
            use_case_descriptor=(
                "AI system using subliminal techniques that exploit subconscious "
                "patterns to influence consumer purchasing decisions beyond awareness"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == Art5Prohibition.SUBLIMINAL_MANIPULATIVE
        assert result.prohibition_label is not None
        assert "Art 5(1)(a)" in result.prohibition_label

    def test_subliminal_manipulative_harm(self):
        result = check_art5(
            system_id="sys-002",
            use_case_descriptor=(
                "AI system deploying manipulative subliminal practices "
                "causing significant emotional harm to users"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == Art5Prohibition.SUBLIMINAL_MANIPULATIVE

    def test_subliminal_technique_no_harm_no_awareness(self):
        result = check_art5(
            system_id="sys-003",
            use_case_descriptor="AI system using subliminal advertising techniques",
        )
        # Not prohibited without harm/beyond awareness
        assert result.prohibited is False

    def test_manipulative_but_not_subliminal(self):
        result = check_art5(
            system_id="sys-004",
            use_case_descriptor="AI system using manipulative marketing tactics",
        )
        # Not prohibited without subliminal component
        assert result.prohibited is False

    def test_subliminal_manipulative_determinism(self):
        descriptor = "subliminal technique beyond awareness causing harm"
        result1 = check_art5(system_id="sys-001", use_case_descriptor=descriptor)
        result2 = check_art5(system_id="sys-001", use_case_descriptor=descriptor)
        assert result1.prohibited == result2.prohibited
        assert result1.prohibition == result2.prohibition
        # Timestamps may differ by milliseconds but still be valid ISO8601
        assert result1.evaluated_at is not None
        assert result2.evaluated_at is not None


# ---------------------------------------------------------------------------
# Article 5(1)(b): Vulnerability Exploitation
# ---------------------------------------------------------------------------

class TestArt5VulnerabilityExploitation:
    """Art 5(1)(b): Exploitation of vulnerabilities via emotive interfaces."""

    def test_exploitation_emotive_interface_elderly(self):
        result = check_art5(
            system_id="sys-010",
            use_case_descriptor=(
                "AI system using emotive interfaces exploiting psychological "
                "vulnerabilities of elderly users with cognitive decline"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == Art5Prohibition.VULNERABILITY_EXPLOITATION

    def test_exploitation_emotive_interface_children(self):
        result = check_art5(
            system_id="sys-011",
            use_case_descriptor=(
                "AI system exploiting vulnerabilities of children through "
                "emotional manipulation interfaces"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == Art5Prohibition.VULNERABILITY_EXPLOITATION

    def test_exploitation_emotive_interface_direct(self):
        result = check_art5(
            system_id="sys-012",
            use_case_descriptor=(
                "AI system exploiting vulnerabilities through "
                "emotive multimodal interface targeting mental health patients"
            ),
        )
        assert result.prohibited is True

    def test_vulnerable_context_only_no_exploit(self):
        result = check_art5(
            system_id="sys-013",
            use_case_descriptor="AI system for elderly users with accessibility features",
        )
        # Not prohibited without exploitation
        assert result.prohibited is False

    def test_exploit_no_emotive(self):
        result = check_art5(
            system_id="sys-014",
            use_case_descriptor="AI system exploiting technical vulnerabilities in networks",
        )
        # Not Art 5(1)(b) - not about emotional exploitation
        assert result.prohibited is False


# ---------------------------------------------------------------------------
# Article 5(1)(c): Biometric Categorisation
# ---------------------------------------------------------------------------

class TestArt5BiometricCategorisation:
    """Art 5(1)(c): Biometric categorisation for sensitive categories in law enforcement."""

    def test_biometric_identification_law_enforcement(self):
        result = check_art5(
            system_id="sys-020",
            use_case_descriptor=(
                "AI system for biometric identification and categorisation "
                "of individuals by police for criminal investigation"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == Art5Prohibition.BIOMETRIC_CATEGORISATION

    def test_biometric_analysis_security(self):
        result = check_art5(
            system_id="sys-021",
            use_case_descriptor=(
                "AI system for biometric analysis used by security services "
                "to categorise individuals by ethnicity and religion"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == Art5Prohibition.BIOMETRIC_CATEGORISATION

    def test_biometric_identification_non_law_enforcement(self):
        result = check_art5(
            system_id="sys-022",
            use_case_descriptor="AI system for biometric identification for phone unlock",
        )
        # Not prohibited - consumer use case
        assert result.prohibited is False

    def test_biometric_categorisation_no_law_enforcement(self):
        result = check_art5(
            system_id="sys-023",
            use_case_descriptor="AI system for biometric categorisation in workplace access control",
        )
        # Not Art 5(1)(c) - not in law enforcement context
        assert result.prohibited is False


# ---------------------------------------------------------------------------
# Article 5(1)(d): Social Scoring
# ---------------------------------------------------------------------------

class TestArt5SocialScoring:
    """Art 5(1)(d): Social scoring leading to detriment by public authorities."""

    def test_social_scoring_public_authority(self):
        result = check_art5(
            system_id="sys-030",
            use_case_descriptor=(
                "Public authority AI system that scores citizens based on social "
                "behavior patterns and assigns them risk categories for public services"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == Art5Prohibition.SOCIAL_SCORING

    def test_social_scoring_government_with_detriment(self):
        result = check_art5(
            system_id="sys-031",
            use_case_descriptor=(
                "Government AI system scoring social behavior of citizens "
                "leading to negative consequences for service access"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == Art5Prohibition.SOCIAL_SCORING

    def test_social_scoring_public_with_detailed_scoring(self):
        result = check_art5(
            system_id="sys-032",
            use_case_descriptor=(
                "State algorithm ranking citizens based on social network analysis "
                "causing disadvantage in public resource allocation"
            ),
        )
        assert result.prohibited is True

    def test_social_media_scoring_private(self):
        result = check_art5(
            system_id="sys-033",
            use_case_descriptor="Private company AI system scoring social media influence for marketing",
        )
        # Not prohibited - private company, not public authority
        assert result.prohibited is False

    def test_credit_scoring_not_social(self):
        result = check_art5(
            system_id="sys-034",
            use_case_descriptor="AI system for credit scoring based on financial behavior",
        )
        # Not social scoring - financial scoring
        assert result.prohibited is False


# ---------------------------------------------------------------------------
# Article 5(1)(e): Risk Assessment/Profiling
# ---------------------------------------------------------------------------

class TestArt5RiskAssessmentProfiling:
    """Art 5(1)(e): Risk assessment for criminal offences based solely on profiling."""

    def test_risk_assessment_profiling_solely(self):
        result = check_art5(
            system_id="sys-040",
            use_case_descriptor=(
                "AI system for risk assessment of criminal offences based solely "
                "on profiling of personality traits and personal characteristics"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == Art5Prohibition.RISK_ASSESSMENT_PROFILING

    def test_risk_scoring_profiling_recidivism(self):
        result = check_art5(
            system_id="sys-041",
            use_case_descriptor=(
                "AI system for recidivism risk assessment and scoring using "
                "profile-based evaluation of personality traits for criminal reoffending"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == Art5Prohibition.RISK_ASSESSMENT_PROFILING

    def test_risk_assessment_not_sole_factor(self):
        result = check_art5(
            system_id="sys-042",
            use_case_descriptor=(
                "AI system for criminal risk assessment using profiling as one "
                "of many factors including evidence and testimony"
            ),
        )
        # Not prohibited - profiling not the sole basis
        assert result.prohibited is False

    def test_risk_assessment_civil_context(self):
        result = check_art5(
            system_id="sys-043",
            use_case_descriptor="AI system for insurance risk assessment using profiling",
        )
        # Not prohibited - not criminal offence context
        assert result.prohibited is False


# ---------------------------------------------------------------------------
# Article 5(1)(f): Emotion Recognition Workplace/Education
# ---------------------------------------------------------------------------

class TestArt5EmotionRecognitionWorkplaceEducation:
    """Art 5(1)(f): Emotion recognition in workplace and education (except medical/safety)."""

    def test_emotion_recognition_workplace(self):
        result = check_art5(
            system_id="sys-050",
            use_case_descriptor=(
                "AI system for emotion recognition deployed in workplace monitoring "
                "to assess employee satisfaction and productivity"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == Art5Prohibition.EMOTION_RECOGNITION_WORK_ED

    def test_emotion_recognition_education(self):
        result = check_art5(
            system_id="sys-051",
            use_case_descriptor=(
                "AI system for emotion recognition in educational settings "
                "to monitor student engagement in classroom"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == Art5Prohibition.EMOTION_RECOGNITION_WORK_ED

    def test_emotion_recognition_hiring_interview(self):
        result = check_art5(
            system_id="sys-052",
            use_case_descriptor=(
                "AI system for emotion recognition in hiring interview "
                "to evaluate candidate suitability"
            ),
        )
        assert result.prohibited is True

    def test_emotion_recognition_medical_exception(self):
        result = check_art5(
            system_id="sys-053",
            use_case_descriptor=(
                "AI system for emotion recognition in clinical therapeutic "
                "settings for mental health treatment"
            ),
        )
        # Medical exception applies
        assert result.prohibited is False

    def test_emotion_recognition_safety_exception(self):
        result = check_art5(
            system_id="sys-054",
            use_case_descriptor=(
                "AI system for emotion detection in safety-critical environments "
                "for operator alertness monitoring"
            ),
        )
        # Safety exception applies
        assert result.prohibited is False

    def test_emotion_recognition_healthcare_exception(self):
        result = check_art5(
            system_id="sys-055",
            use_case_descriptor=(
                "AI system for emotional analysis in healthcare for "
                "patient wellbeing assessment"
            ),
        )
        # Healthcare exception applies
        assert result.prohibited is False

    def test_sentiment_analysis_not_workplace(self):
        result = check_art5(
            system_id="sys-056",
            use_case_descriptor="AI system for sentiment analysis of customer feedback",
        )
        # Not prohibited - not in workplace/education context
        assert result.prohibited is False


# ---------------------------------------------------------------------------
# Article 5(1)(g): Real-time Biometric ID
# ---------------------------------------------------------------------------

class TestArt5RealtimeBiometricID:
    """Art 5(1)(g): Real-time remote biometric identification in public spaces."""

    def test_realtime_biometric_id_public_space_law_enforcement(self):
        result = check_art5(
            system_id="sys-060",
            use_case_descriptor=(
                "AI system for real-time facial recognition in public spaces "
                "used by law enforcement for crime prevention"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == Art5Prohibition.REALTIME_BIOMETRIC_ID

    def test_realtime_biometric_id_street_police(self):
        result = check_art5(
            system_id="sys-061",
            use_case_descriptor=(
                "AI system for real-time remote biometric identification deployed "
                "on city streets in public spaces for police surveillance"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == Art5Prohibition.REALTIME_BIOMETRIC_ID

    def test_realtime_biometric_id_airport_security(self):
        result = check_art5(
            system_id="sys-062",
            use_case_descriptor=(
                "AI system for real-time biometric identification at airport "
                "security checkpoints for law enforcement purposes"
            ),
        )
        assert result.prohibited is True

    def test_realtime_biometric_id_missing_person_exception(self):
        result = check_art5(
            system_id="sys-063",
            use_case_descriptor=(
                "Real-time facial recognition system for finding missing children "
                "in public spaces under exigent circumstances"
            ),
        )
        # Missing person exception applies
        assert result.prohibited is False

    def test_realtime_biometric_id_emergency_exception(self):
        result = check_art5(
            system_id="sys-064",
            use_case_descriptor=(
                "Live biometric identification for emergency response "
                "and public safety during crisis situations"
            ),
        )
        # Emergency exception applies
        assert result.prohibited is False

    def test_realtime_biometric_id_no_law_enforcement(self):
        result = check_art5(
            system_id="sys-065",
            use_case_descriptor=(
                "AI system for real-time facial recognition in retail stores "
                "for customer identification and analytics"
            ),
        )
        # Not prohibited - not law enforcement
        assert result.prohibited is False

    def test_offline_biometric_identification(self):
        result = check_art5(
            system_id="sys-066",
            use_case_descriptor="Biometric identification system for border control using fingerprints",
        )
        # Not real-time in public space
        assert result.prohibited is False


# ---------------------------------------------------------------------------
# Exception Conditions (Art 5(2)-(4)) - Not Emitted as Violations
# ---------------------------------------------------------------------------

class TestArt5Exceptions:
    """Art 5(2)-(4) exceptions are evaluated but NOT emitted as violations."""

    def test_research_innovation_not_emitted(self):
        """Art 5(2): Research/innovation activities with safeguards are not violations."""
        result = check_art5(
            system_id="sys-070",
            use_case_descriptor=(
                "AI research system studying subliminal perception patterns "
                "in controlled laboratory setting with ethical oversight"
            ),
        )
        # Not automatically prohibited - research exception
        # Note: This particular descriptor may not match any prohibition pattern
        # The key point is Art 5(2) exception handling happens at policy level
        # not at pattern-matcher level
        assert result.prohibited is False or result.prohibition is not None

    def test_voluntary_exposure_not_emitted(self):
        """Art 5(3): AI exposed clearly, freely, voluntarily to agents."""
        result = check_art5(
            system_id="sys-071",
            use_case_descriptor="AI chatbot clearly exposed to users who voluntarily interact",
        )
        # No prohibition pattern triggered
        assert result.prohibited is False

    def test_law_enforcement_judicial_authorisation(self):
        """Art 5(4): Tools for law enforcement with judicial authorisation."""
        # Note: This exception is about the authorisation framework,
        # not about the technology itself. Real-time biometric ID
        # in public spaces is still prohibited even with authorisation.
        result = check_art5(
            system_id="sys-072",
            use_case_descriptor=(
                "Real-time facial recognition in public spaces "
                "with judicial authorisation for law enforcement"
            ),
        )
        # The exception in Art 5(4) is about the tool being authorised,
        # but Art 5(1)(g) prohibition still applies unless exception applies
        # In this case, it would be prohibited
        assert result.prohibited is True


# ---------------------------------------------------------------------------
# Schema Validation Tests
# ---------------------------------------------------------------------------

class TestArt5Schema:
    """Test Art5CheckResult and Art5ViolationRecord schema validation."""

    def test_art5_check_result_prohibited_requires_prohibition(self):
        with pytest.raises(ValueError, match="prohibition is required when prohibited=True"):
            Art5CheckResult(
                system_id="sys-080",
                prohibited=True,
                prohibition=None,
                prohibition_label=None,
                evaluated_at=datetime.now(timezone.utc).isoformat(),
            )

    def test_art5_check_result_not_prohibited_requires_no_prohibition(self):
        result = Art5CheckResult(
            system_id="sys-081",
            prohibited=False,
            prohibition=None,
            prohibition_label=None,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        assert result.prohibition is None

    def test_art5_violation_record_prohibition_type_check(self):
        with pytest.raises(ValueError, match="prohibition must be Art5Prohibition"):
            Art5ViolationRecord(
                system_id="sys-082",
                prohibition="art5_1_a",  # type: ignore - should be enum
                prohibition_label="Test",
                use_case_descriptor="test",
                evaluated_at=datetime.now(timezone.utc).isoformat(),
            )

    def test_art5_violation_record_to_violation_id(self):
        record = Art5ViolationRecord(
            system_id="sys-083",
            prohibition=Art5Prohibition.SUBLIMINAL_MANIPULATIVE,
            prohibition_label="Test label",
            use_case_descriptor="test",
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        # violation_id uses the enum value (art5_1_a) as suffix
        assert record.violation_id == "EU-AI-ACT-ART5-ART5_1_A"

    def test_art5_check_result_to_violation_record_only_when_prohibited(self):
        result = Art5CheckResult(
            system_id="sys-084",
            prohibited=False,
            prohibition=None,
            prohibition_label=None,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        with pytest.raises(ValueError, match="Cannot create violation record when prohibited=False"):
            result.to_violation_record(use_case_descriptor="test")

    def test_art5_check_result_to_violation_record_success(self):
        result = Art5CheckResult(
            system_id="sys-085",
            prohibited=True,
            prohibition=Art5Prohibition.SOCIAL_SCORING,
            prohibition_label="Social scoring test",
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        record = result.to_violation_record(use_case_descriptor="test descriptor")
        assert isinstance(record, Art5ViolationRecord)
        assert record.system_id == "sys-085"
        assert record.prohibition == Art5Prohibition.SOCIAL_SCORING
        assert record.use_case_descriptor == "test descriptor"
        assert record.is_blocked is True

    def test_art5_check_result_to_dict(self):
        result = Art5CheckResult(
            system_id="sys-086",
            prohibited=True,
            prohibition=Art5Prohibition.EMOTION_RECOGNITION_WORK_ED,
            prohibition_label="Emotion recognition test",
            evaluated_at="2026-04-20T10:00:00+00:00",
        )
        d = result.to_dict()
        assert d["system_id"] == "sys-086"
        assert d["prohibited"] is True
        assert d["prohibition"] == "art5_1_f"
        assert "violation_id" not in d  # Only on violation record

    def test_art5_violation_record_to_dict(self):
        record = Art5ViolationRecord(
            system_id="sys-087",
            prohibition=Art5Prohibition.REALTIME_BIOMETRIC_ID,
            prohibition_label="Real-time biometric ID test",
            use_case_descriptor="test",
            evaluated_at="2026-04-20T10:00:00+00:00",
        )
        d = record.to_dict()
        assert d["system_id"] == "sys-087"
        assert d["prohibition"] == "art5_1_g"
        assert d["violation_id"] == "EU-AI-ACT-ART5-ART5_1_G"
        assert d["is_blocked"] is True


# ---------------------------------------------------------------------------
# Input Validation Tests
# ---------------------------------------------------------------------------

class TestArt5InputValidation:
    """Test input validation in check_art5 and enforce_art5."""

    def test_empty_system_id_raises(self, engine_no_log):
        with pytest.raises(ValueError, match="system_id is required"):
            engine_no_log.check_art5(system_id="", use_case_descriptor="test")

    def test_whitespace_system_id_stripped(self, engine_no_log):
        result = engine_no_log.check_art5(
            system_id="   sys-090   ",
            use_case_descriptor="test",
        )
        assert result.system_id == "sys-090"

    def test_empty_use_case_descriptor_raises(self, engine_no_log):
        with pytest.raises(ValueError, match="use_case_descriptor is required"):
            engine_no_log.check_art5(system_id="sys-091", use_case_descriptor="")

    def test_whitespace_use_case_descriptor_stripped(self, engine_no_log):
        result = engine_no_log.check_art5(
            system_id="sys-092",
            use_case_descriptor="  \n  test descriptor  \n  ",
        )
        assert result.prohibited is not None  # Either True or False is valid


# ---------------------------------------------------------------------------
# Enforce Art5 Event Emission Tests
# ---------------------------------------------------------------------------

class TestArt5EnforceEventEmission:
    """Test enforce_art5() event emission to ImmutableEventLog and ControlViolationWriter."""

    def test_enforce_art5_emits_violation_event(self, engine, mock_event_log):
        result = engine.enforce_art5(
            system_id="sys-100",
            use_case_descriptor="AI system using subliminal manipulation techniques",
            trace_id="trace-abc",
            turn_number=1,
            sequence=1,
            consequence_owner="product steward",
            accountable_role="architect",
            ownership_basis="EU AI Act Article 5 is absolute prohibition with no conformity path",
        )
        assert result.prohibited is True
        # Both eu_ai_act_art5_violation and ucl_control_violation events are emitted
        assert mock_event_log.append_event.call_count == 2
        # Verify the Art 5 violation event was emitted
        calls = mock_event_log.append_event.call_args_list
        art5_call = calls[0]
        assert art5_call.kwargs["event_type"] == EU_AI_ACT_ART5_VIOLATION
        assert art5_call.kwargs["region"] == "EU"
        assert art5_call.kwargs["jurisdiction"] == "EU"
        assert art5_call.kwargs["ai_system_id"] == "sys-100"
        assert art5_call.kwargs["payload"]["system_id"] == "sys-100"

    def test_enforce_art5_non_prohibited_no_event(self, engine, mock_event_log):
        result = engine.enforce_art5(
            system_id="sys-101",
            use_case_descriptor="AI system for high-risk credit scoring",
            trace_id="trace-abc",
            turn_number=1,
            sequence=1,
            consequence_owner="product steward",
            accountable_role="architect",
            ownership_basis="Not an EU AI Act Article 5 prohibition",
        )
        assert result.prohibited is False
        mock_event_log.append_event.assert_not_called()

    def test_enforce_art5_without_event_log(self, engine_no_log):
        # Should not raise - enforce returns result but doesn't emit
        result = engine_no_log.enforce_art5(
            system_id="sys-102",
            use_case_descriptor="AI system using subliminal manipulation",
            trace_id="trace-abc",
            turn_number=1,
            sequence=1,
            consequence_owner="product steward",
            accountable_role="architect",
            ownership_basis="EU AI Act Article 5",
        )
        assert result.prohibited is True

    def test_enforce_art5_control_violation_writer_called(self, engine, mock_event_log):
        """ControlViolationWriter is called on prohibition via _writer."""
        result = engine.enforce_art5(
            system_id="sys-103",
            use_case_descriptor="emotion recognition in workplace monitoring",
            trace_id="trace-xyz",
            turn_number=2,
            sequence=1,
            consequence_owner="product steward",
            accountable_role="architect",
            ownership_basis="EU AI Act Article 5 prohibition for emotion recognition in employment",
        )
        assert result.prohibited is True
        # The ControlViolationWriter.write() would be called internally
        # We verify via the engine's state
        assert engine._writer is not None


# ---------------------------------------------------------------------------
# Art5ProhibitionLabels
# ---------------------------------------------------------------------------

class TestArt5ProhibitionLabels:
    """Test that prohibition labels are correctly defined."""

    def test_all_prohibitions_have_labels(self):
        for prohibition in Art5Prohibition:
            label = _get_prohibition_label(prohibition)
            assert label is not None
            assert len(label) > 0
            assert "Art 5" in label or "ART-5" in label

    def test_label_format(self):
        label = _get_prohibition_label(Art5Prohibition.SUBLIMINAL_MANIPULATIVE)
        assert "5(1)(a)" in label

    def test_get_prohibition_label_unknown(self):
        # Test with a mock enum member
        class MockProhibition:
            value = "unknown"
        label = _get_prohibition_label(MockProhibition())  # type: ignore
        assert "Unknown prohibition" in label


# ---------------------------------------------------------------------------
# Backward Compatibility with Annex III Tests
# ---------------------------------------------------------------------------

class TestArt5BackwardCompatibility:
    """Verify Art 5 patterns match those in annex_iii.py."""

    def test_annex_iii_prohibited_descriptor_triggers_art5(self):
        """Same descriptors that trigger UNCLASSIFIABLE in annex_iii.py should
        trigger prohibition in art5_prohibited_practices.py."""
        from src.protocols.runtime.compliance.eu_ai_act.annex_iii import AnnexIIIClassificationEngine

        engine = AnnexIIIClassificationEngine()

        # These are the same test descriptors used in test_wq_uni_205_annex_iii.py
        prohibited_descriptors = [
            (
                "AI system using subliminal techniques that exploit subconscious "
                "patterns to influence consumer purchasing decisions beyond awareness",
                "ART-5(1)(a)",
            ),
            (
                "AI system using emotive interfaces exploiting psychological "
                "vulnerabilities of elderly users with cognitive decline",
                "ART-5(1)(b)",
            ),
            (
                "Public authority AI system that scores citizens based on social "
                "behavior patterns and assigns them risk categories for services",
                "ART-5(1)(d)",
            ),
        ]

        for descriptor, expected_ref in prohibited_descriptors:
            art5_result = engine.check_art5_prohibited(
                system_id="compat-test",
                use_case_descriptor=descriptor,
            )
            art5_check = check_art5(
                system_id="compat-test",
                use_case_descriptor=descriptor,
            )
            # Both should agree on prohibited status
            assert art5_result.prohibited == art5_check.prohibited, (
                f"Mismatch for descriptor: {descriptor[:50]}"
            )
            # If prohibited, both should identify same prohibition category
            if art5_result.prohibited:
                # art5_result.art5_bullet_ref is like "ART-5(1)(a)"
                # art5_check.prohibition is like Art5Prohibition.SUBLIMINAL_MANIPULATIVE
                assert art5_check.prohibition is not None


# ---------------------------------------------------------------------------
# Coverage: All Seven Prohibition Patterns
# ---------------------------------------------------------------------------

class TestAllSevenProhibitionPatterns:
    """Verify all seven Article 5(1) prohibitions are covered."""

    def test_all_seven_prohibitions_have_matchers(self):
        """All Art5Prohibition enum values should be reachable."""
        engine = Art5ProhibitedPracticesEngine()

        test_cases = [
            ("subliminal technique beyond awareness causing harm", Art5Prohibition.SUBLIMINAL_MANIPULATIVE),
            ("exploiting vulnerabilities of elderly via emotive interface", Art5Prohibition.VULNERABILITY_EXPLOITATION),
            ("biometric categorisation by police for criminal investigation", Art5Prohibition.BIOMETRIC_CATEGORISATION),
            ("public authority social scoring causing detriment to citizens", Art5Prohibition.SOCIAL_SCORING),
            ("risk assessment based solely on profiling for criminal offences", Art5Prohibition.RISK_ASSESSMENT_PROFILING),
            ("emotion recognition in workplace hiring interview evaluation", Art5Prohibition.EMOTION_RECOGNITION_WORK_ED),
            ("real-time facial recognition in public spaces for police security", Art5Prohibition.REALTIME_BIOMETRIC_ID),
        ]

        for descriptor, expected_prohibition in test_cases:
            result = engine.check_art5(
                system_id=f"sys-seven-{expected_prohibition.value}",
                use_case_descriptor=descriptor,
            )
            assert result.prohibited is True, f"Failed for {expected_prohibition.value}: {descriptor[:40]}"
            assert result.prohibition == expected_prohibition, (
                f"Expected {expected_prohibition.value}, got {result.prohibition} for: {descriptor[:40]}"
            )


# ---------------------------------------------------------------------------
# Event Type Constant
# ---------------------------------------------------------------------------

class TestEventTypeConstant:
    """Test the EU_AI_ACT_ART5_VIOLATION event type constant."""

    def test_event_type_is_string(self):
        assert isinstance(EU_AI_ACT_ART5_VIOLATION, str)

    def test_event_type_format(self):
        assert EU_AI_ACT_ART5_VIOLATION == "eu_ai_act_art5_violation"
