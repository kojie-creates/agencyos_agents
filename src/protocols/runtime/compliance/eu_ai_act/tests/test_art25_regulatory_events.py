# coding: utf-8
# WQ-UNI-3449
"""
Tests for RegulatoryEventKind enum + RegulatoryEvent frozen dataclass.

REQ-3449-009: Unit tests for RegulatoryEvent + RegulatoryEventKind
(validation, immutability).
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art25_regulatory_events import (
    RegulatoryEvent,
    RegulatoryEventKind,
    annex_iii_reevaluation_queued,
    regulatory_event_category,
    regulatory_event_ingested,
    regulatory_reclassification_triggered,
)


# ---------------------------------------------------------------------------
# RegulatoryEventKind values
# ---------------------------------------------------------------------------

class TestRegulatoryEventKind:
    def test_four_values_exist(self):
        values = {e.value for e in RegulatoryEventKind}
        assert values == {
            "commission_guidelines_adopted",
            "ecj_ruling",
            "supervisor_reclassification_request",
            "national_law_amendment",
        }

    def test_is_string_enum(self):
        assert issubclass(RegulatoryEventKind, str)
        assert RegulatoryEventKind.COMMISSION_GUIDELINES_ADOPTED == "commission_guidelines_adopted"


# ---------------------------------------------------------------------------
# RegulatoryEvent construction + immutability
# ---------------------------------------------------------------------------

class TestRegulatoryEventConstruction:
    def test_minimal_construction(self):
        ev = RegulatoryEvent(
            event_id="ev-001",
            kind=RegulatoryEventKind.ECJ_RULING,
            source="ECJ Case C-123/45",
            summary="Test ruling",
            affected_dimensions=("intended_purpose",),
            affected_annex_iii_categories=("biometric",),
            effective_date="2026-06-01",
            url="https://example.com/ruling",
            detected_at="2026-05-20T00:00:00Z",
        )
        assert ev.event_id == "ev-001"
        assert ev.kind == RegulatoryEventKind.ECJ_RULING
        assert ev.source == "ECJ Case C-123/45"
        assert ev.summary == "Test ruling"
        assert ev.affected_dimensions == ("intended_purpose",)
        assert ev.affected_annex_iii_categories == ("biometric",)
        assert ev.effective_date == "2026-06-01"
        assert ev.url == "https://example.com/ruling"
        assert ev.detected_at == "2026-05-20T00:00:00Z"

    def test_default_fields(self):
        ev = RegulatoryEvent(
            event_id="ev-002",
            kind=RegulatoryEventKind.NATIONAL_LAW_AMENDMENT,
            source="Germany",
            summary="National amendment",
            detected_at="2026-05-20T00:00:00Z",
            effective_date="2026-07-01",
        )
        assert ev.affected_dimensions == ()
        assert ev.affected_annex_iii_categories == ()
        assert ev.url == ""

    def test_immutability(self):
        ev = RegulatoryEvent(
            event_id="ev-003",
            kind=RegulatoryEventKind.COMMISSION_GUIDELINES_ADOPTED,
            source="EU Commission",
            summary="Guidelines",
            detected_at="2026-05-20T00:00:00Z",
            effective_date="2026-07-01",
        )
        with pytest.raises(Exception):
            ev.event_id = "changed"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# __post_init__ validation
# ---------------------------------------------------------------------------

class TestRegulatoryEventValidation:
    def test_rejects_empty_event_id(self):
        with pytest.raises(ValueError, match="event_id must be non-empty"):
            RegulatoryEvent(
                event_id="",
                kind=RegulatoryEventKind.COMMISSION_GUIDELINES_ADOPTED,
                source="EU Commission",
                summary="Test",
                detected_at="2026-05-20T00:00:00Z",
                effective_date="2026-07-01",
            )

    def test_rejects_invalid_dimension(self):
        with pytest.raises(ValueError, match="affected_dimensions contains invalid"):
            RegulatoryEvent(
                event_id="ev-004",
                kind=RegulatoryEventKind.COMMISSION_GUIDELINES_ADOPTED,
                source="EU Commission",
                summary="Test",
                affected_dimensions=("nonexistent_dim",),
                detected_at="2026-05-20T00:00:00Z",
                effective_date="2026-07-01",
            )

    def test_rejects_mixed_valid_and_invalid_dimensions(self):
        with pytest.raises(ValueError, match="affected_dimensions contains invalid"):
            RegulatoryEvent(
                event_id="ev-005",
                kind=RegulatoryEventKind.COMMISSION_GUIDELINES_ADOPTED,
                source="EU Commission",
                summary="Test",
                affected_dimensions=("intended_purpose", "bogus_dim"),
                detected_at="2026-05-20T00:00:00Z",
                effective_date="2026-07-01",
            )

    def test_rejects_invalid_annex_iii_category(self):
        with pytest.raises(ValueError, match="affected_annex_iii_categories contains invalid"):
            RegulatoryEvent(
                event_id="ev-006",
                kind=RegulatoryEventKind.COMMISSION_GUIDELINES_ADOPTED,
                source="EU Commission",
                summary="Test",
                affected_annex_iii_categories=("not_a_real_category",),
                detected_at="2026-05-20T00:00:00Z",
                effective_date="2026-07-01",
            )

    def test_rejects_bad_iso8601_detected_at(self):
        with pytest.raises(ValueError, match="detected_at must be ISO8601"):
            RegulatoryEvent(
                event_id="ev-007",
                kind=RegulatoryEventKind.COMMISSION_GUIDELINES_ADOPTED,
                source="EU Commission",
                summary="Test",
                detected_at="not-a-date",
                effective_date="2026-07-01",
            )

    def test_rejects_empty_effective_date(self):
        with pytest.raises(ValueError, match="effective_date must be non-empty"):
            RegulatoryEvent(
                event_id="ev-008",
                kind=RegulatoryEventKind.COMMISSION_GUIDELINES_ADOPTED,
                source="EU Commission",
                summary="Test",
                detected_at="2026-05-20T00:00:00Z",
                effective_date="",
            )

    def test_accepts_valid_dimensions(self):
        ev = RegulatoryEvent(
            event_id="ev-009",
            kind=RegulatoryEventKind.SUPERVISOR_RECLASSIFICATION_REQUEST,
            source="Supervisory Authority",
            summary="Reclassification request",
            affected_dimensions=(
                "intended_purpose",
                "performance",
                "training_data",
            ),
            detected_at="2026-05-20T00:00:00Z",
            effective_date="2026-07-01",
        )
        assert len(ev.affected_dimensions) == 3

    def test_accepts_valid_annex_iii_categories(self):
        ev = RegulatoryEvent(
            event_id="ev-010",
            kind=RegulatoryEventKind.NATIONAL_LAW_AMENDMENT,
            source="France",
            summary="Amendment",
            affected_annex_iii_categories=("biometric", "education", "employment"),
            detected_at="2026-05-20T00:00:00Z",
            effective_date="2026-07-01",
        )
        assert len(ev.affected_annex_iii_categories) == 3

    def test_accepts_datetime_with_timezone(self):
        ev = RegulatoryEvent(
            event_id="ev-011",
            kind=RegulatoryEventKind.COMMISSION_GUIDELINES_ADOPTED,
            source="EU Commission",
            summary="Test",
            detected_at="2026-05-20T12:00:00+02:00",
            effective_date="2026-07-01",
        )
        assert ev.detected_at == "2026-05-20T12:00:00+02:00"


# ---------------------------------------------------------------------------
# Event-type strings
# ---------------------------------------------------------------------------

class TestEventTypeStrings:
    def test_regulatory_event_ingested_defined(self):
        assert regulatory_event_ingested == "regulatory_event_ingested"

    def test_regulatory_reclassification_triggered_defined(self):
        assert regulatory_reclassification_triggered == "regulatory_reclassification_triggered"

    def test_annex_iii_reevaluation_queued_defined(self):
        assert annex_iii_reevaluation_queued == "annex_iii_reevaluation_queued"


# ---------------------------------------------------------------------------
# regulatory_event_category helper
# ---------------------------------------------------------------------------

class TestRegulatoryEventCategory:
    def test_known_events_return_regulatory(self):
        assert regulatory_event_category(regulatory_event_ingested) == "regulatory"
        assert regulatory_event_category(regulatory_reclassification_triggered) == "regulatory"
        assert regulatory_event_category(annex_iii_reevaluation_queued) == "regulatory"

    def test_unknown_event_returns_unknown(self):
        assert regulatory_event_category("art25_change_classified") == "unknown"
        assert regulatory_event_category("") == "unknown"
        assert regulatory_event_category("not_an_event") == "unknown"
