"""
runtime/compliance/tests/test_jurisdiction_applicability.py — Tests for WQ-UNI-080

Tests for JurisdictionApplicabilityEngine: jurisdiction applicability resolution.
"""

from datetime import datetime, timezone
import pytest

from src.protocols.runtime.compliance.jurisdiction_applicability import (
    JurisdictionApplicabilityEngine,
    JurisdictionApplicabilityReport,
    JurisdictionApplicabilityState,
    JurisdictionTrigger,
    JurisdictionTriggerType,
    ApplicabilityStatus,
    JurisdictionApplicabilityError,
)


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_triggers() -> list:
    """Create sample jurisdiction triggers."""
    return [
        JurisdictionTrigger(
            trigger_id="deploy-eu-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="EU",
            basis="System deployed in EU region (AWS eu-west-1)",
            confidence_level="high",
        ),
        JurisdictionTrigger(
            trigger_id="data-subject-eu-001",
            trigger_type=JurisdictionTriggerType.DATA_SUBJECT,
            jurisdiction="EU",
            basis="System processes personal data of EU residents",
            confidence_level="high",
        ),
        JurisdictionTrigger(
            trigger_id="deploy-us-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="US",
            basis="System deployed in US region (AWS us-east-1)",
            confidence_level="high",
        ),
        JurisdictionTrigger(
            trigger_id="service-uk-001",
            trigger_type=JurisdictionTriggerType.SERVICE_AVAILABILITY,
            jurisdiction="UK",
            basis="Service available to UK users",
            confidence_level="medium",
        ),
    ]


# ---------------------------------------------------------------------------
# Test: Basic evaluation
# ---------------------------------------------------------------------------

def test_evaluate_with_triggers(sample_triggers: list) -> None:
    """Test evaluation with sample triggers."""
    engine = JurisdictionApplicabilityEngine()

    report = engine.evaluate(
        system_id="test-system",
        triggers=sample_triggers,
    )

    assert report.evaluated_system_id == "test-system"
    assert "EU" in report.applicable_jurisdictions
    assert "US" in report.applicable_jurisdictions
    assert "UK" in report.applicable_jurisdictions  # medium confidence → applicable
    assert report.total_triggers == 4
    assert report.high_confidence_count == 3


# ---------------------------------------------------------------------------
# Test: Error on empty system_id
# ---------------------------------------------------------------------------

def test_evaluate_requires_system_id() -> None:
    """Test that evaluate() requires non-empty system_id."""
    engine = JurisdictionApplicabilityEngine()

    with pytest.raises(JurisdictionApplicabilityError, match="system_id"):
        engine.evaluate(
            system_id="",
            triggers=[],
        )

    with pytest.raises(JurisdictionApplicabilityError, match="system_id"):
        engine.evaluate(
            system_id=None,  # type: ignore
            triggers=[],
        )


# ---------------------------------------------------------------------------
# Test: Error on empty triggers
# ---------------------------------------------------------------------------

def test_evaluate_requires_triggers() -> None:
    """Test that evaluate() requires at least one trigger."""
    engine = JurisdictionApplicabilityEngine()

    with pytest.raises(JurisdictionApplicabilityError, match="no triggers"):
        engine.evaluate(
            system_id="test-system",
            triggers=[],
        )


# ---------------------------------------------------------------------------
# Test: APPLICABLE status determination
# ---------------------------------------------------------------------------

def test_applicable_status_high_confidence() -> None:
    """Test APPLICABLE status with high-confidence triggers."""
    engine = JurisdictionApplicabilityEngine()
    triggers = [
        JurisdictionTrigger(
            trigger_id="deploy-eu-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="EU",
            basis="Deployed in EU",
            confidence_level="high",
        ),
    ]

    report = engine.evaluate(
        system_id="test-system",
        triggers=triggers,
    )

    assert "EU" in report.applicable_jurisdictions
    assert "EU" not in report.not_applicable_jurisdictions
    assert "EU" not in report.pending_review_jurisdictions


# ---------------------------------------------------------------------------
# Test: PENDING_REVIEW status determination
# ---------------------------------------------------------------------------

