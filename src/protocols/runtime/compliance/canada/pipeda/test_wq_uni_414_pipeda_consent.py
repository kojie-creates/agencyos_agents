"""
WQ-UNI-414 — PIPEDA Consent Framework ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when processing without valid consent
2. Compliant path (valid consent) does NOT emit
3. Missing control_writer (None) does not crash
"""

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.canada.pipeda.consent_framework import (
    PIPEDAConsentFramework,
    PIPEDAConsentForm,
)


class TestPIPEDAConsentFrameworkControlViolationIntegration:
    """Test ControlViolationWriter integration in PIPEDAConsentFramework."""

    def test_violation_path_emits_record(self):
        """Processing without valid consent emits ControlViolationRecord UCL-024."""
        # Arrange: Create engine with mock control_writer
        mock_writer = MagicMock()
        engine = PIPEDAConsentFramework(control_writer=mock_writer)

        # Act: Process data without any consent recorded
        with pytest.raises(PermissionError) as exc_info:
            engine.process_data(
                data_subject_id="ds-001",
                purpose="marketing",
                data_to_process="email_campaign_payload",
            )

        # Assert: Violation was emitted
        assert "UCL-024" in str(exc_info.value)
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-024"
        assert record.rule_id == "pipeda-no-valid-consent"
        assert record.violation_type == "pipeda_consent_violation"
        assert record.actor_id == "ds-001"
        assert record.blocked is False

    def test_violation_emits_when_consent_withdrawn(self):
        """Processing after consent withdrawal emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = PIPEDAConsentFramework(control_writer=mock_writer)

        # Record consent first
        confirmation = engine.record_consent(
            data_subject_id="ds-002",
            purposes=("marketing",),
            consent_form=PIPEDAConsentForm.EXPLICIT,
        )
        consent_id = confirmation.consent_id

        # Withdraw consent (compliant path)
        engine.withdraw_consent(consent_id)

        # Act: Process data after withdrawal (violation path)
        with pytest.raises(PermissionError) as exc_info:
            engine.process_data(
                data_subject_id="ds-002",
                purpose="marketing",
            )

        # Assert: Violation emitted
        assert "UCL-024" in str(exc_info.value)
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-024"

    def test_compliant_path_no_emit(self):
        """Processing with valid consent does NOT emit."""
        # Arrange
        mock_writer = MagicMock()
        engine = PIPEDAConsentFramework(control_writer=mock_writer)

        # Record consent first
        engine.record_consent(
            data_subject_id="ds-003",
            purposes=("analytics",),
            consent_form=PIPEDAConsentForm.EXPLICIT,
        )

        # Act: Process data with valid consent (compliant path)
        result = engine.process_data(
            data_subject_id="ds-003",
            purpose="analytics",
            data_to_process="user_behavior_event",
        )

        # Assert: Processing succeeded, no violation emitted
        assert result["status"] == "processed"
        assert result["data_subject_id"] == "ds-003"
        assert result["purpose"] == "analytics"
        mock_writer.write.assert_not_called()

    def test_compliant_path_purpose_mismatch_no_emit(self):
        """Processing for purpose not covered by consent does NOT emit (consent not valid for that purpose)."""
        # Arrange
        mock_writer = MagicMock()
        engine = PIPEDAConsentFramework(control_writer=mock_writer)

        # Record consent for analytics only
        engine.record_consent(
            data_subject_id="ds-004",
            purposes=("analytics",),
            consent_form=PIPEDAConsentForm.EXPLICIT,
        )

        # Act: Process data for a different purpose (no consent)
        with pytest.raises(PermissionError) as exc_info:
            engine.process_data(
                data_subject_id="ds-004",
                purpose="marketing",
            )

        # Assert: Violation emitted for wrong purpose
        assert "UCL-024" in str(exc_info.value)
        mock_writer.write.assert_called_once()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = PIPEDAConsentFramework(control_writer=None)

        # Act + Assert: Should raise PermissionError but not crash
        with pytest.raises(PermissionError) as exc_info:
            engine.process_data(
                data_subject_id="ds-005",
                purpose="marketing",
            )
        assert "UCL-024" in str(exc_info.value)

    def test_violation_with_empty_data_subject_id_raises_value_error(self):
        """Empty data_subject_id raises ValueError before violation check."""
        mock_writer = MagicMock()
        engine = PIPEDAConsentFramework(control_writer=mock_writer)

        with pytest.raises(ValueError):
            engine.process_data(
                data_subject_id="",
                purpose="marketing",
            )
        # No violation should be emitted for validation errors
        mock_writer.write.assert_not_called()

    def test_violation_with_empty_purpose_raises_value_error(self):
        """Empty purpose raises ValueError before violation check."""
        mock_writer = MagicMock()
        engine = PIPEDAConsentFramework(control_writer=mock_writer)

        with pytest.raises(ValueError):
            engine.process_data(
                data_subject_id="ds-006",
                purpose="",
            )
        # No violation should be emitted for validation errors
        mock_writer.write.assert_not_called()


# ---------------------------------------------------------------------------
# WQ-ATTEST-16: PIPEDAConsentFramework 80% -> >=90% — real lifecycle behavior.
# record -> check_validity -> withdraw, validation errors, event-log emission,
# get_consent_record.
# ---------------------------------------------------------------------------

class _CapturingEventLog:
    def __init__(self):
        self.events = []

    def append_event(self, **kw):
        self.events.append(kw)
        return f"evt-{len(self.events)}"


class TestPIPEDAAttest:
    def test_record_check_withdraw_lifecycle_with_event_log(self):
        log = _CapturingEventLog()
        engine = PIPEDAConsentFramework(event_log=log)
        conf = engine.record_consent(
            data_subject_id="ds-attest-1", purposes=("marketing", "analytics"),
            consent_form=PIPEDAConsentForm.EXPLICIT,
            trace_id="t-1", turn_number=1, sequence=1,
        )
        assert conf.confirmed is True
        cid = conf.consent_id
        # event emitted
        assert any(e["payload"]["event_action"] == "consent_recorded" for e in log.events)
        # get_consent_record finds it
        assert engine.get_consent_record(cid) is not None
        # check_consent_validity matches a covered purpose
        assert engine.check_consent_validity("ds-attest-1", "marketing") is True
        assert engine.check_consent_validity("ds-attest-1", "unrelated") is False
        # withdraw
        wd = engine.withdraw_consent(cid, trace_id="t-1", turn_number=1, sequence=2)
        assert wd.original_consent_id == cid
        assert any(e["payload"]["event_action"] == "consent_withdrawn" for e in log.events)
        # after withdrawal, validity is False
        assert engine.check_consent_validity("ds-attest-1", "marketing") is False

    def test_record_consent_validation_errors(self):
        engine = PIPEDAConsentFramework()
        with pytest.raises(ValueError):
            engine.record_consent(data_subject_id="", purposes=("x",))
        with pytest.raises(ValueError):
            engine.record_consent(data_subject_id="ds", purposes=())

    def test_withdraw_validation_errors(self):
        engine = PIPEDAConsentFramework()
        with pytest.raises(ValueError):
            engine.withdraw_consent("")
        with pytest.raises(ValueError):
            engine.withdraw_consent("does-not-exist")

    def test_withdraw_already_withdrawn_raises(self):
        engine = PIPEDAConsentFramework()
        conf = engine.record_consent(data_subject_id="ds-attest-2", purposes=("svc",))
        engine.withdraw_consent(conf.consent_id)
        with pytest.raises(ValueError):
            engine.withdraw_consent(conf.consent_id)

    def test_check_validity_validation_errors(self):
        engine = PIPEDAConsentFramework()
        with pytest.raises(ValueError):
            engine.check_consent_validity("", "purpose")
        with pytest.raises(ValueError):
            engine.check_consent_validity("ds", "")

    def test_get_consent_record_unknown_returns_none(self):
        assert PIPEDAConsentFramework.get_consent_record("nope-xyz") is None
