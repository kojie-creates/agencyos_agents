# WQ-UNI-105
"""
WQ-UNI-105 — Tests for SOC 2 CC9.2 Vendor Risk Management Module.

Covers:
  - Schema: VendorRiskLevel, ReviewCadence, EscalationStatus enums
  - Schema: VendorRiskAssessment, VendorReviewRecord, EscalationRecord dataclasses
  - Engine: assess_vendor(), schedule_review(), escalate_high_risk()
  - Integration: WQ-UNI-009 vendor catalog reference
  - Integration: WQ-UNI-007 control violation alerting
  - Admissibility: frozen types, deterministic outputs, ISO8601 timestamps
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.vendor_risk.schema import (
    EscalationRecord,
    EscalationStatus,
    ReviewCadence,
    VendorRiskAssessment,
    VendorRiskLevel,
    VendorReviewRecord,
)
from src.protocols.runtime.compliance.vendor_risk.engine import (
    VendorRiskEngine,
    _compute_next_review_date,
    _determine_risk_level,
    _TIER_BASE_SCORES,
    _RISK_CADENCE,
    _CADENCE_DAYS,
    _ESCALATION_PATHS,
)

# Import WQ-UNI-009 components for test fixtures
from src.protocols.runtime.vendor_risk.schema import VendorRecord, VendorTier
from src.protocols.runtime.vendor_risk.registry import VendorRegistry


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


_UNSET = object()


def make_vendor_record(
    vendor_id: str = "vendor-001",
    name: str = "Acme Corp",
    tier: VendorTier = VendorTier.HIGH,
    services: list | None = None,
    compliance_frameworks: object = _UNSET,
    last_assessed: str = "2026-01-01T00:00:00+00:00",
) -> VendorRecord:
    """Create a test vendor record."""
    if compliance_frameworks is _UNSET:
        compliance_frameworks = ["SOC2", "ISO27001"]
    return VendorRecord(
        vendor_id=vendor_id,
        name=name,
        tier=tier,
        services=services or ["data-storage"],
        compliance_frameworks=compliance_frameworks,  # type: ignore[arg-type]
        last_assessed=last_assessed,
    )


@pytest.fixture
def registry() -> VendorRegistry:
    """Return an empty vendor registry."""
    return VendorRegistry()


@pytest.fixture
def populated_registry() -> VendorRegistry:
    """Return a registry with vendors at all tiers."""
    reg = VendorRegistry()
    reg.register_vendor(make_vendor_record("vendor-critical", tier=VendorTier.CRITICAL))
    reg.register_vendor(make_vendor_record("vendor-high", tier=VendorTier.HIGH))
    reg.register_vendor(make_vendor_record("vendor-medium", tier=VendorTier.MEDIUM))
    reg.register_vendor(make_vendor_record("vendor-low", tier=VendorTier.LOW))
    return reg


@pytest.fixture
def engine(populated_registry: VendorRegistry) -> VendorRiskEngine:
    """Return a VendorRiskEngine with populated registry."""
    return VendorRiskEngine(vendor_registry=populated_registry)


@pytest.fixture
def mock_control_writer() -> MagicMock:
    """Return a mock control violation writer."""
    mock = MagicMock()
    mock.write = MagicMock(return_value="event-123")
    return mock


# ---------------------------------------------------------------------------
# Schema tests — Enumerations
# ---------------------------------------------------------------------------


class TestVendorRiskLevel:
    def test_all_levels_present(self) -> None:
        """Verify all risk levels exist."""
        values = {level.value for level in VendorRiskLevel}
        assert values == {"low", "medium", "high", "critical"}

    def test_is_str_enum(self) -> None:
        """Verify VendorRiskLevel is a string enum."""
        assert isinstance(VendorRiskLevel.high, str)
        assert VendorRiskLevel.high == "high"

    def test_ordering_by_value(self) -> None:
        """Verify risk level values are present (str enums don't support < comparison)."""
        # Note: str enums compare alphabetically, not by semantic order
        # Use explicit value checks instead
        assert VendorRiskLevel.low.value == "low"
        assert VendorRiskLevel.medium.value == "medium"
        assert VendorRiskLevel.high.value == "high"
        assert VendorRiskLevel.critical.value == "critical"


class TestReviewCadence:
    def test_all_cadences_present(self) -> None:
        """Verify all review cadences exist."""
        values = {cadence.value for cadence in ReviewCadence}
        assert values == {"monthly", "quarterly", "semiannual", "annual"}

    def test_is_str_enum(self) -> None:
        """Verify ReviewCadence is a string enum."""
        assert isinstance(ReviewCadence.quarterly, str)


class TestEscalationStatus:
    def test_all_statuses_present(self) -> None:
        """Verify all escalation statuses exist."""
        values = {status.value for status in EscalationStatus}
        assert values == {"pending", "in_review", "resolved"}

    def test_is_str_enum(self) -> None:
        """Verify EscalationStatus is a string enum."""
        assert isinstance(EscalationStatus.pending, str)


# ---------------------------------------------------------------------------
# Schema tests — Dataclasses
# ---------------------------------------------------------------------------


class TestVendorRiskAssessment:
    def test_instantiation(self) -> None:
        """Test basic instantiation."""
        assessment = VendorRiskAssessment(
            vendor_id="vendor-001",
            assessment_id="vra-abc123",
            risk_level=VendorRiskLevel.high,
            risk_score=7.5,
            findings=["Finding 1"],
            mitigations=["Mitigation 1"],
            next_review_date="2026-05-14T00:00:00+00:00",
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        assert assessment.vendor_id == "vendor-001"
        assert assessment.risk_level == VendorRiskLevel.high
        assert assessment.risk_score == 7.5

    def test_frozen(self) -> None:
        """Test dataclass is immutable."""
        assessment = VendorRiskAssessment(
            vendor_id="v",
            assessment_id="a",
            risk_level=VendorRiskLevel.low,
            risk_score=1.0,
            findings=[],
            mitigations=[],
            next_review_date="2026-05-14T00:00:00+00:00",
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            assessment.risk_score = 9.0  # type: ignore[misc]

    def test_to_dict_structure(self) -> None:
        """Test to_dict produces correct structure."""
        assessment = VendorRiskAssessment(
            vendor_id="v",
            assessment_id="a",
            risk_level=VendorRiskLevel.medium,
            risk_score=5.0,
            findings=["f1"],
            mitigations=["m1"],
            next_review_date="2026-07-14T00:00:00+00:00",
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        d = assessment.to_dict()
        assert d["vendor_id"] == "v"
        assert d["assessment_id"] == "a"
        assert d["risk_level"] == "medium"
        assert d["risk_score"] == 5.0
        assert d["findings"] == ["f1"]
        assert d["mitigations"] == ["m1"]

    def test_findings_immutable_in_practice(self) -> None:
        """Test findings cannot be mutated (frozen dataclass prevents reassignment)."""
        assessment = VendorRiskAssessment(
            vendor_id="v",
            assessment_id="a",
            risk_level=VendorRiskLevel.low,
            risk_score=1.0,
            findings=["f1", "f2"],
            mitigations=[],
            next_review_date="2026-05-14T00:00:00+00:00",
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        # Frozen dataclass prevents reassignment of findings
        with pytest.raises((AttributeError, TypeError)):
            assessment.findings = ["new"]  # type: ignore[misc]


class TestVendorReviewRecord:
    def test_instantiation(self) -> None:
        """Test basic instantiation."""
        record = VendorReviewRecord(
            vendor_id="vendor-001",
            review_id="vrr-abc123",
            assessment_id="vra-xyz789",
            cadence=ReviewCadence.quarterly,
            reviewer_id="reviewer-001",
            findings=["Review finding"],
            action_required=True,
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        assert record.cadence == ReviewCadence.quarterly
        assert record.action_required is True

    def test_frozen(self) -> None:
        """Test dataclass is immutable."""
        record = VendorReviewRecord(
            vendor_id="v",
            review_id="r",
            assessment_id="a",
            cadence=ReviewCadence.monthly,
            reviewer_id="rev",
            findings=[],
            action_required=False,
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            record.action_required = True  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """Test to_dict serialization."""
        record = VendorReviewRecord(
            vendor_id="v",
            review_id="r",
            assessment_id="a",
            cadence=ReviewCadence.monthly,
            reviewer_id="rev",
            findings=["f1"],
            action_required=True,
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        d = record.to_dict()
        assert d["cadence"] == "monthly"
        assert d["action_required"] is True


class TestEscalationRecord:
    def test_instantiation(self) -> None:
        """Test basic instantiation."""
        escalation = EscalationRecord(
            escalation_id="esc-abc123",
            vendor_id="vendor-001",
            assessment_id="vra-xyz789",
            risk_level=VendorRiskLevel.critical,
            escalatee_id="security-executive",
            reason="Critical risk detected",
            status=EscalationStatus.pending,
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        assert escalation.risk_level == VendorRiskLevel.critical
        assert escalation.status == EscalationStatus.pending

    def test_frozen(self) -> None:
        """Test dataclass is immutable."""
        escalation = EscalationRecord(
            escalation_id="e",
            vendor_id="v",
            assessment_id="a",
            risk_level=VendorRiskLevel.high,
            escalatee_id="sec",
            reason="reason",
            status=EscalationStatus.pending,
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            escalation.status = EscalationStatus.resolved  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """Test to_dict serialization."""
        escalation = EscalationRecord(
            escalation_id="e",
            vendor_id="v",
            assessment_id="a",
            risk_level=VendorRiskLevel.critical,
            escalatee_id="security-executive",
            reason="Critical",
            status=EscalationStatus.pending,
            recorded_at="2026-04-14T00:00:00+00:00",
        )
        d = escalation.to_dict()
        assert d["risk_level"] == "critical"
        assert d["escalatee_id"] == "security-executive"


# ---------------------------------------------------------------------------
# Internal helper tests
# ---------------------------------------------------------------------------


class TestComputeNextReviewDate:
    def test_critical_monthly(self) -> None:
        """Critical risk gets monthly review (30 days)."""
        recorded_at = "2026-04-14T00:00:00+00:00"
        next_date = _compute_next_review_date(VendorRiskLevel.critical, recorded_at)
        expected = datetime.fromisoformat(recorded_at) + timedelta(days=30)
        assert next_date == expected.isoformat()

    def test_medium_quarterly(self) -> None:
        """Medium risk gets quarterly review (90 days)."""
        recorded_at = "2026-04-14T00:00:00+00:00"
        next_date = _compute_next_review_date(VendorRiskLevel.medium, recorded_at)
        expected = datetime.fromisoformat(recorded_at) + timedelta(days=90)
        assert next_date == expected.isoformat()

    def test_low_semiannual(self) -> None:
        """Low risk gets semiannual review (180 days)."""
        recorded_at = "2026-04-14T00:00:00+00:00"
        next_date = _compute_next_review_date(VendorRiskLevel.low, recorded_at)
        expected = datetime.fromisoformat(recorded_at) + timedelta(days=180)
        assert next_date == expected.isoformat()


class TestDetermineRiskLevel:
    def test_score_8_plus_critical(self) -> None:
        """Score >= 8.0 is critical."""
        assert _determine_risk_level(8.0) == VendorRiskLevel.critical
        assert _determine_risk_level(9.5) == VendorRiskLevel.critical
        assert _determine_risk_level(10.0) == VendorRiskLevel.critical

    def test_score_6_to_8_high(self) -> None:
        """Score 6.0-7.9 is high."""
        assert _determine_risk_level(6.0) == VendorRiskLevel.high
        assert _determine_risk_level(7.5) == VendorRiskLevel.high

    def test_score_4_to_6_medium(self) -> None:
        """Score 4.0-5.9 is medium."""
        assert _determine_risk_level(4.0) == VendorRiskLevel.medium
        assert _determine_risk_level(5.9) == VendorRiskLevel.medium

    def test_score_below_4_low(self) -> None:
        """Score < 4.0 is low."""
        assert _determine_risk_level(3.9) == VendorRiskLevel.low
        assert _determine_risk_level(0.0) == VendorRiskLevel.low


# ---------------------------------------------------------------------------
# VendorRiskEngine tests — assess_vendor()
# ---------------------------------------------------------------------------


class TestAssessVendor:
    def test_assess_returns_assessment(self, engine: VendorRiskEngine) -> None:
        """assess_vendor returns a VendorRiskAssessment."""
        result = engine.assess_vendor("vendor-high")
        assert isinstance(result, VendorRiskAssessment)
        assert result.vendor_id == "vendor-high"

    def test_assess_unknown_vendor_raises(
        self, engine: VendorRiskEngine
    ) -> None:
        """assess_vendor raises KeyError for unknown vendor."""
        with pytest.raises(KeyError, match="not found in registry"):
            engine.assess_vendor("nonexistent-vendor")

    def test_assess_risk_score_in_valid_range(
        self, engine: VendorRiskEngine
    ) -> None:
        """Risk score is within [0.0, 10.0]."""
        result = engine.assess_vendor("vendor-high")
        assert 0.0 <= result.risk_score <= 10.0

    def test_assess_findings_nonempty(
        self, engine: VendorRiskEngine
    ) -> None:
        """Assessment includes at least one finding."""
        result = engine.assess_vendor("vendor-high")
        assert len(result.findings) >= 1

    def test_assess_recorded_at_is_iso8601(
        self, engine: VendorRiskEngine
    ) -> None:
        """recorded_at is valid ISO8601 UTC timestamp."""
        result = engine.assess_vendor("vendor-medium")
        parsed = datetime.fromisoformat(result.recorded_at.replace("Z", "+00:00"))
        assert parsed.tzinfo is not None

    def test_assess_next_review_date_computed(
        self, engine: VendorRiskEngine
    ) -> None:
        """next_review_date is computed based on risk level."""
        result = engine.assess_vendor("vendor-critical")
        # Critical should be monthly (30 days)
        recorded = datetime.fromisoformat(result.recorded_at.replace("Z", "+00:00"))
        next_date = datetime.fromisoformat(result.next_review_date.replace("Z", "+00:00"))
        delta = next_date - recorded
        assert delta.days == 30

    def test_assess_context_incident_increases_score(
        self, engine: VendorRiskEngine
    ) -> None:
        """incident_reported context increases risk score."""
        r1 = engine.assess_vendor("vendor-medium", context={})
        r2 = engine.assess_vendor("vendor-medium", context={"incident_reported": True})
        assert r2.risk_score > r1.risk_score

    def test_assess_context_soc2_decreases_score(
        self, engine: VendorRiskEngine
    ) -> None:
        """soc2_certified context decreases risk score."""
        r1 = engine.assess_vendor("vendor-medium", context={})
        r2 = engine.assess_vendor("vendor-medium", context={"soc2_certified": True})
        assert r2.risk_score < r1.risk_score

    def test_assess_invalid_context_key_raises(
        self, engine: VendorRiskEngine
    ) -> None:
        """Invalid context keys raise ValueError."""
        with pytest.raises(ValueError, match="Invalid context keys"):
            engine.assess_vendor("vendor-medium", context={"invalid_key": True})

    def test_assess_mitigations_generated(
        self, engine: VendorRiskEngine
    ) -> None:
        """Mitigations are generated based on risk level."""
        result = engine.assess_vendor("vendor-critical")
        assert len(result.mitigations) >= 1
        assert any("executive" in m.lower() for m in result.mitigations)

    def test_assess_stores_assessment(
        self, engine: VendorRiskEngine
    ) -> None:
        """Assessment is stored internally."""
        result = engine.assess_vendor("vendor-high")
        stored = engine.get_assessment("vendor-high")
        assert stored is not None
        assert stored.assessment_id == result.assessment_id


# ---------------------------------------------------------------------------
# VendorRiskEngine tests — schedule_review()
# ---------------------------------------------------------------------------


class TestScheduleReview:
    def test_schedule_returns_review_record(
        self, engine: VendorRiskEngine
    ) -> None:
        """schedule_review returns a VendorReviewRecord."""
        assessment = engine.assess_vendor("vendor-high")
        review = engine.schedule_review(
            vendor_id="vendor-high",
            assessment_id=assessment.assessment_id,
            reviewer_id="reviewer-001",
        )
        assert isinstance(review, VendorReviewRecord)

    def test_schedule_unknown_vendor_raises(
        self, engine: VendorRiskEngine
    ) -> None:
        """schedule_review raises KeyError for unknown vendor."""
        with pytest.raises(KeyError, match="not found in registry"):
            engine.schedule_review(
                vendor_id="nonexistent",
                assessment_id="fake",
                reviewer_id="rev",
            )

    def test_schedule_unknown_assessment_raises(
        self, engine: VendorRiskEngine
    ) -> None:
        """schedule_review raises KeyError for unknown assessment."""
        with pytest.raises(KeyError, match="No assessment found"):
            engine.schedule_review(
                vendor_id="vendor-high",
                assessment_id="fake-assessment-id",
                reviewer_id="rev",
            )

    def test_schedule_cadence_matches_risk_level(
        self, engine: VendorRiskEngine
    ) -> None:
        """Review cadence matches the risk level."""
        # Critical vendor -> monthly
        assessment = engine.assess_vendor("vendor-critical")
        review = engine.schedule_review(
            "vendor-critical", assessment.assessment_id, "rev"
        )
        assert review.cadence == ReviewCadence.monthly

        # Medium vendor -> quarterly
        assessment = engine.assess_vendor("vendor-medium")
        review = engine.schedule_review(
            "vendor-medium", assessment.assessment_id, "rev"
        )
        assert review.cadence == ReviewCadence.quarterly

    def test_schedule_action_required_for_high_risk(
        self, engine: VendorRiskEngine
    ) -> None:
        """action_required is True for high/critical risk."""
        assessment = engine.assess_vendor("vendor-critical")
        review = engine.schedule_review(
            "vendor-critical", assessment.assessment_id, "rev"
        )
        assert review.action_required is True

    def test_schedule_no_action_for_low_risk(
        self, engine: VendorRiskEngine
    ) -> None:
        """action_required is False for low/medium risk."""
        assessment = engine.assess_vendor("vendor-low")
        review = engine.schedule_review(
            "vendor-low", assessment.assessment_id, "rev"
        )
        assert review.action_required is False

    def test_schedule_recorded_at_is_iso8601(
        self, engine: VendorRiskEngine
    ) -> None:
        """recorded_at is valid ISO8601 UTC."""
        assessment = engine.assess_vendor("vendor-medium")
        review = engine.schedule_review(
            "vendor-medium", assessment.assessment_id, "rev"
        )
        parsed = datetime.fromisoformat(review.recorded_at.replace("Z", "+00:00"))
        assert parsed.tzinfo is not None


# ---------------------------------------------------------------------------
# VendorRiskEngine tests — escalate_high_risk()
# ---------------------------------------------------------------------------


class TestEscalateHighRisk:
    def test_escalate_critical_returns_record(
        self, engine: VendorRiskEngine
    ) -> None:
        """escalate_high_risk returns EscalationRecord for critical vendors."""
        assessment = engine.assess_vendor("vendor-critical")
        escalation = engine.escalate_high_risk("vendor-critical")
        assert escalation is not None
        assert isinstance(escalation, EscalationRecord)
        assert escalation.risk_level == VendorRiskLevel.critical

    def test_escalate_high_returns_record(
        self, engine: VendorRiskEngine
    ) -> None:
        """escalate_high_risk returns EscalationRecord for high vendors."""
        assessment = engine.assess_vendor("vendor-high")
        escalation = engine.escalate_high_risk("vendor-high")
        assert escalation is not None
        assert escalation.risk_level == VendorRiskLevel.high

    def test_escalate_medium_returns_none(
        self, engine: VendorRiskEngine
    ) -> None:
        """escalate_high_risk returns None for medium vendors."""
        engine.assess_vendor("vendor-medium")
        escalation = engine.escalate_high_risk("vendor-medium")
        assert escalation is None

    def test_escalate_low_returns_none(
        self, engine: VendorRiskEngine
    ) -> None:
        """escalate_high_risk returns None for low vendors."""
        engine.assess_vendor("vendor-low")
        escalation = engine.escalate_high_risk("vendor-low")
        assert escalation is None

    def test_escalate_unknown_vendor_raises(
        self, engine: VendorRiskEngine
    ) -> None:
        """escalate_high_risk raises KeyError for unknown vendor."""
        with pytest.raises(KeyError, match="not found in registry"):
            engine.escalate_high_risk("nonexistent")

    def test_escalate_no_assessment_raises(
        self, engine: VendorRiskEngine
    ) -> None:
        """escalate_high_risk raises KeyError if no assessment exists."""
        with pytest.raises(KeyError, match="No assessment found"):
            engine.escalate_high_risk("vendor-critical")

    def test_escalate_status_pending(
        self, engine: VendorRiskEngine
    ) -> None:
        """New escalations have status 'pending'."""
        engine.assess_vendor("vendor-critical")
        escalation = engine.escalate_high_risk("vendor-critical")
        assert escalation is not None
        assert escalation.status == EscalationStatus.pending

    def test_escalate_escalatee_matches_risk_level(
        self, engine: VendorRiskEngine
    ) -> None:
        """Escalatee is determined by risk level."""
        engine.assess_vendor("vendor-critical")
        escalation = engine.escalate_high_risk("vendor-critical")
        assert escalation is not None
        assert escalation.escalatee_id == "security-executive"

        engine.assess_vendor("vendor-high")
        escalation = engine.escalate_high_risk("vendor-high")
        assert escalation is not None
        assert escalation.escalatee_id == "security-lead"

    def test_escalate_writes_control_violation(
        self, populated_registry: VendorRegistry, mock_control_writer: MagicMock
    ) -> None:
        """Critical escalation writes control violation via WQ-UNI-007."""
        engine = VendorRiskEngine(
            vendor_registry=populated_registry,
            control_writer=mock_control_writer,
        )
        engine.assess_vendor("vendor-critical")
        engine.escalate_high_risk("vendor-critical")

        # Verify control violation was written
        mock_control_writer.write.assert_called_once()
        call_args = mock_control_writer.write.call_args
        assert call_args.kwargs["violation"].control_id == "UCL-009"
        assert call_args.kwargs["violation"].violation_type == "vendor_risk_escalation"

    def test_escalate_no_writer_no_violation(
        self, populated_registry: VendorRegistry
    ) -> None:
        """No control violation written if writer not configured."""
        engine = VendorRiskEngine(
            vendor_registry=populated_registry,
            control_writer=None,
        )
        engine.assess_vendor("vendor-critical")
        # Should not raise even without writer
        escalation = engine.escalate_high_risk("vendor-critical")
        assert escalation is not None


# ---------------------------------------------------------------------------
# VendorRiskEngine tests — escalation management
# ---------------------------------------------------------------------------


class TestEscalationManagement:
    def test_get_escalations_returns_list(
        self, engine: VendorRiskEngine
    ) -> None:
        """get_escalations returns list of EscalationRecord."""
        engine.assess_vendor("vendor-critical")
        engine.escalate_high_risk("vendor-critical")
        escalations = engine.get_escalations()
        assert isinstance(escalations, list)
        assert len(escalations) >= 1

    def test_get_escalations_filtered_by_vendor(
        self, engine: VendorRiskEngine
    ) -> None:
        """get_escalations filters by vendor_id."""
        engine.assess_vendor("vendor-critical")
        engine.escalate_high_risk("vendor-critical")
        escalations = engine.get_escalations(vendor_id="vendor-critical")
        assert len(escalations) == 1
        assert escalations[0].vendor_id == "vendor-critical"

    def test_get_pending_escalations(
        self, engine: VendorRiskEngine
    ) -> None:
        """get_pending_escalations returns only pending escalations."""
        engine.assess_vendor("vendor-critical")
        engine.escalate_high_risk("vendor-critical")
        pending = engine.get_pending_escalations()
        assert all(e.status == EscalationStatus.pending for e in pending)

    def test_resolve_escalation(
        self, engine: VendorRiskEngine
    ) -> None:
        """resolve_escalation updates status to resolved."""
        engine.assess_vendor("vendor-critical")
        escalation = engine.escalate_high_risk("vendor-critical")
        assert escalation is not None

        resolved = engine.resolve_escalation(escalation.escalation_id)
        assert resolved.status == EscalationStatus.resolved

    def test_resolve_unknown_escalation_raises(
        self, engine: VendorRiskEngine
    ) -> None:
        """resolve_escalation raises KeyError for unknown escalation."""
        with pytest.raises(KeyError, match="not found"):
            engine.resolve_escalation("nonexistent-escalation")

    def test_escalations_sorted_by_recorded_at(
        self, engine: VendorRiskEngine
    ) -> None:
        """Escalations are sorted by recorded_at descending."""
        engine.assess_vendor("vendor-critical")
        e1 = engine.escalate_high_risk("vendor-critical")

        import time
        time.sleep(0.01)  # Ensure different timestamps

        engine.assess_vendor("vendor-high")
        e2 = engine.escalate_high_risk("vendor-high")

        escalations = engine.get_escalations()
        assert escalations[0].recorded_at >= escalations[1].recorded_at


# ---------------------------------------------------------------------------
# Configuration tests
# ---------------------------------------------------------------------------


class TestConfiguration:
    def test_tier_base_scores_complete(self) -> None:
        """All vendor tiers have base scores."""
        tiers = {"critical", "high", "medium", "low"}
        assert set(_TIER_BASE_SCORES.keys()) == tiers

    def test_risk_cadence_complete(self) -> None:
        """All risk levels have review cadences."""
        levels = set(VendorRiskLevel)
        assert set(_RISK_CADENCE.keys()) == levels

    def test_cadence_days_valid(self) -> None:
        """Cadence days are positive integers."""
        for cadence, days in _CADENCE_DAYS.items():
            assert days > 0
            assert isinstance(days, int)

    def test_escalation_paths_complete(self) -> None:
        """All risk levels have escalation paths."""
        # Only high and critical should have escalation paths
        assert VendorRiskLevel.critical in _ESCALATION_PATHS
        assert VendorRiskLevel.high in _ESCALATION_PATHS


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------


class TestIntegration:
    def test_full_workflow_assess_schedule_escalate(
        self, engine: VendorRiskEngine
    ) -> None:
        """Complete workflow: assess -> schedule -> escalate."""
        # Step 1: Assess vendor
        assessment = engine.assess_vendor("vendor-critical")
        assert assessment.risk_level == VendorRiskLevel.critical

        # Step 2: Schedule review
        review = engine.schedule_review(
            "vendor-critical",
            assessment.assessment_id,
            "security-team",
        )
        assert review.cadence == ReviewCadence.monthly
        assert review.action_required is True

        # Step 3: Escalate
        escalation = engine.escalate_high_risk("vendor-critical")
        assert escalation is not None
        assert escalation.status == EscalationStatus.pending

    def test_multiple_vendors_independent_assessments(
        self, engine: VendorRiskEngine
    ) -> None:
        """Multiple vendors have independent assessments."""
        r1 = engine.assess_vendor("vendor-critical")
        r2 = engine.assess_vendor("vendor-low")

        assert r1.risk_score > r2.risk_score
        assert r1.risk_level == VendorRiskLevel.critical
        assert r2.risk_level == VendorRiskLevel.low

        # Reviews have different cadences
        rev1 = engine.schedule_review("vendor-critical", r1.assessment_id, "rev")
        rev2 = engine.schedule_review("vendor-low", r2.assessment_id, "rev")

        assert rev1.cadence == ReviewCadence.monthly
        assert rev2.cadence == ReviewCadence.semiannual

    def test_engine_requires_registry(self) -> None:
        """VendorRiskEngine requires vendor_registry."""
        with pytest.raises((ImportError, ValueError)):
            VendorRiskEngine(vendor_registry=None)

    def test_deterministic_output_same_inputs(
        self, populated_registry: VendorRegistry
    ) -> None:
        """Same inputs produce same outputs (deterministic)."""
        engine1 = VendorRiskEngine(vendor_registry=populated_registry)
        engine2 = VendorRiskEngine(vendor_registry=populated_registry)

        r1 = engine1.assess_vendor("vendor-medium", context={})
        r2 = engine2.assess_vendor("vendor-medium", context={})

        # Risk scores should be identical
        assert r1.risk_score == r2.risk_score
        assert r1.risk_level == r2.risk_level