def test_pending_review_low_confidence() -> None:
    """Test PENDING_REVIEW status with low-confidence triggers."""
    engine = JurisdictionApplicabilityEngine()
    triggers = [
        JurisdictionTrigger(
            trigger_id="low-conf-001",
            trigger_type=JurisdictionTriggerType.DATA_FLOW,
            jurisdiction="JP",
            basis="Possible data flow to Japan",
            confidence_level="low",
        ),
    ]

    report = engine.evaluate(
        system_id="test-system",
        triggers=triggers,
    )

    assert "JP" in report.pending_review_jurisdictions
    assert "JP" not in report.applicable_jurisdictions


# ---------------------------------------------------------------------------
# Test: NOT_APPLICABLE status (opt-out)
# ---------------------------------------------------------------------------

def test_not_applicable_opt_out() -> None:
    """Test NOT_APPLICABLE status with explicit opt-out."""
    engine = JurisdictionApplicabilityEngine()
    triggers = [
        JurisdictionTrigger(
            trigger_id="opt-out-cn-001",
            trigger_type=JurisdictionTriggerType.SERVICE_AVAILABILITY,
            jurisdiction="CN",
            basis="Service opt-out: not available in China",
            confidence_level="high",
        ),
    ]

    report = engine.evaluate(
        system_id="test-system",
        triggers=triggers,
    )

    assert "CN" in report.not_applicable_jurisdictions


# ---------------------------------------------------------------------------
# Test: Regulatory framework mapping
# ---------------------------------------------------------------------------

def test_regulatory_frameworks_mapped() -> None:
    """Test that regulatory frameworks are mapped per jurisdiction."""
    engine = JurisdictionApplicabilityEngine()
    triggers = [
        JurisdictionTrigger(
            trigger_id="deploy-eu-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="EU",
            basis="Deployed in EU",
            confidence_level="high",
        ),
    ]

    report = engine.evaluate(
        system_id="test-system",
        triggers=triggers,
    )

    eu_state = next(s for s in report.all_states if s.jurisdiction == "EU")
    assert "GDPR" in eu_state.regulatory_frameworks
    assert "NIS2" in eu_state.regulatory_frameworks
    assert "EU-AI-ACT" in eu_state.regulatory_frameworks
    assert "DORA" in eu_state.regulatory_frameworks


# ---------------------------------------------------------------------------
# Test: Determinism
# ---------------------------------------------------------------------------

def test_evaluate_determinism() -> None:
    """Test that evaluation is deterministic."""
    engine = JurisdictionApplicabilityEngine()
    triggers = [
        JurisdictionTrigger(
            trigger_id="deploy-eu-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="EU",
            basis="Deployed in EU",
            confidence_level="high",
        ),
    ]

    report1 = engine.evaluate(system_id="test-system", triggers=triggers)
    report2 = engine.evaluate(system_id="test-system", triggers=triggers)

    assert report1.applicable_jurisdictions == report2.applicable_jurisdictions
    assert report1.total_triggers == report2.total_triggers
    assert report1.high_confidence_count == report2.high_confidence_count


# ---------------------------------------------------------------------------
# Test: has_pending_review property
# ---------------------------------------------------------------------------

def test_has_pending_review_property() -> None:
    """Test has_pending_review property."""
    engine = JurisdictionApplicabilityEngine()

    # With pending review
    triggers_pending = [
        JurisdictionTrigger(
            trigger_id="low-001",
            trigger_type=JurisdictionTriggerType.DATA_FLOW,
            jurisdiction="JP",
            basis="Possible data flow",
            confidence_level="low",
        ),
    ]
    report_pending = engine.evaluate(system_id="test", triggers=triggers_pending)
    assert report_pending.has_pending_review is True

    # Without pending review
    triggers_clean = [
        JurisdictionTrigger(
            trigger_id="deploy-eu-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="EU",
            basis="Deployed in EU",
            confidence_level="high",
        ),
    ]
    report_clean = engine.evaluate(system_id="test", triggers=triggers_clean)
    assert report_clean.has_pending_review is False


# ---------------------------------------------------------------------------
# Test: Trigger validation
# ---------------------------------------------------------------------------

def test_trigger_rejects_invalid_confidence() -> None:
    """Test that JurisdictionTrigger rejects invalid confidence levels."""
    with pytest.raises(ValueError, match="confidence_level"):
        JurisdictionTrigger(
            trigger_id="invalid-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="EU",
            basis="Test",
            confidence_level="invalid",  # type: ignore
        )


