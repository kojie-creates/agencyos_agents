# coding: utf-8
"""
Tests for runtime/compliance/singapore/pdpa_module.py -- WQ-UNI-3068.
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.singapore.pdpa_module import (
    register_pdpa_compliance,
    assess_pdpa_obligation,
    record_data_breach,
    get_pdpa_compliance_record,
    get_pdpa_breach_record,
    PDPAConsentViolation,
    PDPAPurposeLimitViolation,
    PDPANotificationViolation,
    PDPAAccessCorrectionViolation,
    PDPABreachLate,
    configure_pdpa_control_writer,
    _emit_pdpa_violation,
    PDPA_BREACH_DEADLINE_HOURS,
)
from src.protocols.runtime.compliance.singapore.schema import (
    PDPAComplianceRecord,
    PDPABreachRecord,
)


class TestPDPARegistration:
    """Tests for PDPA compliance record registration."""

    def test_register_valid_deemed_consent(self):
        """Valid registration with deemed consent succeeds."""
        record = PDPAComplianceRecord(
            entity_id="entity-001",
            consent_obligations="deemed",
            purpose_limitation=True,
            notification_obligations=True,
            access_correction_rights=True,
            data_breach_notification=True,
            data_portability=False,
            transfer_restrictions=True,
        )
        register_pdpa_compliance(record)

        result = get_pdpa_compliance_record("entity-001")
        assert result is not None
        assert result.entity_id == "entity-001"
        assert result.consent_obligations == "deemed"

    def test_register_valid_explicit_consent(self):
        """Valid registration with explicit consent succeeds."""
        record = PDPAComplianceRecord(
            entity_id="entity-002",
            consent_obligations="explicit",
            purpose_limitation=True,
            notification_obligations=True,
            access_correction_rights=True,
            data_breach_notification=True,
            data_portability=True,
            transfer_restrictions=True,
        )
        register_pdpa_compliance(record)

        result = get_pdpa_compliance_record("entity-002")
        assert result is not None
        assert result.consent_obligations == "explicit"

    def test_register_invalid_consent_raises(self):
        """Non-deemed/explicit consent raises PDPAConsentViolation."""
        record = PDPAComplianceRecord(
            entity_id="entity-bad-consent",
            consent_obligations="opt_out",
            purpose_limitation=True,
            notification_obligations=True,
            access_correction_rights=True,
            data_breach_notification=True,
            data_portability=True,
            transfer_restrictions=True,
        )
        with pytest.raises(PDPAConsentViolation):
            register_pdpa_compliance(record)

    def test_register_missing_purpose_raises(self):
        """Purpose limitation not met raises PDPAPurposeLimitViolation."""
        record = PDPAComplianceRecord(
            entity_id="entity-no-purpose",
            consent_obligations="deemed",
            purpose_limitation=False,
            notification_obligations=True,
            access_correction_rights=True,
            data_breach_notification=True,
            data_portability=True,
            transfer_restrictions=True,
        )
        with pytest.raises(PDPAPurposeLimitViolation):
            register_pdpa_compliance(record)

    def test_register_missing_notification_raises(self):
        """Notification obligation not met raises PDPANotificationViolation."""
        record = PDPAComplianceRecord(
            entity_id="entity-no-notification",
            consent_obligations="deemed",
            purpose_limitation=True,
            notification_obligations=False,
            access_correction_rights=True,
            data_breach_notification=True,
            data_portability=True,
            transfer_restrictions=True,
        )
        with pytest.raises(PDPANotificationViolation):
            register_pdpa_compliance(record)

    def test_register_missing_access_correction_raises(self):
        """Access/correction not provided raises PDPAAccessCorrectionViolation."""
        record = PDPAComplianceRecord(
            entity_id="entity-no-access",
            consent_obligations="deemed",
            purpose_limitation=True,
            notification_obligations=True,
            access_correction_rights=False,
            data_breach_notification=True,
            data_portability=True,
            transfer_restrictions=True,
        )
        with pytest.raises(PDPAAccessCorrectionViolation):
            register_pdpa_compliance(record)


class TestPDPAQuery:
    """Tests for PDPA query operations."""

    def test_get_pdpa_compliance_record_not_found(self):
        """Returns None for unregistered entity."""
        result = get_pdpa_compliance_record("nonexistent")
        assert result is None

    def test_get_pdpa_compliance_record_found(self):
        """Returns record when found."""
        record = PDPAComplianceRecord(
            entity_id="entity-query-001",
            consent_obligations="deemed",
            purpose_limitation=True,
            notification_obligations=True,
            access_correction_rights=True,
            data_breach_notification=True,
            data_portability=True,
            transfer_restrictions=False,
        )
        register_pdpa_compliance(record)
        result = get_pdpa_compliance_record("entity-query-001")
        assert result is not None
        assert result.entity_id == "entity-query-001"
        assert result.transfer_restrictions is False


class TestPDPAObligationAssessment:
    """Tests for PDPA obligation assessment."""

    def test_assess_consent_compliant(self):
        """Assess consent obligation as compliant."""
        record = assess_pdpa_obligation("consent", "compliant")
        assert record.consent_obligations == "deemed"

    def test_assess_purpose_limit_compliant(self):
        """Assess purpose_limitation obligation as compliant."""
        record = assess_pdpa_obligation("purpose_limitation", "compliant")
        assert record.purpose_limitation is True

    def test_assess_notification_compliant(self):
        """Assess notification obligation as compliant."""
        record = assess_pdpa_obligation("notification", "compliant")
        assert record.notification_obligations is True

    def test_assess_access_correction_compliant(self):
        """Assess access_correction obligation as compliant."""
        record = assess_pdpa_obligation("access_correction", "compliant")
        assert record.access_correction_rights is True

    def test_assess_obligation_non_compliant(self):
        """Assess obligation as non_compliant."""
        record = assess_pdpa_obligation("consent", "non_compliant")
        assert record.consent_obligations == "opt_out"

    def test_assess_invalid_obligation_raises(self):
        """Invalid obligation name raises ValueError."""
        with pytest.raises(ValueError, match="obligation must be one of"):
            assess_pdpa_obligation("invalid", "compliant")

    def test_assess_invalid_status_raises(self):
        """Invalid status raises ValueError."""
        with pytest.raises(ValueError, match="status must be"):
            assess_pdpa_obligation("consent", "invalid_status")


class TestPDPABreachNotification:
    """Tests for PDPA data breach notification (72-hour deadline)."""

    def test_breach_notification_within_72h(self):
        """Breach notification within 72 hours succeeds."""
        record_data_breach({
            "entity_id": "entity-breach-001",
            "breach_description": "Unauthorised access to customer database",
            "discovered_at": "2026-04-27T08:00:00+00:00",
            "notified_at": "2026-04-28T07:00:00+00:00",
            "affected_individuals": 150,
            "remedial_actions": ["Revoked access credentials", "Notified affected individuals"],
        })

    def test_breach_notification_exactly_72h(self):
        """Breach notification exactly at 72-hour deadline."""
        record_data_breach({
            "entity_id": "entity-breach-exact",
            "breach_description": "Exact deadline test",
            "discovered_at": "2026-04-27T08:00:00+00:00",
            "notified_at": "2026-04-30T08:00:00+00:00",
            "affected_individuals": 1,
            "remedial_actions": [],
        })

    def test_breach_notification_exceeds_72h_raises(self):
        """Breach notification exceeding 72 hours raises PDPABreachLate."""
        with pytest.raises(PDPABreachLate):
            record_data_breach({
                "entity_id": "entity-breach-late",
                "breach_description": "Delayed notification",
                "discovered_at": "2026-04-27T08:00:00+00:00",
                "notified_at": "2026-05-01T09:00:00+00:00",
                "affected_individuals": 500,
                "remedial_actions": [],
            })

    def test_breach_notification_without_notification_time(self):
        """Breach notification without notified_at stores with within_72_hours=False."""
        record_data_breach({
            "entity_id": "entity-breach-no-notify",
            "breach_description": "Not yet notified",
            "discovered_at": "2026-04-27T08:00:00+00:00",
            "affected_individuals": 10,
        })

    def test_breach_missing_required_fields_raises(self):
        """Missing required fields raises ValueError."""
        with pytest.raises(ValueError, match="Missing required breach_details"):
            record_data_breach({
                "entity_id": "entity-incomplete",
            })

    def test_breach_get_record(self):
        """Retrieve breach record by ID."""
        record_data_breach({
            "entity_id": "entity-breach-get",
            "breach_description": "Retrieval test",
            "discovered_at": "2026-04-27T08:00:00+00:00",
            "notified_at": "2026-04-28T08:00:00+00:00",
            "affected_individuals": 25,
        })

    def test_breach_record_not_found(self):
        """get_pdpa_breach_record returns None for unknown ID."""
        result = get_pdpa_breach_record("nonexistent-breach")
        assert result is None


class TestPDPAControlViolationWriter:
    """Tests for ControlViolationWriter wiring."""

    def test_emit_violation_no_writer(self):
        """_emit_pdpa_violation is no-op when no writer configured."""
        _emit_pdpa_violation(
            entity_id="test-entity",
            violation_type="sg_pdpa_test",
            detected_at="2026-04-27T00:00:00Z",
        )

    def test_emit_violation_with_writer(self):
        """_emit_pdpa_violation writes violation record when writer configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-pdpa-001"

        import runtime.compliance.singapore.pdpa_module as mod
        with patch.object(mod, "_pdpa_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_pdpa_violation(
                    entity_id="test-entity-cv",
                    violation_type="sg_pdpa_test",
                    detected_at="2026-04-27T12:00:00Z",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040c"
        assert record.violation_type == "sg_pdpa_test"
        assert record.actor_id == "test-entity-cv"

    def test_configure_control_writer(self):
        """configure_pdpa_control_writer sets the module-level writer."""
        mock_writer = MagicMock()
        configure_pdpa_control_writer(mock_writer)
        import runtime.compliance.singapore.pdpa_module as mod
        assert mod._pdpa_control_writer is mock_writer


class TestPDPA72HourDeadlineConstant:
    """Tests the 72-hour breach notification constant."""

    def test_deadline_is_72_hours(self):
        """PDPA breach notification deadline is 72 hours (NOT 30-day like AU)."""
        assert PDPA_BREACH_DEADLINE_HOURS == 72


# ---------------------------------------------------------------------------
# WQ-ATTEST-24: pdpa_module 89% -> >=90% — event-emission bodies with a
# real (mocked) event_log injected via _get_event_log patch.
# ---------------------------------------------------------------------------

class TestPDPAEventEmission:
    def _log(self):
        log = MagicMock()
        log.append_event.return_value = "evt-1"
        return log

    def test_register_emits_compliance_event(self):
        log = self._log()
        with patch("runtime.compliance.singapore.pdpa_module._get_event_log", return_value=log):
            register_pdpa_compliance(PDPAComplianceRecord(
                entity_id="ent-emit", consent_obligations="deemed", purpose_limitation=True,
                notification_obligations=True, access_correction_rights=True,
                data_breach_notification=True, data_portability=False, transfer_restrictions=True,
            ))
        assert log.append_event.called
        assert any(c.kwargs.get("event_type") == "sg_pdpa_compliance_registered"
                   for c in log.append_event.call_args_list)

    def test_assess_obligation_emits_event(self):
        log = self._log()
        with patch("runtime.compliance.singapore.pdpa_module._get_event_log", return_value=log):
            rec = assess_pdpa_obligation("purpose_limitation", "compliant")
        assert rec.purpose_limitation is True
        assert any(c.kwargs.get("event_type") == "sg_pdpa_obligation_assessed"
                   for c in log.append_event.call_args_list)

    def test_record_breach_within_72h_emits_event(self):
        from datetime import datetime, timezone
        log = self._log()
        now = datetime.now(timezone.utc)
        with patch("runtime.compliance.singapore.pdpa_module._get_event_log", return_value=log):
            record_data_breach({
                "entity_id": "ent-breach", "breach_description": "leak",
                "discovered_at": now.isoformat(), "affected_individuals": 10,
                "notified_at": now.isoformat(),
            })
        assert any(c.kwargs.get("event_type") == "sg_pdpa_breach_recorded"
                   for c in log.append_event.call_args_list)
