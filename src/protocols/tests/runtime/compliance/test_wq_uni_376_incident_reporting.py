# WQ-UNI-376
"""
WQ-UNI-376 — NIS2 Article 22/23 Incident Reporting Test Suite.

Tests the incident significance classification and notification workflow
for NIS2 Directive (EU) 2022/2555 Articles 22 (Incident classification)
and 23 (Notification obligations).

Test categories:
  - test_schema_types: Frozen dataclass immutability
  - test_significance_assessment: NIS2 Art. 22 significance classification
  - test_cross_border_assessment: NIS2 Art. 22(3) cross-border impact
  - test_notification_tracking: Three-phase notification workflow (24h/72h/1mo)
  - test_deadline_tracking: Deadline computation and status
  - test_timeline_aggregation: NotificationTimeline aggregation
  - test_competent_authorities: Competent authority lookups
  - test_helper_functions: Internal helper functions
  - test_ucl_014_integration: UCL-014 audit event emission

Dependencies:
  - WQ-UNI-110: HITRUST incident_response schema (base types)
  - incident_reporting.schema: NIS2 notification schema types
  - incident_reporting.engine: NIS2 incident reporting engine
  - UCL-014: Immutable audit event log

Requires 100% line and branch coverage per ticket constraints.
"""

import pytest
from datetime import datetime, timezone, timedelta
from typing import List, Optional

from src.protocols.runtime.compliance.incident_reporting.schema import (
    NotificationPhase,
    IncidentSignificance,
    CrossBorderStatus,
    CrossBorderImpact,
    CompetentAuthority,
    NotificationContent,
    NotificationRecord,
    NotificationTimeline,
    get_standard_competent_authorities,
    get_competent_authority_by_country,
)
from src.protocols.runtime.compliance.incident_reporting.engine import (
    NIS2IncidentReportingEngine,
    create_nis2_reporting_engine,
    _compute_nis2_significance,
    _compute_deadline,
    _compute_next_deadline,
    _check_overdue,
    _INITIAL_DEADLINE_HOURS,
    _FOLLOW_UP_DEADLINE_HOURS,
    _FINAL_DEADLINE_DAYS,
)


# ---------------------------------------------------------------------------
# Test Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_notification_content() -> NotificationContent:
    """Sample notification content for initial notification."""
    return NotificationContent(
        description="Ransomware attack on production database server",
        severity="critical",
        impact="Data encryption and service unavailability for 2000+ users",
        mitigation="Isolated affected systems, engaged incident response team",
        affected_systems=("prod-db-001", "prod-app-001"),
        cross_border_affected=True,
        measures_taken=("system_isolation", "backup_initiated", "authority_notified"),
    )


@pytest.fixture
def sample_cross_border_impact() -> CrossBorderImpact:
    """Sample cross-border impact assessment."""
    return CrossBorderImpact(
        has_cross_border_impact=True,
        affected_jurisdictions=("DE", "FR", "NL"),
        status=CrossBorderStatus.CONFIRMED,
        assessment_basis="Incident affects cloud infrastructure spanning multiple EU data centers",
        assessed_at=datetime.now(timezone.utc).isoformat(),
    )


@pytest.fixture
def sample_competent_authority() -> CompetentAuthority:
    """Sample competent authority for Germany."""
    return CompetentAuthority(
        authority_id="nis2-ca-de-bsi",
        name="Bundesamt fur Sicherheit in der Informationstechnik",
        country_code="DE",
        contact_email="nis2@bsi.bund.de",
        notification_endpoint="https://nis2-reporting.bsi.bund.de",
        applicable_directives=("NIS2",),
    )


@pytest.fixture
def engine() -> NIS2IncidentReportingEngine:
    """Create a fresh NIS2IncidentReportingEngine instance."""
    return NIS2IncidentReportingEngine()


# ---------------------------------------------------------------------------
# Test Schema Types - Immutability
# ---------------------------------------------------------------------------