# ---------------------------------------------------------------------------
# Test: State to_dict method
# ---------------------------------------------------------------------------

def test_state_to_dict() -> None:
    """Test JurisdictionApplicabilityState.to_dict()."""
    trigger = JurisdictionTrigger(
        trigger_id="deploy-eu-001",
        trigger_type=JurisdictionTriggerType.DEPLOYMENT,
        jurisdiction="EU",
        basis="Deployed in EU",
        confidence_level="high",
    )

    state = JurisdictionApplicabilityState(
        jurisdiction="EU",
        status=ApplicabilityStatus.APPLICABLE,
        triggers=(trigger,),
        basis="EU applies",
        regulatory_frameworks=("GDPR", "NIS2"),
        determined_at="2026-04-14T12:00:00Z",
    )

    d = state.to_dict()
    assert d["jurisdiction"] == "EU"
    assert d["status"] == "applicable"
    assert len(d["triggers"]) == 1
    assert d["regulatory_frameworks"] == ["GDPR", "NIS2"]


# ---------------------------------------------------------------------------
# Test: Report to_dict method
# ---------------------------------------------------------------------------

def test_report_to_dict() -> None:
    """Test JurisdictionApplicabilityReport.to_dict()."""
    engine = JurisdictionApplicabilityEngine()
    triggers = [
        JurisdictionTrigger(
            trigger_id="deploy-eu-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="EU",
            basis="Deployed in EU",
            confidence_level="high",
        ),
    ]

    report = engine.evaluate(system_id="test-system", triggers=triggers)
    d = report.to_dict()

    assert d["evaluated_system_id"] == "test-system"
    assert d["applicable_jurisdictions"] == ["EU"]
    assert len(d["all_states"]) == 1


# ---------------------------------------------------------------------------
# Test: Multiple jurisdictions
# ---------------------------------------------------------------------------

def test_multiple_jurisdictions() -> None:
    """Test evaluation with multiple jurisdictions."""
    engine = JurisdictionApplicabilityEngine()
    triggers = [
        JurisdictionTrigger(
            trigger_id="deploy-eu-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="EU",
            basis="Deployed in EU",
            confidence_level="high",
        ),
        JurisdictionTrigger(
            trigger_id="deploy-us-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="US",
            basis="Deployed in US",
            confidence_level="high",
        ),
        JurisdictionTrigger(
            trigger_id="deploy-sg-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="SG",
            basis="Deployed in Singapore",
            confidence_level="high",
        ),
    ]

    report = engine.evaluate(system_id="multi-region-system", triggers=triggers)

    assert len(report.applicable_jurisdictions) == 3
    assert "EU" in report.applicable_jurisdictions
    assert "US" in report.applicable_jurisdictions
    assert "SG" in report.applicable_jurisdictions


# ---------------------------------------------------------------------------
# Test: applicable_count property
# ---------------------------------------------------------------------------

def test_applicable_count_property() -> None:
    """Test applicable_count property."""
    engine = JurisdictionApplicabilityEngine()
    triggers = [
        JurisdictionTrigger(
            trigger_id="deploy-eu-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="EU",
            basis="Deployed in EU",
            confidence_level="high",
        ),
        JurisdictionTrigger(
            trigger_id="deploy-us-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="US",
            basis="Deployed in US",
            confidence_level="high",
        ),
    ]

    report = engine.evaluate(system_id="test-system", triggers=triggers)

    assert report.applicable_count == 2


# ---------------------------------------------------------------------------
# Test: All trigger types
# ---------------------------------------------------------------------------

def test_all_trigger_types() -> None:
    """Test evaluation with all trigger types."""
    engine = JurisdictionApplicabilityEngine()
    triggers = [
        JurisdictionTrigger(
            trigger_id="deploy-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="EU",
            basis="Deployed in EU",
            confidence_level="high",
        ),
        JurisdictionTrigger(
            trigger_id="data-subject-001",
            trigger_type=JurisdictionTriggerType.DATA_SUBJECT,
            jurisdiction="EU",
            basis="EU data subjects",
            confidence_level="high",
        ),
        JurisdictionTrigger(
            trigger_id="service-001",
            trigger_type=JurisdictionTriggerType.SERVICE_AVAILABILITY,
            jurisdiction="UK",
            basis="Service available in UK",
            confidence_level="high",
        ),
        JurisdictionTrigger(
            trigger_id="data-flow-001",
            trigger_type=JurisdictionTriggerType.DATA_FLOW,
            jurisdiction="US",
            basis="Data transfer to US",
            confidence_level="high",
        ),
        JurisdictionTrigger(
            trigger_id="entity-001",
            trigger_type=JurisdictionTriggerType.ENTITY_TYPE,
            jurisdiction="EU",
            basis="Critical infrastructure entity",
            confidence_level="high",
        ),
    ]

    report = engine.evaluate(system_id="test-system", triggers=triggers)

    assert "EU" in report.applicable_jurisdictions
    assert "UK" in report.applicable_jurisdictions
    assert "US" in report.applicable_jurisdictions


