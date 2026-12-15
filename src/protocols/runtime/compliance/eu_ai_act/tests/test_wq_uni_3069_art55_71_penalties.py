# coding: utf-8
# WQ-UNI-3069
"""
Tests for EU AI Act Articles 55-71 Penalties, Enforcement, Governance Framework.

Coverage targets:
  1. Schema dataclasses (frozen, fields populated correctly)
  2. impose_penalty with various tiers and positive/zero amounts
  3. issue_enforcement with different action types
  4. record_governance
  5. generate_report summary structure
  6. Validation: invalid article_ref, negative amount_eur, empty authority/action_type
  7. ControlViolationWriter integration (write called on penalty/enforcement)
  8. ControlViolationWriter=None does not raise
  9. Module loads without ImportError
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art55_71_penalties_schema import (
    ActionType,
    EnforcementAction,
    EnforcementStatus,
    GovernanceOversight,
    PenaltyRecord,
    PenaltyTier,
    VALID_ARTICLE_REFS,
)
from src.protocols.runtime.compliance.eu_ai_act.art55_71_penalties import ART5571PenaltiesEngine


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_event_log():
    """Create a mock ImmutableEventLog."""
    mock_log = MagicMock()
    mock_log.append_event = MagicMock(return_value="event-art5571-001")
    return mock_log


@pytest.fixture
def engine(mock_event_log):
    """Create an engine instance with mock event log."""
    return ART5571PenaltiesEngine(
        event_log=mock_event_log,
        provider_name="Acme Corp",
        system_id="sys-001",
    )


@pytest.fixture
def engine_with_writer(mock_event_log):
    """Create an engine instance with a mock ControlViolationWriter."""
    writer = MagicMock()
    return ART5571PenaltiesEngine(
        event_log=mock_event_log,
        provider_name="Acme Corp",
        system_id="sys-001",
        control_writer=writer,
    ), writer


# ===========================================================================
# Schema Tests
# ===========================================================================

class TestPenaltyTier:
    def test_values(self):
        assert PenaltyTier.MINOR.value == "minor"
        assert PenaltyTier.MODERATE.value == "moderate"
        assert PenaltyTier.SIGNIFICANT.value == "significant"
        assert PenaltyTier.SEVERE.value == "severe"

    def test_membership(self):
        valid_tiers = {"minor", "moderate", "significant", "severe"}
        for tier in PenaltyTier:
            assert tier.value in valid_tiers


class TestActionType:
    def test_values(self):
        assert ActionType.WARNING.value == "warning"
        assert ActionType.PENALTY.value == "penalty"
        assert ActionType.REMEDY.value == "remedy"
        assert ActionType.SUSPENSION.value == "suspension"
        assert ActionType.WITHDRAWAL.value == "withdrawal"


class TestEnforcementStatus:
    def test_values(self):
        assert EnforcementStatus.ACTIVE.value == "active"
        assert EnforcementStatus.RESOLVED.value == "resolved"
        assert EnforcementStatus.EXPIRED.value == "expired"
        assert EnforcementStatus.APPEALED.value == "appealed"


class TestPenaltyRecord:
    def test_frozen(self):
        record = PenaltyRecord(
            penalty_id="pen-001",
            article_ref="99",
            tier="significant",
            amount_eur=500000.0,
            grounds="Non-compliance with Art 9",
            appeal_deadline="2026-06-01T00:00:00",
            imposed_at="2026-05-01T00:00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            record.amount_eur = 0  # type: ignore[misc]

    def test_fields_populated(self):
        record = PenaltyRecord(
            penalty_id="pen-001",
            article_ref="99",
            tier="severe",
            amount_eur=1000000.0,
            grounds="Prohibited practice",
            appeal_deadline="2026-07-01T00:00:00",
            imposed_at="2026-06-01T00:00:00",
        )
        assert record.penalty_id == "pen-001"
        assert record.article_ref == "99"
        assert record.tier == "severe"
        assert record.amount_eur == 1000000.0
        assert record.grounds == "Prohibited practice"
        assert record.appeal_deadline == "2026-07-01T00:00:00"
        assert record.imposed_at == "2026-06-01T00:00:00"


class TestEnforcementAction:
    def test_frozen(self):
        action = EnforcementAction(
            action_id="enf-001",
            authority="EC AI Office",
            action_type="warning",
            details="Formal warning regarding Art 14 compliance",
            deadline="2026-08-01T00:00:00",
            status="active",
        )
        with pytest.raises((AttributeError, TypeError)):
            action.status = "resolved"  # type: ignore[misc]

    def test_fields_populated(self):
        action = EnforcementAction(
            action_id="enf-001",
            authority="EC AI Office",
            action_type="suspension",
            details="Suspension order for high-risk system",
            deadline="2026-08-01T00:00:00",
            status="active",
        )
        assert action.action_id == "enf-001"
        assert action.authority == "EC AI Office"
        assert action.action_type == "suspension"
        assert action.details == "Suspension order for high-risk system"
        assert action.deadline == "2026-08-01T00:00:00"
        assert action.status == "active"


class TestGovernanceOversight:
    def test_frozen(self):
        record = GovernanceOversight(
            board_id="board-eu-001",
            meeting_schedule_last="2026-04-15",
            findings_published=True,
        )
        with pytest.raises((AttributeError, TypeError)):
            record.findings_published = False  # type: ignore[misc]

    def test_fields_populated(self):
        record = GovernanceOversight(
            board_id="board-eu-001",
            meeting_schedule_last="2026-04-15",
            findings_published=True,
            transparency_report_url="https://example.com/report",
        )
        assert record.board_id == "board-eu-001"
        assert record.meeting_schedule_last == "2026-04-15"
        assert record.findings_published is True
        assert record.transparency_report_url == "https://example.com/report"

    def test_transparency_report_url_default_none(self):
        record = GovernanceOversight(
            board_id="board-eu-001",
            meeting_schedule_last="2026-04-15",
            findings_published=False,
        )
        assert record.transparency_report_url is None


class TestValidArticleRefs:
    def test_all_55_to_71_present(self):
        expected = {str(i) for i in range(55, 72)}
        assert VALID_ARTICLE_REFS == expected

    def test_no_extra_refs(self):
        assert len(VALID_ARTICLE_REFS) == 17


# ===========================================================================
# impose_penalty Tests
# ===========================================================================

class TestImposePenalty:
    def test_returns_penalty_record(self, engine):
        result = engine.impose_penalty(
            article_ref="55",
            tier="minor",
            amount_eur=10000.0,
            grounds="Documentation deficiency",
            trace_id="trace-001",
        )
        assert isinstance(result, PenaltyRecord)
        assert result.article_ref == "55"
        assert result.tier == "minor"
        assert result.amount_eur == 10000.0
        assert result.grounds == "Documentation deficiency"
        assert result.penalty_id.startswith("pen-")
        assert result.imposed_at != ""

    def test_minor_tier(self, engine):
        result = engine.impose_penalty(
            article_ref="56",
            tier="minor",
            amount_eur=5000.0,
            grounds="Minor documentation gap",
            trace_id="trace-002",
        )
        assert result.tier == "minor"

    def test_moderate_tier(self, engine):
        result = engine.impose_penalty(
            article_ref="60",
            tier="moderate",
            amount_eur=50000.0,
            grounds="Transparency failure",
            trace_id="trace-003",
        )
        assert result.tier == "moderate"

    def test_significant_tier(self, engine):
        result = engine.impose_penalty(
            article_ref="65",
            tier="significant",
            amount_eur=250000.0,
            grounds="Human oversight failure with material harm",
            trace_id="trace-004",
        )
        assert result.tier == "significant"

    def test_severe_tier(self, engine):
        result = engine.impose_penalty(
            article_ref="71",
            tier="severe",
            amount_eur=5000000.0,
            grounds="Systematic prohibited practice",
            trace_id="trace-005",
        )
        assert result.tier == "severe"

    def test_zero_amount_penalty(self, engine):
        """A zero-euro penalty is a valid warning-type penalty."""
        result = engine.impose_penalty(
            article_ref="57",
            tier="minor",
            amount_eur=0.0,
            grounds="Procedural warning without fine",
            trace_id="trace-006",
        )
        assert result.amount_eur == 0.0

    def test_appends_to_event_log(self, mock_event_log):
        eng = ART5571PenaltiesEngine(
            event_log=mock_event_log,
            provider_name="Acme Corp",
            system_id="sys-001",
        )
        eng.impose_penalty(
            article_ref="58",
            tier="moderate",
            amount_eur=20000.0,
            grounds="Late filing",
            trace_id="trace-007",
        )
        assert mock_event_log.append_event.call_count >= 1

    def test_invalid_article_ref_raises(self, engine):
        with pytest.raises(ValueError, match="Invalid article_ref"):
            engine.impose_penalty(
                article_ref="99",
                tier="minor",
                amount_eur=1000.0,
                grounds="Test",
                trace_id="trace-bad",
            )

    def test_negative_amount_raises(self, engine):
        with pytest.raises(ValueError, match="amount_eur must be non-negative"):
            engine.impose_penalty(
                article_ref="55",
                tier="minor",
                amount_eur=-100.0,
                grounds="Test",
                trace_id="trace-neg",
            )


# ===========================================================================
# issue_enforcement Tests
# ===========================================================================

class TestIssueEnforcement:
    def test_returns_enforcement_action(self, engine):
        result = engine.issue_enforcement(
            authority="EC AI Office",
            action_type="warning",
            details="Formal warning regarding risk management",
            trace_id="trace-enf-001",
        )
        assert isinstance(result, EnforcementAction)
        assert result.authority == "EC AI Office"
        assert result.action_type == "warning"
        assert result.details == "Formal warning regarding risk management"
        assert result.action_id.startswith("enf-")
        assert result.status == "active"

    def test_warning_action_type(self, engine):
        result = engine.issue_enforcement(
            authority="National Authority",
            action_type="warning",
            details="Written warning",
            trace_id="trace-warn",
        )
        assert result.action_type == "warning"

    def test_penalty_action_type(self, engine):
        result = engine.issue_enforcement(
            authority="National Authority",
            action_type="penalty",
            details="Administrative fine",
            trace_id="trace-pen",
        )
        assert result.action_type == "penalty"

    def test_remedy_action_type(self, engine):
        result = engine.issue_enforcement(
            authority="National Authority",
            action_type="remedy",
            details="Corrective measures required",
            trace_id="trace-rem",
        )
        assert result.action_type == "remedy"

    def test_suspension_action_type(self, engine):
        result = engine.issue_enforcement(
            authority="National Authority",
            action_type="suspension",
            details="Suspension of service",
            trace_id="trace-susp",
        )
        assert result.action_type == "suspension"

    def test_withdrawal_action_type(self, engine):
        result = engine.issue_enforcement(
            authority="National Authority",
            action_type="withdrawal",
            details="Withdrawal from market",
            trace_id="trace-wd",
        )
        assert result.action_type == "withdrawal"

    def test_appends_to_event_log(self, mock_event_log):
        eng = ART5571PenaltiesEngine(
            event_log=mock_event_log,
            provider_name="Acme Corp",
            system_id="sys-001",
        )
        eng.issue_enforcement(
            authority="EC AI Office",
            action_type="remedy",
            details="Remedial action ordered",
            trace_id="trace-enf-log",
        )
        assert mock_event_log.append_event.call_count >= 1

    def test_empty_authority_raises(self, engine):
        with pytest.raises(ValueError, match="authority must be a non-empty string"):
            engine.issue_enforcement(
                authority="",
                action_type="warning",
                details="Test",
                trace_id="trace-empty",
            )

    def test_empty_action_type_raises(self, engine):
        with pytest.raises(ValueError, match="action_type must be a non-empty string"):
            engine.issue_enforcement(
                authority="EC AI Office",
                action_type="",
                details="Test",
                trace_id="trace-empty2",
            )


# ===========================================================================
# record_governance Tests
# ===========================================================================

class TestRecordGovernance:
    def test_returns_governance_oversight(self, engine):
        result = engine.record_governance(
            board_id="board-eu-001",
            meeting_date="2026-04-15",
            findings_published=True,
            trace_id="trace-gov-001",
        )
        assert isinstance(result, GovernanceOversight)
        assert result.board_id == "board-eu-001"
        assert result.meeting_schedule_last == "2026-04-15"
        assert result.findings_published is True

    def test_findings_not_published(self, engine):
        result = engine.record_governance(
            board_id="board-eu-002",
            meeting_date="2026-03-01",
            findings_published=False,
            trace_id="trace-gov-002",
        )
        assert result.findings_published is False

    def test_appends_to_event_log(self, mock_event_log):
        eng = ART5571PenaltiesEngine(
            event_log=mock_event_log,
            provider_name="Acme Corp",
            system_id="sys-001",
        )
        eng.record_governance(
            board_id="board-eu-003",
            meeting_date="2026-05-01",
            findings_published=True,
            trace_id="trace-gov-log",
        )
        assert mock_event_log.append_event.call_count >= 1


# ===========================================================================
# generate_report Tests
# ===========================================================================

class TestGenerateReport:
    def test_empty_report_structure(self, engine):
        report = engine.generate_report(trace_id="trace-rpt-001")
        assert report["report_type"] == "EU_AI_ACT_ART55_71_PENALTIES_SUMMARY"
        assert "generated_at" in report
        assert report["provider_name"] == "Acme Corp"
        assert report["system_id"] == "sys-001"
        assert report["region"] == "EU"
        assert report["jurisdiction"] == "EU"
        assert report["total_penalties"] == 0
        assert report["total_enforcements"] == 0
        assert report["total_governance_records"] == 0
        assert report["penalties"] == []
        assert report["enforcements"] == []
        assert report["governance_records"] == []

    def test_report_includes_penalties(self, engine):
        engine.impose_penalty(
            article_ref="55",
            tier="minor",
            amount_eur=10000.0,
            grounds="Doc gap",
            trace_id="trace-rpt-pen",
        )
        report = engine.generate_report(trace_id="trace-rpt-002")
        assert report["total_penalties"] == 1
        assert len(report["penalties"]) == 1
        assert report["penalties"][0]["amount_eur"] == 10000.0

    def test_report_includes_enforcements(self, engine):
        engine.issue_enforcement(
            authority="EC AI Office",
            action_type="suspension",
            details="Suspension order",
            trace_id="trace-rpt-enf",
        )
        report = engine.generate_report(trace_id="trace-rpt-003")
        assert report["total_enforcements"] == 1
        assert len(report["enforcements"]) == 1
        assert report["enforcements"][0]["action_type"] == "suspension"

    def test_report_includes_governance(self, engine):
        engine.record_governance(
            board_id="board-eu-001",
            meeting_date="2026-04-15",
            findings_published=True,
            trace_id="trace-rpt-gov",
        )
        report = engine.generate_report(trace_id="trace-rpt-004")
        assert report["total_governance_records"] == 1
        assert len(report["governance_records"]) == 1
        assert report["governance_records"][0]["board_id"] == "board-eu-001"

    def test_report_aggregates_all(self, engine):
        engine.impose_penalty(
            article_ref="55", tier="minor", amount_eur=1000.0,
            grounds="Test", trace_id="tr-agg-1",
        )
        engine.impose_penalty(
            article_ref="56", tier="moderate", amount_eur=5000.0,
            grounds="Test2", trace_id="tr-agg-2",
        )
        engine.issue_enforcement(
            authority="EC AI Office", action_type="warning",
            details="Warning", trace_id="tr-agg-3",
        )
        engine.record_governance(
            board_id="board-eu-001", meeting_date="2026-04-15",
            findings_published=True, trace_id="tr-agg-4",
        )
        report = engine.generate_report(trace_id="trace-rpt-005")
        assert report["total_penalties"] == 2
        assert report["total_enforcements"] == 1
        assert report["total_governance_records"] == 1

    def test_report_appends_event_log_event(self, mock_event_log):
        eng = ART5571PenaltiesEngine(
            event_log=mock_event_log,
            provider_name="Acme Corp",
            system_id="sys-001",
        )
        eng.generate_report(trace_id="trace-rpt-log")
        assert mock_event_log.append_event.call_count >= 1


# ===========================================================================
# ControlViolationWriter Integration Tests
# ===========================================================================

class TestControlWriterIntegration:
    def test_writer_called_on_penalty(self, engine_with_writer):
        engine, writer = engine_with_writer
        engine.impose_penalty(
            article_ref="55",
            tier="moderate",
            amount_eur=50000.0,
            grounds="Transparency failure",
            trace_id="trace-cw-001",
        )
        writer.write.assert_called_once()

    def test_writer_called_with_kwargs_on_penalty(self, engine_with_writer):
        engine, writer = engine_with_writer
        engine.impose_penalty(
            article_ref="55",
            tier="moderate",
            amount_eur=50000.0,
            grounds="Transparency failure",
            trace_id="trace-cw-002",
        )
        _, kwargs = writer.write.call_args
        assert "violation" in kwargs
        assert "trace_id" in kwargs
        assert "turn_number" in kwargs
        assert "sequence" in kwargs

    def test_writer_called_on_enforcement(self, engine_with_writer):
        engine, writer = engine_with_writer
        engine.issue_enforcement(
            authority="EC AI Office",
            action_type="suspension",
            details="Suspension for non-compliance",
            trace_id="trace-cw-003",
        )
        writer.write.assert_called_once()

    def test_writer_called_with_kwargs_on_enforcement(self, engine_with_writer):
        engine, writer = engine_with_writer
        engine.issue_enforcement(
            authority="EC AI Office",
            action_type="remedy",
            details="Remedial measures",
            trace_id="trace-cw-004",
        )
        _, kwargs = writer.write.call_args
        assert "violation" in kwargs
        assert "trace_id" in kwargs
        assert "turn_number" in kwargs
        assert "sequence" in kwargs

    def test_writer_not_called_on_zero_amount_penalty(self, engine_with_writer):
        """Zero-euro penalty does not trigger a violation write."""
        engine, writer = engine_with_writer
        engine.impose_penalty(
            article_ref="55",
            tier="minor",
            amount_eur=0.0,
            grounds="Procedural warning",
            trace_id="trace-cw-zero",
        )
        writer.write.assert_not_called()

    def test_writer_none_does_not_raise_on_penalty(self, engine):
        """engine fixture has control_writer=None by default."""
        result = engine.impose_penalty(
            article_ref="55",
            tier="minor",
            amount_eur=5000.0,
            grounds="Test",
            trace_id="trace-cw-none",
        )
        assert isinstance(result, PenaltyRecord)

    def test_writer_none_does_not_raise_on_enforcement(self, engine):
        result = engine.issue_enforcement(
            authority="EC AI Office",
            action_type="warning",
            details="Test warning",
            trace_id="trace-cw-none2",
        )
        assert isinstance(result, EnforcementAction)

    def test_writer_not_called_on_governance(self, engine_with_writer):
        """record_governance does not trigger violation emission."""
        engine, writer = engine_with_writer
        engine.record_governance(
            board_id="board-eu-001",
            meeting_date="2026-04-15",
            findings_published=True,
            trace_id="trace-cw-gov",
        )
        writer.write.assert_not_called()


# ===========================================================================
# Module Loading Test
# ===========================================================================

class TestModuleLoads:
    def test_import_schema(self):
        """Verify the schema module imports without error."""
        from src.protocols.runtime.compliance.eu_ai_act import art55_71_penalties_schema
        assert hasattr(art55_71_penalties_schema, "PenaltyTier")
        assert hasattr(art55_71_penalties_schema, "PenaltyRecord")
        assert hasattr(art55_71_penalties_schema, "EnforcementAction")
        assert hasattr(art55_71_penalties_schema, "GovernanceOversight")

    def test_import_engine(self):
        """Verify the engine module imports without error."""
        from src.protocols.runtime.compliance.eu_ai_act import art55_71_penalties
        assert hasattr(art55_71_penalties, "ART5571PenaltiesEngine")