class TestSchemaImmutability:
    """Test that all schema types are frozen (immutable)."""

    def test_cross_border_impact_is_frozen(self):
        """CrossBorderImpact should be frozen."""
        impact = CrossBorderImpact(
            has_cross_border_impact=True,
            affected_jurisdictions=("DE", "FR"),
            status=CrossBorderStatus.CONFIRMED,
            assessment_basis="Test",
            assessed_at=datetime.now(timezone.utc).isoformat(),
        )
        with pytest.raises(Exception):
            impact.has_cross_border_impact = False

    def test_competent_authority_is_frozen(self):
        """CompetentAuthority should be frozen."""
        ca = CompetentAuthority(
            authority_id="test-ca",
            name="Test Authority",
            country_code="DE",
            contact_email="test@example.com",
            notification_endpoint="https://test.example.com",
            applicable_directives=("NIS2",),
        )
        with pytest.raises(Exception):
            ca.name = "Modified Name"

    def test_notification_content_is_frozen(self):
        """NotificationContent should be frozen."""
        content = NotificationContent(
            description="Test incident",
            severity="high",
            impact="Limited impact",
            mitigation="Mitigation steps",
        )
        with pytest.raises(Exception):
            content.description = "Modified"

    def test_notification_record_is_frozen(self, sample_notification_content):
        """NotificationRecord should be frozen."""
        record = NotificationRecord(
            notification_id="notif-001",
            incident_id="incident-001",
            phase=NotificationPhase.INITIAL,
            competent_authority_id="ca-001",
            submitted_at=datetime.now(timezone.utc).isoformat(),
            deadline=(datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
            content=sample_notification_content,
            submitted_by="responder-001",
            ucl_014_binding="binding-001",
        )
        with pytest.raises(Exception):
            record.notification_id = "modified"

    def test_notification_timeline_is_frozen(self, sample_notification_content):
        """NotificationTimeline should be frozen."""
        timeline = NotificationTimeline(
            incident_id="incident-001",
            significance=IncidentSignificance.SIGNIFICANT,
            significance_determined_at=datetime.now(timezone.utc).isoformat(),
            significance_basis="Critical severity confirmed",
            notifications=(sample_notification_content,),  # type: ignore
        )
        with pytest.raises(Exception):
            timeline.incident_id = "modified"


# ---------------------------------------------------------------------------
# Test Significance Assessment - NIS2 Art. 22
# ---------------------------------------------------------------------------

class TestSignificanceAssessment:
    """Test NIS2 Art. 22 incident significance classification."""

    def test_assess_significance_critical(self, engine):
        """Test significance = SIGNIFICANT for CRITICAL severity."""
        significance = engine.assess_significance(
            incident_id="incident-001",
            impact_scope="limited",
            cross_border_potential=False,
            affected_systems=["system-001"],
            severity="critical",
        )
        assert significance == IncidentSignificance.SIGNIFICANT

    def test_assess_significance_cross_border_potential(self, engine):
        """Test significance = SIGNIFICANT when cross_border_potential is True."""
        significance = engine.assess_significance(
            incident_id="incident-002",
            impact_scope="minimal",
            cross_border_potential=True,
            affected_systems=["system-001"],
            severity="high",
        )
        assert significance == IncidentSignificance.SIGNIFICANT

    def test_assess_significance_substantial_impact(self, engine):
        """Test significance = SIGNIFICANT for substantial impact scope."""
        significance = engine.assess_significance(
            incident_id="incident-003",
            impact_scope="substantial",
            cross_border_potential=False,
            affected_systems=["system-001"],
            severity="medium",
        )
        assert significance == IncidentSignificance.SIGNIFICANT

    def test_assess_significance_widespread(self, engine):
        """Test significance = SIGNIFICANT for widespread impact scope."""
        significance = engine.assess_significance(
            incident_id="incident-004",
            impact_scope="widespread",
            cross_border_potential=False,
            affected_systems=["system-001"],
            severity="low",
        )
        assert significance == IncidentSignificance.SIGNIFICANT

    def test_assess_significance_system_wide(self, engine):
        """Test significance = SIGNIFICANT for system-wide impact scope."""
        significance = engine.assess_significance(
            incident_id="incident-005",
            impact_scope="system-wide",
            cross_border_potential=False,
            affected_systems=["system-001"],
            severity="low",
        )
        assert significance == IncidentSignificance.SIGNIFICANT

    def test_assess_significance_many_affected_systems(self, engine):
        """Test significance = SIGNIFICANT when >5 systems affected."""
        significance = engine.assess_significance(
            incident_id="incident-006",
            impact_scope="minimal",
            cross_border_potential=False,
            affected_systems=["s1", "s2", "s3", "s4", "s5", "s6", "s7"],
            severity="medium",
        )
        assert significance == IncidentSignificance.SIGNIFICANT

    def test_assess_significance_low_severity_not_significant(self, engine):
        """Test significance = NOT_SIGNIFICANT for LOW severity."""
        significance = engine.assess_significance(
            incident_id="incident-007",
            impact_scope="minimal",
            cross_border_potential=False,
            affected_systems=["system-001"],
            severity="low",
        )
        assert significance == IncidentSignificance.NOT_SIGNIFICANT

    def test_assess_significance_informational_not_significant(self, engine):
        """Test significance = NOT_SIGNIFICANT for INFORMATIONAL severity."""
        significance = engine.assess_significance(
            incident_id="incident-008",
            impact_scope="minimal",
            cross_border_potential=False,
            affected_systems=["system-001"],
            severity="informational",
        )
        assert significance == IncidentSignificance.NOT_SIGNIFICANT

    def test_assess_significance_minimal_no_cross_border(self, engine):
        """Test significance = NOT_SIGNIFICANT for minimal impact without cross-border."""
        significance = engine.assess_significance(
            incident_id="incident-009",
            impact_scope="minimal",
            cross_border_potential=False,
            affected_systems=["system-001"],
            severity="medium",
        )
        assert significance == IncidentSignificance.NOT_SIGNIFICANT

    def test_assess_significance_pending_default(self, engine):
        """Test significance = PENDING_ASSESSMENT for ambiguous case."""
        significance = engine.assess_significance(
            incident_id="incident-010",
            impact_scope="limited",
            cross_border_potential=False,
            affected_systems=["system-001", "system-002"],
            severity="medium",
        )
        assert significance == IncidentSignificance.PENDING_ASSESSMENT

    def test_get_significance_retrieval(self, engine):
        """Test get_significance returns stored significance."""
        engine.assess_significance(
            incident_id="incident-011",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["system-001"],
            severity="high",
        )
        sig = engine.get_significance("incident-011")
        assert sig == IncidentSignificance.SIGNIFICANT

    def test_get_significance_unknown_incident(self, engine):
        """Test get_significance returns None for unknown incident."""
        sig = engine.get_significance("unknown-incident")
        assert sig is None


# ---------------------------------------------------------------------------
# Test Cross-Border Assessment - NIS2 Art. 22(3)
# ---------------------------------------------------------------------------

class TestCrossBorderAssessment:
    """Test NIS2 Art. 22(3) cross-border impact assessment."""

    def test_assess_cross_border_confirmed(self, engine):
        """Test cross-border impact CONFIRMED when jurisdictions affected."""
        impact = engine.assess_cross_border(
            incident_id="incident-001",
            affected_jurisdictions=["DE", "FR", "NL"],
            assessment_basis="Cloud infrastructure spans multiple EU data centers",
        )
        assert impact.has_cross_border_impact is True
        assert impact.status == CrossBorderStatus.CONFIRMED
        assert len(impact.affected_jurisdictions) == 3

    def test_assess_cross_border_none(self, engine):
        """Test cross-border impact NONE when no jurisdictions affected."""
        impact = engine.assess_cross_border(
            incident_id="incident-002",
            affected_jurisdictions=[],
            assessment_basis="Incident limited to single national data center",
        )
        assert impact.has_cross_border_impact is False
        assert impact.status == CrossBorderStatus.NONE
        assert len(impact.affected_jurisdictions) == 0

    def test_assess_cross_border_multiple_jurisdictions(self, engine):
        """Test cross-border assessment with many jurisdictions."""
        impact = engine.assess_cross_border(
            incident_id="incident-003",
            affected_jurisdictions=["DE", "FR", "NL", "ES", "IT", "PL"],
            assessment_basis="Multi-national service disruption",
        )
        assert impact.has_cross_border_impact is True
        assert impact.status == CrossBorderStatus.CONFIRMED
        assert "DE" in impact.affected_jurisdictions
        assert "FR" in impact.affected_jurisdictions

    def test_get_cross_border_impact_retrieval(self, engine):
        """Test get_cross_border_impact returns stored assessment."""
        engine.assess_cross_border(
            incident_id="incident-004",
            affected_jurisdictions=["DE"],
            assessment_basis="Test",
        )
        impact = engine.get_cross_border_impact("incident-004")
        assert impact is not None
        assert impact.has_cross_border_impact is True

    def test_get_cross_border_impact_unknown(self, engine):
        """Test get_cross_border_impact returns None for unknown incident."""
        impact = engine.get_cross_border_impact("unknown-incident")
        assert impact is None


# ---------------------------------------------------------------------------
# Test Notification Tracking - NIS2 Art. 23
# ---------------------------------------------------------------------------

class TestNotificationTracking:
    """Test three-phase notification workflow (24h/72h/1mo)."""

    def test_track_notification_initial(self, engine, sample_notification_content, sample_competent_authority):
        """Test tracking initial (24h) notification."""
        # First assess significance to establish deadline baseline
        engine.assess_significance(
            incident_id="incident-001",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["system-001"],
            severity="critical",
        )

        notification = engine.track_notification(
            incident_id="incident-001",
            phase=NotificationPhase.INITIAL,
            content=sample_notification_content,
            competent_authority_id=sample_competent_authority.authority_id,
            submitted_by="responder-001",
        )

        assert notification.notification_id is not None
        assert notification.incident_id == "incident-001"
        assert notification.phase == NotificationPhase.INITIAL
        assert notification.competent_authority_id == sample_competent_authority.authority_id
        assert notification.content == sample_notification_content
        assert notification.ucl_014_binding.startswith("nis2-notification:")

    def test_track_notification_follow_up(self, engine, sample_notification_content):
        """Test tracking follow-up (72h) notification."""
        engine.assess_significance(
            incident_id="incident-002",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["system-001"],
            severity="high",
        )

        # Submit initial first
        engine.track_notification(
            incident_id="incident-002",
            phase=NotificationPhase.INITIAL,
            content=sample_notification_content,
            competent_authority_id="ca-001",
            submitted_by="responder-001",
        )

        # Submit follow-up
        follow_up_content = NotificationContent(
            description="Follow-up on initial report",
            severity="high",
            impact="Ongoing impact assessment",
            mitigation="Additional mitigation measures deployed",
        )

        notification = engine.track_notification(
            incident_id="incident-002",
            phase=NotificationPhase.FOLLOW_UP,
            content=follow_up_content,
            competent_authority_id="ca-001",
            submitted_by="responder-001",
        )

        assert notification.phase == NotificationPhase.FOLLOW_UP

    def test_track_notification_final(self, engine):
        """Test tracking final (1mo) notification with root cause."""
        engine.assess_significance(
            incident_id="incident-003",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["system-001"],
            severity="high",
        )

        final_content = NotificationContent(
            description="Final notification",
            severity="high",
            impact="Resolved",
            mitigation="Remediation complete",
            root_cause="SQL injection in legacy API endpoint",
        )

        notification = engine.track_notification(
            incident_id="incident-003",
            phase=NotificationPhase.FINAL,
            content=final_content,
            competent_authority_id="ca-001",
            submitted_by="responder-001",
        )

        assert notification.phase == NotificationPhase.FINAL
        assert notification.content.root_cause == "SQL injection in legacy API endpoint"

    def test_track_notification_not_required_fails(self, engine, sample_notification_content):
        """Test that tracking NOT_REQUIRED phase raises ValueError."""
        with pytest.raises(ValueError, match="NOT_REQUIRED"):
            engine.track_notification(
                incident_id="incident-004",
                phase=NotificationPhase.NOT_REQUIRED,
                content=sample_notification_content,
                competent_authority_id="ca-001",
                submitted_by="responder-001",
            )

    def test_track_notification_without_significance(self, engine, sample_notification_content):
        """Test notification tracking without prior significance assessment."""
        # Should use current time as fallback for deadline
        notification = engine.track_notification(
            incident_id="incident-005",
            phase=NotificationPhase.INITIAL,
            content=sample_notification_content,
            competent_authority_id="ca-001",
            submitted_by="responder-001",
        )
        assert notification is not None
        assert notification.phase == NotificationPhase.INITIAL

    def test_get_notification_by_phase(self, engine, sample_notification_content):
        """Test retrieving specific phase notification."""
        engine.assess_significance(
            incident_id="incident-006",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["system-001"],
            severity="critical",
        )

        engine.track_notification(
            incident_id="incident-006",
            phase=NotificationPhase.INITIAL,
            content=sample_notification_content,
            competent_authority_id="ca-001",
            submitted_by="responder-001",
        )

        notification = engine.get_notification("incident-006", NotificationPhase.INITIAL)
        assert notification is not None
        assert notification.phase == NotificationPhase.INITIAL

        not_found = engine.get_notification("incident-006", NotificationPhase.FOLLOW_UP)
        assert not_found is None


# ---------------------------------------------------------------------------
# Test Deadline Tracking
# ---------------------------------------------------------------------------

class TestDeadlineTracking:
    """Test 24h/72h/1mo deadline computation and status."""

    def test_check_deadlines_initial_pending(self, engine):
        """Test deadline status PENDING for initial notification."""
        engine.assess_significance(
            incident_id="incident-001",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["system-001"],
            severity="critical",
        )

        deadlines = engine.check_deadlines("incident-001")

        assert "initial" in deadlines
        assert deadlines["initial"]["status"] == "pending"
        assert deadlines["initial"]["hours_remaining"] > 0

    def test_check_deadlines_follow_up_pending(self, engine):
        """Test deadline status PENDING for follow-up notification."""
        engine.assess_significance(
            incident_id="incident-002",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["system-001"],
            severity="high",
        )

        deadlines = engine.check_deadlines("incident-002")

        assert "follow_up" in deadlines
        assert deadlines["follow_up"]["status"] == "pending"
        assert deadlines["follow_up"]["hours_remaining"] > 0

    def test_check_deadlines_submitted(self, engine, sample_notification_content):
        """Test deadline status SUBMITTED after notification."""
        engine.assess_significance(
            incident_id="incident-003",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["system-001"],
            severity="critical",
        )

        engine.track_notification(
            incident_id="incident-003",
            phase=NotificationPhase.INITIAL,
            content=sample_notification_content,
            competent_authority_id="ca-001",
            submitted_by="responder-001",
        )

        deadlines = engine.check_deadlines("incident-003")

        assert deadlines["initial"]["status"] == "submitted"

    def test_check_deadlines_unknown_incident(self, engine):
        """Test deadlines returns empty dict for unknown incident."""
        deadlines = engine.check_deadlines("unknown-incident")
        assert deadlines == {}

    def test_check_deadlines_all_phases(self, engine, sample_notification_content):
        """Test all three phase deadlines are present."""
        engine.assess_significance(
            incident_id="incident-004",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["system-001"],
            severity="critical",
        )

        deadlines = engine.check_deadlines("incident-004")

        assert "initial" in deadlines
        assert "follow_up" in deadlines
        assert "final" in deadlines

        # Initial deadline ~24h
        assert 23 <= deadlines["initial"]["hours_remaining"] <= 24

        # Follow-up deadline ~72h
        assert 71 <= deadlines["follow_up"]["hours_remaining"] <= 72

        # Final deadline ~30 days
        assert deadlines["final"]["hours_remaining"] > 24 * 29


# ---------------------------------------------------------------------------
# Test Timeline Aggregation
# ---------------------------------------------------------------------------

class TestTimelineAggregation:
    """Test NotificationTimeline aggregation."""

    def test_get_timeline_full(self, engine, sample_notification_content):
        """Test timeline aggregation with all components."""
        engine.assess_significance(
            incident_id="incident-001",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["system-001", "system-002", "system-003"],
            severity="critical",
        )

        engine.assess_cross_border(
            incident_id="incident-001",
            affected_jurisdictions=["DE", "FR"],
            assessment_basis="Multi-national infrastructure affected",
        )

        engine.track_notification(
            incident_id="incident-001",
            phase=NotificationPhase.INITIAL,
            content=sample_notification_content,
            competent_authority_id="ca-001",
            submitted_by="responder-001",
        )

        timeline = engine.get_timeline("incident-001")

        assert timeline is not None
        assert timeline.incident_id == "incident-001"
        assert timeline.significance == IncidentSignificance.SIGNIFICANT
        assert timeline.cross_border_impact is not None
        assert len(timeline.notifications) == 1
        assert timeline.next_deadline is not None
        assert timeline.overdue is False

    def test_get_timeline_unknown_incident(self, engine):
        """Test get_timeline returns None for unknown incident."""
        timeline = engine.get_timeline("unknown-incident")
        assert timeline is None

    def test_get_timeline_with_no_cross_border_assessment(self, engine, sample_notification_content):
        """Test timeline without cross-border assessment."""
        engine.assess_significance(
            incident_id="incident-002",
            impact_scope="minimal",
            cross_border_potential=False,
            affected_systems=["system-001"],
            severity="low",
        )

        timeline = engine.get_timeline("incident-002")

        assert timeline is not None
        assert timeline.cross_border_impact is None

    def test_get_timeline_next_deadline_follow_up(self, engine, sample_notification_content):
        """Test next_deadline points to FOLLOW_UP after INITIAL submitted."""
        engine.assess_significance(
            incident_id="incident-003",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["system-001"],
            severity="critical",
        )

        engine.track_notification(
            incident_id="incident-003",
            phase=NotificationPhase.INITIAL,
            content=sample_notification_content,
            competent_authority_id="ca-001",
            submitted_by="responder-001",
        )

        timeline = engine.get_timeline("incident-003")

        assert timeline is not None
        # Next deadline should be follow-up now
        assert timeline.next_deadline is not None

    def test_get_timeline_overdue_true(self, engine, sample_notification_content):
        """Test timeline overdue=True when deadline missed."""
        # Create engine with past significance time to trigger overdue
        engine = NIS2IncidentReportingEngine()

        # Manually set significance time in the past (>24h ago)
        past_time = datetime.now(timezone.utc) - timedelta(hours=25)
        engine._significance_times["incident-old"] = past_time
        engine._significances["incident-old"] = IncidentSignificance.SIGNIFICANT
        engine._significance_bases["incident-old"] = "Test"
        engine._notifications["incident-old"] = []

        timeline = engine.get_timeline("incident-old")

        assert timeline is not None
        assert timeline.overdue is True


# ---------------------------------------------------------------------------
# Test Competent Authorities
# ---------------------------------------------------------------------------

class TestCompetentAuthorities:
    """Test competent authority lookups."""

    def test_get_standard_authorities(self):
        """Test get_standard_competent_authorities returns tuple."""
        authorities = get_standard_competent_authorities()
        assert len(authorities) > 0
        assert all(isinstance(ca, CompetentAuthority) for ca in authorities)

    def test_get_authority_by_country_de(self):
        """Test lookup for Germany."""
        ca = get_competent_authority_by_country("DE")
        assert ca is not None
        assert ca.country_code == "DE"
        assert ca.authority_id == "nis2-ca-de-bsi"

    def test_get_authority_by_country_fr(self):
        """Test lookup for France."""
        ca = get_competent_authority_by_country("FR")
        assert ca is not None
        assert ca.country_code == "FR"
        assert ca.authority_id == "nis2-ca-fr-anssi"

    def test_get_authority_by_country_nl(self):
        """Test lookup for Netherlands."""
        ca = get_competent_authority_by_country("NL")
        assert ca is not None
        assert ca.country_code == "NL"

    def test_get_authority_by_country_lowercase(self):
        """Test lookup is case-insensitive."""
        ca = get_competent_authority_by_country("de")
        assert ca is not None
        assert ca.country_code == "DE"

    def test_get_authority_by_country_unknown(self):
        """Test lookup returns None for unknown country."""
        ca = get_competent_authority_by_country("XX")
        assert ca is None


# ---------------------------------------------------------------------------
# Test Helper Functions
# ---------------------------------------------------------------------------

class TestHelperFunctions:
    """Test internal helper functions."""

    def test_compute_nis2_significance_significant(self):
        """Test _compute_nis2_significance returns SIGNIFICANT for critical."""
        sig = _compute_nis2_significance(
            impact_scope="limited",
            cross_border_potential=False,
            affected_systems_count=1,
            severity="critical",
        )
        assert sig == IncidentSignificance.SIGNIFICANT

    def test_compute_nis2_significance_not_significant(self):
        """Test _compute_nis2_significance returns NOT_SIGNIFICANT."""
        sig = _compute_nis2_significance(
            impact_scope="minimal",
            cross_border_potential=False,
            affected_systems_count=1,
            severity="low",
        )
        assert sig == IncidentSignificance.NOT_SIGNIFICANT

    def test_compute_nis2_significance_pending(self):
        """Test _compute_nis2_significance returns PENDING for ambiguous."""
        sig = _compute_nis2_significance(
            impact_scope="limited",
            cross_border_potential=False,
            affected_systems_count=3,
            severity="medium",
        )
        assert sig == IncidentSignificance.PENDING_ASSESSMENT

    def test_compute_deadline_initial(self):
        """Test _compute_deadline for INITIAL phase."""
        base = datetime(2026, 4, 20, 10, 0, 0, tzinfo=timezone.utc)
        deadline = _compute_deadline(base, NotificationPhase.INITIAL)
        assert deadline == datetime(2026, 4, 21, 10, 0, 0, tzinfo=timezone.utc)

    def test_compute_deadline_follow_up(self):
        """Test _compute_deadline for FOLLOW_UP phase."""
        base = datetime(2026, 4, 20, 10, 0, 0, tzinfo=timezone.utc)
        deadline = _compute_deadline(base, NotificationPhase.FOLLOW_UP)
        assert deadline == datetime(2026, 4, 23, 10, 0, 0, tzinfo=timezone.utc)

    def test_compute_deadline_final(self):
        """Test _compute_deadline for FINAL phase."""
        base = datetime(2026, 4, 20, 10, 0, 0, tzinfo=timezone.utc)
        deadline = _compute_deadline(base, NotificationPhase.FINAL)
        expected = datetime(2026, 5, 20, 10, 0, 0, tzinfo=timezone.utc)
        assert deadline == expected

    def test_compute_deadline_not_required_fails(self):
        """Test _compute_deadline raises for NOT_REQUIRED."""
        base = datetime(2026, 4, 20, 10, 0, 0, tzinfo=timezone.utc)
        with pytest.raises(ValueError, match="NOT_REQUIRED"):
            _compute_deadline(base, NotificationPhase.NOT_REQUIRED)

    def test_compute_next_deadline_initial(self):
        """Test _compute_next_deadline returns INITIAL deadline when no notifications."""
        base = datetime(2026, 4, 20, 10, 0, 0, tzinfo=timezone.utc)
        next_deadline = _compute_next_deadline((), base)
        expected = datetime(2026, 4, 21, 10, 0, 0, tzinfo=timezone.utc)
        assert next_deadline == expected.isoformat()

    def test_compute_next_deadline_follow_up_after_initial(self):
        """Test _compute_next_deadline returns FOLLOW_UP after INITIAL submitted."""
        base = datetime(2026, 4, 20, 10, 0, 0, tzinfo=timezone.utc)
        initial_deadline = _compute_deadline(base, NotificationPhase.INITIAL)

        # Create mock initial notification
        mock_initial = NotificationRecord(
            notification_id="notif-001",
            incident_id="incident-001",
            phase=NotificationPhase.INITIAL,
            competent_authority_id="ca-001",
            submitted_at=base.isoformat(),
            deadline=initial_deadline.isoformat(),
            content=NotificationContent(
                description="Test",
                severity="high",
                impact="test",
                mitigation="test",
            ),
            submitted_by="test",
            ucl_014_binding="test",
        )

        next_deadline = _compute_next_deadline((mock_initial,), base)
        expected = datetime(2026, 4, 23, 10, 0, 0, tzinfo=timezone.utc)
        assert next_deadline == expected.isoformat()

    def test_compute_next_deadline_none_when_all_submitted(self):
        """Test _compute_next_deadline returns None when all phases submitted."""
        base = datetime(2026, 4, 20, 10, 0, 0, tzinfo=timezone.utc)
        initial_deadline = _compute_deadline(base, NotificationPhase.INITIAL)
        follow_up_deadline = _compute_deadline(base, NotificationPhase.FOLLOW_UP)
        final_deadline = _compute_deadline(base, NotificationPhase.FINAL)

        mock_initial = NotificationRecord(
            notification_id="notif-001",
            incident_id="incident-001",
            phase=NotificationPhase.INITIAL,
            competent_authority_id="ca-001",
            submitted_at=base.isoformat(),
            deadline=initial_deadline.isoformat(),
            content=NotificationContent(description="T", severity="H", impact="I", mitigation="M"),
            submitted_by="test",
            ucl_014_binding="test",
        )
        mock_follow_up = NotificationRecord(
            notification_id="notif-002",
            incident_id="incident-001",
            phase=NotificationPhase.FOLLOW_UP,
            competent_authority_id="ca-001",
            submitted_at=base.isoformat(),
            deadline=follow_up_deadline.isoformat(),
            content=NotificationContent(description="T", severity="H", impact="I", mitigation="M"),
            submitted_by="test",
            ucl_014_binding="test",
        )
        mock_final = NotificationRecord(
            notification_id="notif-003",
            incident_id="incident-001",
            phase=NotificationPhase.FINAL,
            competent_authority_id="ca-001",
            submitted_at=base.isoformat(),
            deadline=final_deadline.isoformat(),
            content=NotificationContent(description="T", severity="H", impact="I", mitigation="M"),
            submitted_by="test",
            ucl_014_binding="test",
        )

        next_deadline = _compute_next_deadline(
            (mock_initial, mock_follow_up, mock_final),
            base,
        )
        assert next_deadline is None

    def test_check_overdue_false(self):
        """Test _check_overdue returns False when no deadline missed."""
        base = datetime.now(timezone.utc)
        notifications: tuple = ()
        overdue = _check_overdue(notifications, base)
        assert overdue is False

    def test_check_overdue_true(self):
        """Test _check_overdue returns True when deadline missed."""
        past_base = datetime.now(timezone.utc) - timedelta(hours=25)
        notifications: tuple = ()
        overdue = _check_overdue(notifications, past_base)
        assert overdue is True

    def test_check_overdue_after_submission(self):
        """Test _check_overdue returns False when initial submitted even with past base."""
        past_base = datetime.now(timezone.utc) - timedelta(hours=25)
        initial_deadline = _compute_deadline(past_base, NotificationPhase.INITIAL)

        # Notification was submitted (even though late in this setup)
        mock_initial = NotificationRecord(
            notification_id="notif-001",
            incident_id="incident-001",
            phase=NotificationPhase.INITIAL,
            competent_authority_id="ca-001",
            submitted_at=past_base.isoformat(),
            deadline=initial_deadline.isoformat(),
            content=NotificationContent(description="T", severity="H", impact="I", mitigation="M"),
            submitted_by="test",
            ucl_014_binding="test",
        )

        overdue = _check_overdue((mock_initial,), past_base)
        assert overdue is False


# ---------------------------------------------------------------------------
# Test List Incidents
# ---------------------------------------------------------------------------

class TestListIncidents:
    """Test incident listing with filtering."""

    def test_list_incidents_all(self, engine):
        """Test list_incidents returns all with no filter."""
        engine.assess_significance(
            incident_id="incident-001",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["s1"],
            severity="critical",
        )
        engine.assess_significance(
            incident_id="incident-002",
            impact_scope="minimal",
            cross_border_potential=False,
            affected_systems=["s1"],
            severity="low",
        )

        incidents = engine.list_incidents()
        assert len(incidents) == 2

    def test_list_incidents_by_significance(self, engine):
        """Test list_incidents filters by significance."""
        engine.assess_significance(
            incident_id="incident-001",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["s1"],
            severity="critical",
        )
        engine.assess_significance(
            incident_id="incident-002",
            impact_scope="minimal",
            cross_border_potential=False,
            affected_systems=["s1"],
            severity="low",
        )

        significant = engine.list_incidents(significance=IncidentSignificance.SIGNIFICANT)
        assert len(significant) == 1
        assert significant[0] == "incident-001"

        not_significant = engine.list_incidents(significance=IncidentSignificance.NOT_SIGNIFICANT)
        assert len(not_significant) == 1
        assert not_significant[0] == "incident-002"

    def test_list_incidents_overdue_only(self, engine):
        """Test list_incidents filters by overdue status."""
        # Non-overdue incident
        engine.assess_significance(
            incident_id="incident-001",
            impact_scope="minimal",
            cross_border_potential=False,
            affected_systems=["s1"],
            severity="low",
        )

        # Overdue incident (significance time in past)
        past_time = datetime.now(timezone.utc) - timedelta(hours=25)
        engine._significance_times["incident-old"] = past_time
        engine._significances["incident-old"] = IncidentSignificance.SIGNIFICANT
        engine._significance_bases["incident-old"] = "Test"
        engine._notifications["incident-old"] = []

        overdue = engine.list_incidents(overdue_only=True)
        assert len(overdue) == 1
        assert overdue[0] == "incident-old"


# ---------------------------------------------------------------------------
# Test Convenience Functions
# ---------------------------------------------------------------------------

class TestConvenienceFunctions:
    """Test convenience functions."""

    def test_create_nis2_reporting_engine(self):
        """Test create_nis2_reporting_engine creates configured engine."""
        engine = create_nis2_reporting_engine()
        assert engine is not None
        assert isinstance(engine, NIS2IncidentReportingEngine)

    def test_create_nis2_reporting_engine_with_writer(self):
        """Test create_nis2_reporting_engine accepts control_writer."""
        engine = create_nis2_reporting_engine(control_writer=None)
        assert engine is not None


# ---------------------------------------------------------------------------
# Test Serialization
# ---------------------------------------------------------------------------

class TestSerialization:
    """Test to_dict() serialization for all schema types."""

    def test_cross_border_impact_to_dict(self, sample_cross_border_impact):
        """Test CrossBorderImpact.to_dict() serialization."""
        d = sample_cross_border_impact.to_dict()
        assert d["has_cross_border_impact"] is True
        assert d["status"] == "confirmed"
        assert len(d["affected_jurisdictions"]) == 3

    def test_competent_authority_to_dict(self, sample_competent_authority):
        """Test CompetentAuthority.to_dict() serialization."""
        d = sample_competent_authority.to_dict()
        assert d["authority_id"] == "nis2-ca-de-bsi"
        assert d["country_code"] == "DE"

    def test_notification_content_to_dict(self, sample_notification_content):
        """Test NotificationContent.to_dict() serialization."""
        d = sample_notification_content.to_dict()
        assert d["description"] == "Ransomware attack on production database server"
        assert d["severity"] == "critical"
        assert len(d["affected_systems"]) == 2
        assert d["cross_border_affected"] is True

    def test_notification_record_to_dict(self, engine, sample_notification_content):
        """Test NotificationRecord.to_dict() serialization."""
        engine.assess_significance(
            incident_id="incident-001",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["s1"],
            severity="critical",
        )

        notification = engine.track_notification(
            incident_id="incident-001",
            phase=NotificationPhase.INITIAL,
            content=sample_notification_content,
            competent_authority_id="ca-001",
            submitted_by="responder-001",
        )

        d = notification.to_dict()
        assert d["notification_id"] is not None
        assert d["phase"] == "initial"
        assert d["incident_id"] == "incident-001"
        assert "content" in d

    def test_notification_timeline_to_dict(self, engine, sample_notification_content):
        """Test NotificationTimeline.to_dict() serialization."""
        engine.assess_significance(
            incident_id="incident-001",
            impact_scope="substantial",
            cross_border_potential=True,
            affected_systems=["s1"],
            severity="critical",
        )

        engine.assess_cross_border(
            incident_id="incident-001",
            affected_jurisdictions=["DE"],
            assessment_basis="Test",
        )

        engine.track_notification(
            incident_id="incident-001",
            phase=NotificationPhase.INITIAL,
            content=sample_notification_content,
            competent_authority_id="ca-001",
            submitted_by="responder-001",
        )

        timeline = engine.get_timeline("incident-001")
        d = timeline.to_dict()

        assert d["incident_id"] == "incident-001"
        assert d["significance"] == "significant"
        assert len(d["notifications"]) == 1
        assert d["cross_border_impact"] is not None
        assert d["overdue"] is False


# ---------------------------------------------------------------------------
# Test Constants
# ---------------------------------------------------------------------------

class TestConstants:
    """Test module constants."""

    def test_deadline_hours_constants(self):
        """Test deadline hour constants are correct."""
        assert _INITIAL_DEADLINE_HOURS == 24
        assert _FOLLOW_UP_DEADLINE_HOURS == 72
        assert _FINAL_DEADLINE_DAYS == 30