# ---------------------------------------------------------------------------
# Test: Medium confidence triggers
# ---------------------------------------------------------------------------

def test_medium_confidence_triggers() -> None:
    """Test that medium confidence triggers result in APPLICABLE."""
    engine = JurisdictionApplicabilityEngine()
    triggers = [
        JurisdictionTrigger(
            trigger_id="medium-001",
            trigger_type=JurisdictionTriggerType.SERVICE_AVAILABILITY,
            jurisdiction="AU",
            basis="Service may be available in Australia",
            confidence_level="medium",
        ),
    ]

    report = engine.evaluate(system_id="test-system", triggers=triggers)

    assert "AU" in report.applicable_jurisdictions


# ---------------------------------------------------------------------------
# Test: Mixed confidence levels per jurisdiction
# ---------------------------------------------------------------------------

def test_mixed_confidence_levels() -> None:
    """Test jurisdiction with mixed confidence triggers."""
    engine = JurisdictionApplicabilityEngine()
    triggers = [
        JurisdictionTrigger(
            trigger_id="high-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="EU",
            basis="Deployed in EU",
            confidence_level="high",
        ),
        JurisdictionTrigger(
            trigger_id="low-001",
            trigger_type=JurisdictionTriggerType.DATA_FLOW,
            jurisdiction="EU",
            basis="Possible data flow",
            confidence_level="low",
        ),
    ]

    report = engine.evaluate(system_id="test-system", triggers=triggers)

    # High confidence should win
    assert "EU" in report.applicable_jurisdictions
    assert "EU" not in report.pending_review_jurisdictions


# ---------------------------------------------------------------------------
# Test: Empty jurisdiction name rejected
# ---------------------------------------------------------------------------

def test_empty_jurisdiction_name() -> None:
    """Test that empty jurisdiction names are handled."""
    engine = JurisdictionApplicabilityEngine()
    triggers = [
        JurisdictionTrigger(
            trigger_id="empty-001",
            trigger_type=JurisdictionTriggerType.DEPLOYMENT,
            jurisdiction="",
            basis="Empty jurisdiction",
            confidence_level="high",
        ),
    ]

    # Should still process but with empty jurisdiction key
    report = engine.evaluate(system_id="test-system", triggers=triggers)
    assert "" in report.applicable_jurisdictions


# ---------------------------------------------------------------------------
# Test: Known jurisdictions set
# ---------------------------------------------------------------------------

def test_known_jurisdictions_set() -> None:
    """Test that KNOWN_JURISDICTIONS contains expected values."""
    assert "EU" in JurisdictionApplicabilityEngine.KNOWN_JURISDICTIONS
    assert "US" in JurisdictionApplicabilityEngine.KNOWN_JURISDICTIONS
    assert "UK" in JurisdictionApplicabilityEngine.KNOWN_JURISDICTIONS
    assert "SG" in JurisdictionApplicabilityEngine.KNOWN_JURISDICTIONS


# ---------------------------------------------------------------------------
# Test: Jurisdiction frameworks mapping
# ---------------------------------------------------------------------------

def test_jurisdiction_frameworks_mapping() -> None:
    """Test that JURISDICTION_FRAMEWORKS contains expected mappings."""
    frameworks = JurisdictionApplicabilityEngine.JURISDICTION_FRAMEWORKS

    assert "GDPR" in frameworks["EU"]
    assert "NIS2" in frameworks["EU"]
    assert "CCPA" in frameworks["US"]
    assert "UK-GDPR" in frameworks["UK"]
    assert "LGPD" in frameworks["BR"]
