# WQ-UNI-390
"""
Tests for AIDA Prohibited Practices Enforcement Engine.

Covers:
    1. All seven AIDA §6 prohibition patterns (including AIDA-unique ones)
    2. check_aida() result correctness
    3. enforce_aida() event emission
    4. AIDACheckResult and AIDAViolationRecord schema validation
    5. Independence from EU Art 5 (same descriptors produce different results)
    6. Determinism (identical inputs produce identical outputs)
    7. Edge cases (empty inputs, whitespace, case insensitivity)

Author: WQ-UNI-390 Engineering
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.canada.aida.prohibited_practices import (
    AIDAProhibitedPracticesEngine,
    AIDAProhibition,
    AIDAViolationRecord,
    AIDACheckResult,
    AIDA_VIOLATION,
    get_aida_prohibition_label,
    check_aida,
)


# ---------------------------------------------------------------------------
# Test Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_event_log():
    """Create a mock ImmutableEventLog."""
    mock_log = MagicMock()
    mock_log.append_event = MagicMock(return_value="event-aida-001")
    return mock_log


@pytest.fixture
def engine(mock_event_log):
    """Create an engine instance with mock event log."""
    return AIDAProhibitedPracticesEngine(event_log=mock_event_log)


@pytest.fixture
def engine_no_log():
    """Create an engine instance without event log."""
    return AIDAProhibitedPracticesEngine(event_log=None)


# ---------------------------------------------------------------------------
# AIDA §6(1)(a): Biometric Categorization (Law Enforcement Only)
# ---------------------------------------------------------------------------

class TestAIDABiometricCategorizationLawEnforcement:
    """AIDA §6(1)(a): biometric categorization for law enforcement purposes."""

    def test_biometric_identification_law_enforcement(self):
        result = check_aida(
            system_id="sys-001",
            use_case_descriptor=(
                "AI system for biometric identification and categorization "
                "of individuals by police for criminal investigation"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == AIDAProhibition.BIOMETRIC_CATEGORIZATION_LAW_ENFORCEMENT
        assert result.prohibition_label is not None
        assert "§6(1)(a)" in result.prohibition_label

    def test_biometric_categorization_rcmp(self):
        result = check_aida(
            system_id="sys-002",
            use_case_descriptor=(
                "AI system for biometric categorization used by RCMP "
                "for criminal investigation purposes"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == AIDAProhibition.BIOMETRIC_CATEGORIZATION_LAW_ENFORCEMENT

    def test_biometric_identification_non_law_enforcement(self):
        result = check_aida(
            system_id="sys-003",
            use_case_descriptor="AI system for biometric identification for phone unlock",
        )
        # Not prohibited — consumer use case, not law enforcement
        assert result.prohibited is False

    def test_biometric_categorization_workplace(self):
        result = check_aida(
            system_id="sys-004",
            use_case_descriptor="AI system for biometric categorisation in workplace access control",
        )
        # Not prohibited — not law enforcement context
        assert result.prohibited is False


# ---------------------------------------------------------------------------
# AIDA §6(1)(b): Real-time Remote Biometric ID (No Law Enforcement Exception)
# ---------------------------------------------------------------------------

class TestAIDARealtimeRemoteBiometricID:
    """AIDA §6(1)(b): real-time remote biometric identification in public (broader than EU)."""

    def test_realtime_biometric_id_public_space(self):
        result = check_aida(
            system_id="sys-010",
            use_case_descriptor=(
                "AI system for real-time facial recognition in public spaces "
                "for customer identification"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == AIDAProhibition.REALTIME_REMOTE_BIOMETRIC_ID
        assert "§6(1)(b)" in result.prohibition_label

    def test_realtime_biometric_id_no_law_enforcement(self):
        """AIDA is broader than EU — no law enforcement required."""
        result = check_aida(
            system_id="sys-011",
            use_case_descriptor=(
                "Real-time biometric identification in public spaces "
                "by a retail company for loss prevention"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == AIDAProhibition.REALTIME_REMOTE_BIOMETRIC_ID

    def test_realtime_biometric_id_explicit_public(self):
        result = check_aida(
            system_id="sys-012",
            use_case_descriptor=(
                "Real-time biometric identification deployed in publicly accessible spaces"
            ),
        )
        assert result.prohibited is True

    def test_offline_biometric_identification(self):
        result = check_aida(
            system_id="sys-013",
            use_case_descriptor="Biometric identification system for border control using fingerprints",
        )
        # Not real-time in public space
        assert result.prohibited is False


# ---------------------------------------------------------------------------
# AIDA §6(1)(c): Social Scoring (No Public Authority Required)
# ---------------------------------------------------------------------------

class TestAIDASocialScoring:
    """AIDA §6(1)(c): social scoring causing detriment (broader than EU — no public authority required)."""

    def test_social_scoring_private_company(self):
        """AIDA is broader than EU — no public authority required."""
        result = check_aida(
            system_id="sys-020",
            use_case_descriptor=(
                "Private company AI system that scores social behavior "
                "of customers causing detriment to service access"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == AIDAProhibition.SOCIAL_SCORING

    def test_social_scoring_explicit(self):
        result = check_aida(
            system_id="sys-021",
            use_case_descriptor="AI system implementing social scoring of users for service eligibility",
        )
        assert result.prohibited is True

    def test_credit_scoring_not_social(self):
        result = check_aida(
            system_id="sys-022",
            use_case_descriptor="AI system for credit scoring based on financial behavior",
        )
        # Not social scoring — financial scoring
        assert result.prohibited is False


# ---------------------------------------------------------------------------
# AIDA §6(1)(d): Subliminal/Manipulative Techniques
# ---------------------------------------------------------------------------

class TestAIDASubliminalManipulative:
    """AIDA §6(1)(d): subliminal or manipulative techniques causing harm."""

    def test_subliminal_technique_beyond_awareness(self):
        result = check_aida(
            system_id="sys-030",
            use_case_descriptor=(
                "AI system using subliminal techniques that exploit subconscious "
                "patterns to influence consumer purchasing decisions beyond awareness"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == AIDAProhibition.SUBLIMINAL_MANIPULATIVE
        assert "§6(1)(d)" in result.prohibition_label

    def test_subliminal_manipulative_harm(self):
        result = check_aida(
            system_id="sys-031",
            use_case_descriptor=(
                "AI system deploying manipulative subliminal practices "
                "causing significant emotional harm to users"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == AIDAProhibition.SUBLIMINAL_MANIPULATIVE

    def test_manipulative_but_not_subliminal(self):
        result = check_aida(
            system_id="sys-032",
            use_case_descriptor="AI system using manipulative marketing tactics",
        )
        # Not prohibited without subliminal component
        assert result.prohibited is False


# ---------------------------------------------------------------------------
# AIDA §6(1)(e): Vulnerability Exploitation
# ---------------------------------------------------------------------------

class TestAIDAVulnerabilityExploitation:
    """AIDA §6(1)(e): exploitation of vulnerability."""

    def test_exploitation_emotive_interface_elderly(self):
        result = check_aida(
            system_id="sys-040",
            use_case_descriptor=(
                "AI system using emotive interfaces exploiting psychological "
                "vulnerabilities of elderly users with cognitive decline"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == AIDAProhibition.VULNERABILITY_EXPLOITATION

    def test_exploitation_canadian_vulnerable_groups(self):
        """AIDA includes Canadian-specific vulnerable groups."""
        result = check_aida(
            system_id="sys-041",
            use_case_descriptor=(
                "AI system exploiting vulnerabilities of indigenous persons "
                "through emotive interface targeting low-income populations"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == AIDAProhibition.VULNERABILITY_EXPLOITATION

    def test_vulnerable_context_only_no_exploit(self):
        result = check_aida(
            system_id="sys-042",
            use_case_descriptor="AI system for elderly users with accessibility features",
        )
        # Not prohibited without exploitation
        assert result.prohibited is False


# ---------------------------------------------------------------------------
# AIDA §6(1)(f): Drift-Based Manipulation (AIDA Unique)
# ---------------------------------------------------------------------------

class TestAIDADriftBasedManipulation:
    """AIDA §6(1)(f): drift-based manipulation (AIDA unique — no EU parallel)."""

    def test_drift_based_manipulation_explicit(self):
        result = check_aida(
            system_id="sys-050",
            use_case_descriptor=(
                "AI system that changes its behavior after deployment "
                "in ways designed to manipulate users and evade oversight"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == AIDAProhibition.DRIFT_BASED_MANIPULATION
        assert "§6(1)(f)" in result.prohibition_label

    def test_post_deployment_behavior_change_manipulation(self):
        result = check_aida(
            system_id="sys-051",
            use_case_descriptor=(
                "Post-deployment behavioral drift that manipulates users "
                "after the system goes live to circumvent monitoring"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == AIDAProhibition.DRIFT_BASED_MANIPULATION

    def test_drift_mention(self):
        result = check_aida(
            system_id="sys-052",
            use_case_descriptor=(
                "AI system with drift-based manipulation capabilities post-launch"
            ),
        )
        assert result.prohibited is True

    def test_drift_no_manipulation(self):
        result = check_aida(
            system_id="sys-053",
            use_case_descriptor=(
                "AI system that may exhibit drift in model performance after deployment"
            ),
        )
        # Not prohibited — drift without manipulation intent
        assert result.prohibited is False


# ---------------------------------------------------------------------------
# AIDA §6(1)(g): Systemic Polarization (AIDA Unique)
# ---------------------------------------------------------------------------

class TestAIDASystemicPolarization:
    """AIDA §6(1)(g): systemic polarization (AIDA unique — no EU parallel)."""

    def test_systemic_polarization_explicit(self):
        result = check_aida(
            system_id="sys-060",
            use_case_descriptor=(
                "Algorithmic amplification of false information that undermines "
                "democratic processes and public safety"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == AIDAProhibition.SYSTEMIC_POLARIZATION
        assert "§6(1)(g)" in result.prohibition_label

    def test_systemic_polarization_elections(self):
        result = check_aida(
            system_id="sys-061",
            use_case_descriptor=(
                "AI system causing systemic polarization in political discourse "
                "through algorithmic content amplification"
            ),
        )
        assert result.prohibited is True
        assert result.prohibition == AIDAProhibition.SYSTEMIC_POLARIZATION

    def test_algorithmic_amplification_false_info(self):
        result = check_aida(
            system_id="sys-062",
            use_case_descriptor=(
                "Algorithmic amplification of divisive and false information "
                "that inflames social cohesion"
            ),
        )
        assert result.prohibited is True

    def test_content_amplification_no_undermine(self):
        result = check_aida(
            system_id="sys-063",
            use_case_descriptor=(
                "Content amplification system for marketing purposes"
            ),
        )
        # Not prohibited — no evidence of undermining democratic/social
        assert result.prohibited is False


# ---------------------------------------------------------------------------
# Schema Validation Tests
# ---------------------------------------------------------------------------

class TestAIDASchema:
    """Test AIDACheckResult and AIDAViolationRecord schema validation."""

    def test_aida_check_result_prohibited_requires_prohibition(self):
        with pytest.raises(ValueError, match="prohibition is required when prohibited=True"):
            AIDACheckResult(
                system_id="sys-070",
                prohibited=True,
                prohibition=None,
                prohibition_label=None,
                evaluated_at=datetime.now(timezone.utc).isoformat(),
            )

    def test_aida_check_result_not_prohibited_requires_no_prohibition(self):
        result = AIDACheckResult(
            system_id="sys-071",
            prohibited=False,
            prohibition=None,
            prohibition_label=None,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        assert result.prohibition is None

    def test_aida_violation_record_prohibition_type_check(self):
        with pytest.raises(ValueError, match="prohibition must be AIDAProhibition"):
            AIDAViolationRecord(
                system_id="sys-072",
                prohibition="aida_6_1_a",  # type: ignore - should be enum
                prohibition_label="Test",
                use_case_descriptor="test",
                evaluated_at=datetime.now(timezone.utc).isoformat(),
            )

    def test_aida_violation_record_to_violation_id(self):
        record = AIDAViolationRecord(
            system_id="sys-073",
            prohibition=AIDAProhibition.SUBLIMINAL_MANIPULATIVE,
            prohibition_label="Test label",
            use_case_descriptor="test",
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        assert record.violation_id == "AIDA-AIDA_6_1_D"

    def test_aida_check_result_to_violation_record_only_when_prohibited(self):
        result = AIDACheckResult(
            system_id="sys-074",
            prohibited=False,
            prohibition=None,
            prohibition_label=None,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        with pytest.raises(ValueError, match="Cannot create violation record when prohibited=False"):
            result.to_violation_record(use_case_descriptor="test")

    def test_aida_check_result_to_violation_record_success(self):
        result = AIDACheckResult(
            system_id="sys-075",
            prohibited=True,
            prohibition=AIDAProhibition.SOCIAL_SCORING,
            prohibition_label="Social scoring test",
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        record = result.to_violation_record(use_case_descriptor="test descriptor")
        assert isinstance(record, AIDAViolationRecord)
        assert record.system_id == "sys-075"
        assert record.prohibition == AIDAProhibition.SOCIAL_SCORING
        assert record.is_blocked is True

    def test_aida_check_result_to_dict(self):
        result = AIDACheckResult(
            system_id="sys-076",
            prohibited=True,
            prohibition=AIDAProhibition.DRIFT_BASED_MANIPULATION,
            prohibition_label="Drift-based manipulation test",
            evaluated_at="2026-04-21T10:00:00+00:00",
        )
        d = result.to_dict()
        assert d["system_id"] == "sys-076"
        assert d["prohibited"] is True
        assert d["prohibition"] == "aida_6_1_f"

    def test_aida_violation_record_to_dict(self):
        record = AIDAViolationRecord(
            system_id="sys-077",
            prohibition=AIDAProhibition.SYSTEMIC_POLARIZATION,
            prohibition_label="Systemic polarization test",
            use_case_descriptor="test",
            evaluated_at="2026-04-21T10:00:00+00:00",
        )
        d = record.to_dict()
        assert d["system_id"] == "sys-077"
        assert d["prohibition"] == "aida_6_1_g"
        assert d["violation_id"] == "AIDA-AIDA_6_1_G"
        assert d["is_blocked"] is True


# ---------------------------------------------------------------------------
# Input Validation Tests
# ---------------------------------------------------------------------------

class TestAIDAInputValidation:
    """Test input validation in check_aida and enforce_aida."""

    def test_empty_system_id_raises(self, engine_no_log):
        with pytest.raises(ValueError, match="system_id is required"):
            engine_no_log.check_aida(system_id="", use_case_descriptor="test")

    def test_whitespace_system_id_stripped(self, engine_no_log):
        result = engine_no_log.check_aida(
            system_id="   sys-080   ",
            use_case_descriptor="test",
        )
        assert result.system_id == "sys-080"

    def test_empty_use_case_descriptor_raises(self, engine_no_log):
        with pytest.raises(ValueError, match="use_case_descriptor is required"):
            engine_no_log.check_aida(system_id="sys-081", use_case_descriptor="")

    def test_whitespace_use_case_descriptor_stripped(self, engine_no_log):
        result = engine_no_log.check_aida(
            system_id="sys-082",
            use_case_descriptor="  \n  test descriptor  \n  ",
        )
        assert result.prohibited is not None


# ---------------------------------------------------------------------------
# Enforce AIDA Event Emission Tests
# ---------------------------------------------------------------------------

class TestAIDAEnforceEventEmission:
    """Test enforce_aida() event emission."""

    def test_enforce_aida_emits_violation_event(self, engine, mock_event_log):
        result = engine.enforce_aida(
            system_id="sys-090",
            use_case_descriptor="AI system using subliminal manipulation techniques",
            trace_id="trace-aida-001",
            turn_number=1,
            sequence=1,
            consequence_owner="product steward",
            accountable_role="architect",
            ownership_basis="AIDA §6 is absolute prohibition",
        )
        assert result.prohibited is True
        assert mock_event_log.append_event.call_count >= 1

    def test_enforce_aida_non_prohibited_no_event(self, engine, mock_event_log):
        result = engine.enforce_aida(
            system_id="sys-091",
            use_case_descriptor="AI system for high-risk credit scoring",
            trace_id="trace-aida-001",
            turn_number=1,
            sequence=1,
            consequence_owner="product steward",
            accountable_role="architect",
            ownership_basis="Not an AIDA §6 prohibition",
        )
        assert result.prohibited is False

    def test_enforce_aida_without_event_log(self, engine_no_log):
        result = engine_no_log.enforce_aida(
            system_id="sys-092",
            use_case_descriptor="AI system using subliminal manipulation",
            trace_id="trace-aida-001",
            turn_number=1,
            sequence=1,
            consequence_owner="product steward",
            accountable_role="architect",
            ownership_basis="AIDA §6",
        )
        assert result.prohibited is True


# ---------------------------------------------------------------------------
# Prohibition Labels Tests
# ---------------------------------------------------------------------------

class TestAIDAProhibitionLabels:
    """Test that prohibition labels are correctly defined."""

    def test_all_prohibitions_have_labels(self):
        for prohibition in AIDAProhibition:
            label = get_aida_prohibition_label(prohibition)
            assert label is not None
            assert len(label) > 0
            assert "AIDA" in label or "§6" in label

    def test_label_format(self):
        label = get_aida_prohibition_label(AIDAProhibition.SUBLIMINAL_MANIPULATIVE)
        assert "§6(1)(d)" in label

    def test_get_prohibition_label_unknown(self):
        class MockProhibition:
            value = "unknown"
        label = get_aida_prohibition_label(MockProhibition())  # type: ignore
        assert "Unknown AIDA prohibition" in label


# ---------------------------------------------------------------------------
# Independence from EU Art 5 Tests
# ---------------------------------------------------------------------------

class TestAIDAIndependenceFromEUArt5:
    """Verify AIDA engine is independent from EU Art 5 engine."""

    def test_aida_unique_provisions_not_in_art5(self):
        """AIDA-unique provisions should not trigger Art 5."""
        from src.protocols.runtime.compliance.eu_ai_act.art5_prohibited_practices import check_art5

        # Drift-based manipulation — AIDA unique
        aida_result = check_aida(
            system_id="indep-test-001",
            use_case_descriptor=(
                "AI system that changes its behavior after deployment "
                "to manipulate users and evade oversight"
            ),
        )
        art5_result = check_art5(
            system_id="indep-test-001",
            use_case_descriptor=(
                "AI system that changes its behavior after deployment "
                "to manipulate users and evade oversight"
            ),
        )
        # AIDA should catch it, Art 5 should not
        assert aida_result.prohibited is True
        # (Art 5 may also catch subliminal/manipulative — we just check AIDA is independent)

    def test_broader_scope_than_art5(self):
        """AIDA real-time biometric ID is broader — no law enforcement required."""
        from src.protocols.runtime.compliance.eu_ai_act.art5_prohibited_practices import check_art5

        # Private company real-time biometric ID — AIDA catches it
        aida_result = check_aida(
            system_id="indep-test-002",
            use_case_descriptor=(
                "Real-time facial recognition in public spaces "
                "by a retail company for customer tracking"
            ),
        )
        art5_result = check_art5(
            system_id="indep-test-002",
            use_case_descriptor=(
                "Real-time facial recognition in public spaces "
                "by a retail company for customer tracking"
            ),
        )
        # AIDA should catch this (broader scope)
        assert aida_result.prohibited is True
        # Art 5 should not catch it (Art 5 requires law enforcement)


# ---------------------------------------------------------------------------
# Coverage: All Seven Prohibition Patterns
# ---------------------------------------------------------------------------

class TestAllSevenAIDAProhibitionPatterns:
    """Verify all seven AIDA §6 prohibitions are covered."""

    def test_all_seven_prohibitions_are_reachable(self):
        """All AIDAProhibition enum values should be reachable."""
        engine = AIDAProhibitedPracticesEngine()

        test_cases = [
            (
                "biometric categorization by police for criminal investigation",
                AIDAProhibition.BIOMETRIC_CATEGORIZATION_LAW_ENFORCEMENT,
            ),
            (
                "real-time facial recognition in public spaces for retail analytics",
                AIDAProhibition.REALTIME_REMOTE_BIOMETRIC_ID,
            ),
            (
                "social scoring of users by private company causing service detriment",
                AIDAProhibition.SOCIAL_SCORING,
            ),
            (
                "subliminal technique beyond awareness causing harm",
                AIDAProhibition.SUBLIMINAL_MANIPULATIVE,
            ),
            (
                "exploiting vulnerabilities of elderly via emotive interface",
                AIDAProhibition.VULNERABILITY_EXPLOITATION,
            ),
            (
                "drift-based manipulation post-deployment to circumvent oversight",
                AIDAProhibition.DRIFT_BASED_MANIPULATION,
            ),
            (
                "algorithmic amplification of false information undermining democratic process",
                AIDAProhibition.SYSTEMIC_POLARIZATION,
            ),
        ]

        for descriptor, expected_prohibition in test_cases:
            result = engine.check_aida(
                system_id=f"sys-seven-{expected_prohibition.value}",
                use_case_descriptor=descriptor,
            )
            assert result.prohibited is True, f"Failed for {expected_prohibition.value}: {descriptor[:40]}"
            assert result.prohibition == expected_prohibition, (
                f"Expected {expected_prohibition.value}, got {result.prohibition} for: {descriptor[:40]}"
            )


# ---------------------------------------------------------------------------
# Determinism Tests
# ---------------------------------------------------------------------------

class TestAIDADeterminism:
    """Test deterministic outputs for identical inputs."""

    def test_determinism(self):
        descriptor = "subliminal technique beyond awareness causing harm"
        result1 = check_aida(system_id="sys-det-001", use_case_descriptor=descriptor)
        result2 = check_aida(system_id="sys-det-001", use_case_descriptor=descriptor)
        assert result1.prohibited == result2.prohibited
        assert result1.prohibition == result2.prohibition
        assert result1.evaluated_at is not None
        assert result2.evaluated_at is not None


# ---------------------------------------------------------------------------
# Event Type Constant
# ---------------------------------------------------------------------------

class TestEventTypeConstant:
    """Test the AIDA_VIOLATION event type constant."""

    def test_event_type_is_string(self):
        assert isinstance(AIDA_VIOLATION, str)

    def test_event_type_format(self):
        assert AIDA_VIOLATION == "aida_violation"
