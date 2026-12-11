# coding: utf-8
"""
Tests for runtime/compliance/australia/app_module.py -- WQ-UNI-3066.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.australia.app_module import (
    register_app_compliance,
    assess_app_principle,
    get_app_compliance_record,
    check_cross_border_app8,
    APPComplianceError,
    CrossBorderDataViolation,
    _emit_app_registration_event,
    _emit_app_principle_assessed_event,
    _emit_app_violation,
    configure_app_control_writer,
    _app_control_writer,
)
from src.protocols.runtime.compliance.australia.schema import (
    APPComplianceRecord,
    AUSTRALIA_FAILURE_TYPES,
)


class TestAPPComplianceRecord:
    """Tests for APPComplianceRecord creation and validation."""

    def test_valid_full_record(self):
        """Fully populated valid record is accepted."""
        record = APPComplianceRecord(
            entity_id="entity-001",
            app_1_status="compliant",
            app_1_evidence="ev-001",
            app_2_status="not_applicable",
            app_3_status="compliant",
            app_4_status="partial",
            app_5_status="compliant",
            app_6_status="compliant",
            app_7_status="not_applicable",
            app_8_status="compliant",
            app_8_evidence="ev-008",
            app_8_is_cross_border=True,
            app_9_status="not_applicable",
            app_10_status="compliant",
            app_11_status="compliant",
            app_12_status="compliant",
            app_13_status="compliant",
            assessed_at="2026-04-27T00:00:00Z",
        )
        assert record.entity_id == "entity-001"
        assert record.app_1_status == "compliant"
        assert record.app_8_is_cross_border is True
        assert record.assessed_at == "2026-04-27T00:00:00Z"

    def test_valid_minimal_record(self):
        """Minimal record with defaults is accepted."""
        record = APPComplianceRecord(entity_id="entity-002")
        assert record.entity_id == "entity-002"
        assert record.app_1_status == "not_applicable"
        assert record.app_8_is_cross_border is False

    def test_invalid_status_raises(self):
        """Invalid status value raises ValueError."""
        with pytest.raises(ValueError, match="APP status values must be one of"):
            APPComplianceRecord(
                entity_id="entity-003",
                app_1_status="invalid_status",
            )

    def test_non_compliant_status_valid(self):
        """non_compliant is a valid status."""
        record = APPComplianceRecord(
            entity_id="entity-004",
            app_3_status="non_compliant",
            app_3_evidence="ev-fail-003",
        )
        assert record.app_3_status == "non_compliant"

    def test_partial_status_valid(self):
        """partial is a valid status."""
        record = APPComplianceRecord(
            entity_id="entity-005",
            app_5_status="partial",
        )
        assert record.app_5_status == "partial"


class TestRegisterAPPCompliance:
    """Tests for register_app_compliance."""

    def test_register_valid_record(self):
        """Valid registration stores the record."""
        record = APPComplianceRecord(
            entity_id="entity-reg-001",
            app_1_status="compliant",
            app_1_evidence="ev-001",
            assessed_at="2026-04-27T00:00:00Z",
        )
        register_app_compliance(record)
        stored = get_app_compliance_record("entity-reg-001")
        assert stored is not None
        assert stored.entity_id == "entity-reg-001"
        assert stored.app_1_status == "compliant"


class TestAssessAPPPrinciple:
    """Tests for assess_app_principle."""

    def test_assess_valid_principle(self):
        """Assessing a valid principle returns a record."""
        record = assess_app_principle(
            principle=1,
            status="compliant",
            evidence="ev-assessment-001",
            entity_id="entity-assess-001",
        )
        assert record.entity_id == "entity-assess-001"
        assert record.app_1_status == "compliant"
        assert record.app_1_evidence == "ev-assessment-001"
        assert record.assessed_at != ""

    def test_assess_principle_8_cross_border(self):
        """Assessing principle 8 works correctly."""
        record = assess_app_principle(
            principle=8,
            status="compliant",
            evidence="ev-cross-border-001",
            entity_id="entity-assess-008",
        )
        assert record.app_8_status == "compliant"
        assert record.app_8_evidence == "ev-cross-border-001"

    def test_invalid_principle_low(self):
        """Principle number below 1 raises ValueError."""
        with pytest.raises(ValueError, match="principle must be between 1 and 13"):
            assess_app_principle(principle=0, status="compliant", evidence="ev")

    def test_invalid_principle_high(self):
        """Principle number above 13 raises ValueError."""
        with pytest.raises(ValueError, match="principle must be between 1 and 13"):
            assess_app_principle(principle=14, status="compliant", evidence="ev")

    def test_invalid_status_value(self):
        """Invalid status raises ValueError."""
        with pytest.raises(ValueError, match="status must be one of"):
            assess_app_principle(principle=1, status="invalid", evidence="ev")

    def test_assess_without_entity_id_generates_one(self):
        """Omitting entity_id auto-generates one."""
        record = assess_app_principle(
            principle=1,
            status="compliant",
            evidence="ev",
        )
        assert record.entity_id.startswith("entity-")

    def test_assess_updates_stored_record(self):
        """Assess principle updates the stored record."""
        assess_app_principle(
            principle=1,
            status="compliant",
            evidence="ev-001",
            entity_id="entity-update-001",
        )
        record = assess_app_principle(
            principle=2,
            status="partial",
            evidence="ev-002",
            entity_id="entity-update-001",
        )
        assert record.app_1_status == "not_applicable"  # new record replaces old
        assert record.app_2_status == "partial"

    @pytest.mark.parametrize("principle", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13])
    def test_all_principles_assessable(self, principle):
        """All 13 principles can be assessed."""
        field = f"app_{principle}_status"
        record = assess_app_principle(
            principle=principle,
            status="compliant",
            evidence=f"ev-{principle:02d}",
            entity_id=f"entity-all-{principle:02d}",
        )
        assert getattr(record, field) == "compliant"


class TestGetAPPComplianceRecord:
    """Tests for get_app_compliance_record."""

    def test_not_found_returns_none(self):
        """Returns None for non-existent entity."""
        result = get_app_compliance_record("nonexistent-entity")
        assert result is None

    def test_found_returns_record(self):
        """Returns record for existing entity."""
        record = APPComplianceRecord(
            entity_id="entity-find-001",
            app_3_status="partial",
            app_3_evidence="ev-find",
            assessed_at="2026-04-27T00:00:00Z",
        )
        register_app_compliance(record)
        result = get_app_compliance_record("entity-find-001")
        assert result is not None
        assert result.app_3_status == "partial"
        assert result.app_3_evidence == "ev-find"


class TestCrossBorderCheck:
    """Tests for check_cross_border_app8."""

    def test_no_cross_border_flows(self):
        """When no cross-border flows, always compliant."""
        result = check_cross_border_app8(
            entity_id="entity-cb-001",
            has_cross_border_flows=False,
        )
        assert result is True

    def test_compliant_via_adequate_jurisdiction(self):
        """Adequate jurisdiction makes APP 8 compliant."""
        result = check_cross_border_app8(
            entity_id="entity-cb-002",
            has_cross_border_flows=True,
            adequate_jurisdiction=True,
        )
        assert result is True

    def test_compliant_via_consent(self):
        """Individual consent makes APP 8 compliant."""
        result = check_cross_border_app8(
            entity_id="entity-cb-003",
            has_cross_border_flows=True,
            consent_obtained=True,
        )
        assert result is True

    def test_compliant_via_contractual_safeguards(self):
        """Contractual safeguards make APP 8 compliant."""
        result = check_cross_border_app8(
            entity_id="entity-cb-004",
            has_cross_border_flows=True,
            contractual_safeguards=True,
        )
        assert result is True

    def test_violation_no_safeguards(self):
        """APP 8 violation when cross-border without safeguards."""
        import runtime.compliance.australia.app_module as mod

        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-008-001"

        with patch.object(mod, "_app_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                result = check_cross_border_app8(
                    entity_id="entity-cb-005",
                    has_cross_border_flows=True,
                    adequate_jurisdiction=False,
                    consent_obtained=False,
                    contractual_safeguards=False,
                )

        assert result is False
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040a"
        assert record.violation_type == "AU_CROSS_BORDER_DATA_VIOLATION"


class TestAPPControlViolationWriter:
    """Tests for ControlViolationWriter wiring in APP module."""

    def test_emit_violation_no_writer(self):
        """_emit_app_violation is no-op when no writer configured."""
        _emit_app_violation(
            entity_id="entity-cv-001",
            violation_type="AU_APP_PRINCIPLE_VIOLATION",
            detected_at="2026-04-27T00:00:00Z",
        )

    def test_emit_violation_with_writer(self):
        """_emit_app_violation writes violation when writer is configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-app-001"

        import runtime.compliance.australia.app_module as mod
        with patch.object(mod, "_app_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_app_violation(
                    entity_id="entity-cv-002",
                    violation_type="AU_APP_PRINCIPLE_VIOLATION",
                    detected_at="2026-04-27T12:00:00Z",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040a"
        assert record.violation_type == "AU_APP_PRINCIPLE_VIOLATION"
        assert record.actor_id == "entity-cv-002"

    def test_configure_control_writer(self):
        """configure_app_control_writer sets the module-level writer."""
        mock_writer = MagicMock()
        configure_app_control_writer(mock_writer)
        import runtime.compliance.australia.app_module as mod
        assert mod._app_control_writer is mock_writer


class TestAPPFailureTypes:
    """Tests for AUSTRALIA_FAILURE_TYPES."""

    def test_failure_types_include_app_violation(self):
        """AUSTRALIA_FAILURE_TYPES includes APP violation."""
        assert "AU_APP_PRINCIPLE_VIOLATION" in AUSTRALIA_FAILURE_TYPES

    def test_failure_types_include_cross_border(self):
        """AUSTRALIA_FAILURE_TYPES includes cross-border violation."""
        assert "AU_CROSS_BORDER_DATA_VIOLATION" in AUSTRALIA_FAILURE_TYPES


class TestAPPEventEmission:
    """Tests for event emission to ImmutableEventLog."""

    def test_emit_registration_event_no_log_returns_empty(self):
        """_emit_app_registration_event returns empty string when no log."""
        record = APPComplianceRecord(
            entity_id="entity-event-001",
            app_1_status="compliant",
            assessed_at="2026-04-27T00:00:00Z",
        )

        with patch("runtime.compliance.australia.app_module._get_event_log", return_value=None):
            result = _emit_app_registration_event(record)

        assert result == ""

    def test_emit_principle_assessed_no_log_returns_empty(self):
        """_emit_app_principle_assessed_event returns empty string when no log."""
        record = APPComplianceRecord(
            entity_id="entity-event-002",
            app_1_status="compliant",
            assessed_at="2026-04-27T00:00:00Z",
        )

        with patch("runtime.compliance.australia.app_module._get_event_log", return_value=None):
            result = _emit_app_principle_assessed_event(
                entity_id="entity-event-002",
                principle=1,
                status="compliant",
                record=record,
            )

        assert result == ""
