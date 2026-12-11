# coding: utf-8
"""
Tests for runtime/compliance/uk/uk_gdpr_module.py -- WQ-UNI-225.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.uk.uk_gdpr_module import (
    document_divergence,
    lodge_ico_complaint,
    record_ico_response,
    get_divergence_record,
    get_divergence_by_system,
    get_ico_complaint,
    get_ico_complaints_by_system,
    UKGDPRDivergenceUndocumented,
    ICOComplaintUnaddressed,
    _emit_divergence_event,
    _emit_ico_complaint_event,
    _emit_ico_response_event,
    _emit_uk_gdpr_violation,
    configure_uk_gdpr_control_writer,
    evaluate,
    _uk_gdpr_control_writer,
)


class TestUKGDPRDivergence:
    """Tests for UK GDPR divergence documentation."""

    def test_document_divergence_valid(self):
        """Valid divergence documentation returns UKGDPRDivergenceRecord."""
        record = document_divergence(
            system_id="test-system-001",
            eu_gdpr_reference="Art. 77",
            uk_gdpr_reference="Art. 77",
            divergence_description="ICO as lead supervisory authority",
            legal_basis="adequacy",
            applicable_scope="cross_border",
            reviewed_by="DPO",
        )

        assert record.divergence_id.startswith("uk_gdpr_div_")
        assert record.system_id == "test-system-001"
        assert record.eu_gdpr_reference == "Art. 77"
        assert record.uk_gdpr_reference == "Art. 77"
        assert record.legal_basis == "adequacy"
        assert record.applicable_scope == "cross_border"

    def test_document_divergence_invalid_legal_basis(self):
        """Invalid legal_basis raises UKGDPRDivergenceUndocumented."""
        with pytest.raises(UKGDPRDivergenceUndocumented):
            document_divergence(
                system_id="test-system-002",
                eu_gdpr_reference="Art. 77",
                uk_gdpr_reference="Art. 77",
                divergence_description="Invalid legal basis",
                legal_basis="invalid_basis",
                applicable_scope="cross_border",
                reviewed_by="DPO",
            )

    def test_document_divergence_invalid_scope(self):
        """Invalid applicable_scope raises UKGDPRDivergenceUndocumented."""
        with pytest.raises(UKGDPRDivergenceUndocumented):
            document_divergence(
                system_id="test-system-003",
                eu_gdpr_reference="Art. 77",
                uk_gdpr_reference="Art. 77",
                divergence_description="Invalid scope",
                legal_basis="adequacy",
                applicable_scope="invalid_scope",
                reviewed_by="DPO",
            )


class TestICOCComplaint:
    """Tests for ICO complaint lodging."""

    def test_lodge_ico_complaint_valid(self):
        """Valid complaint lodging returns ICOComplaintRecord."""
        record = lodge_ico_complaint(
            data_subject_id="ds-001",
            system_id="test-system-ico-001",
            complaint_basis="right_of_access",
            ico_response_expected_by=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
            lodged_by="DataSubjectAdvocate",
        )

        assert record.complaint_ref.startswith("ico_")
        assert record.data_subject_id == "ds-001"
        assert record.system_id == "test-system-ico-001"
        assert record.complaint_basis == "right_of_access"
        assert record.status == "lodged"

    def test_lodge_ico_complaint_invalid_basis(self):
        """Invalid complaint_basis raises ICOComplaintUnaddressed."""
        with pytest.raises(ICOComplaintUnaddressed):
            lodge_ico_complaint(
                data_subject_id="ds-002",
                system_id="test-system-ico-002",
                complaint_basis="invalid_basis",
                ico_response_expected_by=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
                lodged_by="DataSubjectAdvocate",
            )


class TestICOResponse:
    """Tests for ICO response recording."""

    def test_record_ico_response_valid(self):
        """Valid response recording updates complaint status."""
        complaint = lodge_ico_complaint(
            data_subject_id="ds-003",
            system_id="test-system-ico-003",
            complaint_basis="right_to_erasure",
            ico_response_expected_by=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
            lodged_by="DataSubjectAdvocate",
        )

        updated = record_ico_response(
            complaint_ref=complaint.complaint_ref,
            response_summary="ICO has reviewed the complaint",
            updated_by="ICOOfficer",
        )

        assert updated.status == "response_received"

    def test_record_ico_response_not_found(self):
        """Nonexistent complaint raises ICOComplaintUnaddressed."""
        with pytest.raises(ICOComplaintUnaddressed):
            record_ico_response(
                complaint_ref="nonexistent-complaint",
                response_summary="Some response",
                updated_by="ICOOfficer",
            )


class TestUKGDPRQueryOperations:
    """Tests for UK GDPR query operations."""

    def test_get_divergence_record_not_found(self):
        """Returns None for nonexistent divergence."""
        result = get_divergence_record("nonexistent-div")
        assert result is None

    def test_get_divergence_by_system_not_found(self):
        """Returns None for system without divergence."""
        result = get_divergence_by_system("nonexistent-system-gdpr")
        assert result is None

    def test_get_divergence_by_system_found(self):
        """Returns divergence when found by system."""
        document_divergence(
            system_id="test-system-gdpr-001",
            eu_gdpr_reference="Chapter V",
            uk_gdpr_reference="Chapter V",
            divergence_description="Cross-border transfer rules",
            legal_basis="SCCs",
            applicable_scope="cross_border",
            reviewed_by="DPO",
        )

        result = get_divergence_by_system("test-system-gdpr-001")
        assert result is not None
        assert result.system_id == "test-system-gdpr-001"

    def test_get_ico_complaint_not_found(self):
        """Returns None for nonexistent complaint."""
        result = get_ico_complaint("nonexistent-complaint-ref")
        assert result is None

    def test_get_ico_complaints_by_system_none(self):
        """Returns empty list for system without complaints."""
        result = get_ico_complaints_by_system("nonexistent-system-ico")
        assert result == []


class TestUKGDPLegalBases:
    """Tests for all valid legal bases."""

    @pytest.mark.parametrize("basis", [
        "adequacy",
        "SCCs",
        "BCRs",
        "consent",
        "legitimate_interest",
    ])
    def test_valid_legal_bases(self, basis):
        """All valid legal bases are accepted."""
        record = document_divergence(
            system_id=f"test-system-basis-{basis}",
            eu_gdpr_reference="Art. 77",
            uk_gdpr_reference="Art. 77",
            divergence_description=f"Test divergence for {basis}",
            legal_basis=basis,
            applicable_scope="both",
            reviewed_by="DPO",
        )
        assert record.legal_basis == basis


class TestUKGDPRApplicableScopes:
    """Tests for all valid applicable scopes."""

    @pytest.mark.parametrize("scope", ["cross_border", "domestic", "both"])
    def test_valid_applicable_scopes(self, scope):
        """All valid applicable scopes are accepted."""
        record = document_divergence(
            system_id=f"test-system-scope-{scope}",
            eu_gdpr_reference="Art. 77",
            uk_gdpr_reference="Art. 77",
            divergence_description=f"Test divergence for scope {scope}",
            legal_basis="adequacy",
            applicable_scope=scope,
            reviewed_by="DPO",
        )
        assert record.applicable_scope == scope


class TestICOComplaintBases:
    """Tests for all valid complaint bases."""

    @pytest.mark.parametrize("basis", [
        "right_of_access",
        "right_to_erasure",
        "profiling",
        "other",
    ])
    def test_valid_complaint_bases(self, basis):
        """All valid complaint bases are accepted."""
        record = lodge_ico_complaint(
            data_subject_id=f"ds-basis-{basis}",
            system_id=f"test-system-ico-basis-{basis}",
            complaint_basis=basis,
            ico_response_expected_by=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
            lodged_by="Advocate",
        )
        assert record.complaint_basis == basis


class TestUKGDPRDivergenceDescription:
    """Tests for divergence descriptions."""

    def test_document_divergence_with_art_77(self):
        """Documents Art. 77 divergence correctly."""
        record = document_divergence(
            system_id="test-system-art77",
            eu_gdpr_reference="Art. 77",
            uk_gdpr_reference="Art. 77",
            divergence_description="Right to lodge complaint with lead SA - ICO retained as lead",
            legal_basis="adequacy",
            applicable_scope="both",
            reviewed_by="DPO",
        )
        assert "complaint" in record.divergence_description.lower()

    def test_document_divergence_with_chapter_v(self):
        """Documents Chapter V transfer divergence correctly."""
        record = document_divergence(
            system_id="test-system-chapv",
            eu_gdpr_reference="Chapter V",
            uk_gdpr_reference="Chapter V",
            divergence_description="Data transfers - UK GDPR Chapter V retained post-Brexit",
            legal_basis="SCCs",
            applicable_scope="cross_border",
            reviewed_by="DPO",
        )
        assert "transfer" in record.divergence_description.lower()

    def test_document_divergence_with_ico_enforcement(self):
        """Documents ICO enforcement divergence correctly."""
        record = document_divergence(
            system_id="test-system-ico-enforce",
            eu_gdpr_reference="Art. 58",
            uk_gdpr_reference="Art. 58",
            divergence_description="ICO enforcement powers - retained with max £17.5M or 4% turnover",
            legal_basis="adequacy",
            applicable_scope="both",
            reviewed_by="DPO",
        )
        assert "ico" in record.divergence_description.lower() or "enforcement" in record.divergence_description.lower()


class TestUKGDPREventEmission:
    """Tests for ImmutableEventLog event emission."""

    def test_emit_divergence_event_success(self):
        """_emit_divergence_event emits event when log is available."""
        from src.protocols.runtime.compliance.uk.schema import UKGDPRDivergenceRecord

        mock_log = MagicMock()
        mock_log.append_event.return_value = "event-gdpr-div-001"

        record = UKGDPRDivergenceRecord(
            divergence_id="div-emit-001",
            system_id="test-system-gdpr-emit",
            eu_gdpr_reference="Art. 77",
            uk_gdpr_reference="Art. 77",
            divergence_description="ICO as lead SA",
            legal_basis="adequacy",
            applicable_scope="both",
            documented_at="2026-04-19T00:00:00Z",
            reviewed_by="DPO",
        )

        with patch("runtime.compliance.uk.uk_gdpr_module._get_event_log", return_value=mock_log):
            result = _emit_divergence_event(
                record=record,
                trace_id="trace-gdpr-001",
                turn_number=13,
                sequence=130,
                region="UK",
                jurisdiction="UK",
            )

        assert result == "event-gdpr-div-001"
        call_kwargs = mock_log.append_event.call_args.kwargs
        assert call_kwargs["event_type"] == "uk_gdpr_divergence_documented"
        assert call_kwargs["payload"]["divergence_id"] == "div-emit-001"

    def test_emit_divergence_event_no_log_returns_empty(self):
        """_emit_divergence_event returns empty string when no log."""
        from src.protocols.runtime.compliance.uk.schema import UKGDPRDivergenceRecord

        record = UKGDPRDivergenceRecord(
            divergence_id="div-no-log-001",
            system_id="test-system-gdpr-no-log",
            eu_gdpr_reference="Chapter V",
            uk_gdpr_reference="Chapter V",
            divergence_description="UK GDPR Chapter V",
            legal_basis="SCCs",
            applicable_scope="cross_border",
            documented_at="2026-04-19T00:00:00Z",
            reviewed_by="DPO",
        )

        with patch("runtime.compliance.uk.uk_gdpr_module._get_event_log", return_value=None):
            result = _emit_divergence_event(
                record=record,
                trace_id="trace-gdpr-002",
                turn_number=14,
                sequence=140,
                region="UK",
                jurisdiction="UK",
            )

        assert result == ""

    def test_emit_ico_complaint_event_success(self):
        """_emit_ico_complaint_event emits event when log is available."""
        from src.protocols.runtime.compliance.uk.schema import ICOComplaintRecord

        mock_log = MagicMock()
        mock_log.append_event.return_value = "event-ico-001"

        record = ICOComplaintRecord(
            complaint_ref="ICO-emit-001",
            data_subject_id="ds-emit-001",
            system_id="test-system-ico-emit",
            complaint_basis="right_of_access",
            lodged_at="2026-04-19T00:00:00Z",
            ico_response_expected_by="2026-07-19T00:00:00Z",
            status="lodged",
        )

        with patch("runtime.compliance.uk.uk_gdpr_module._get_event_log", return_value=mock_log):
            result = _emit_ico_complaint_event(
                record=record,
                trace_id="trace-ico-001",
                turn_number=15,
                sequence=150,
                region="UK",
                jurisdiction="UK",
            )

        assert result == "event-ico-001"
        call_kwargs = mock_log.append_event.call_args.kwargs
        assert call_kwargs["event_type"] == "uk_ico_complaint_lodged"
        assert call_kwargs["payload"]["complaint_ref"] == "ICO-emit-001"

    def test_emit_ico_complaint_event_no_log_returns_empty(self):
        """_emit_ico_complaint_event returns empty string when no log."""
        from src.protocols.runtime.compliance.uk.schema import ICOComplaintRecord

        record = ICOComplaintRecord(
            complaint_ref="ICO-no-log-001",
            data_subject_id="ds-no-log-001",
            system_id="test-system-ico-no-log",
            complaint_basis="right_of_access",
            lodged_at="2026-04-19T00:00:00Z",
            ico_response_expected_by="2026-07-19T00:00:00Z",
            status="lodged",
        )

        with patch("runtime.compliance.uk.uk_gdpr_module._get_event_log", return_value=None):
            result = _emit_ico_complaint_event(
                record=record,
                trace_id="trace-ico-002",
                turn_number=16,
                sequence=160,
                region="UK",
                jurisdiction="UK",
            )

        assert result == ""

    def test_emit_ico_response_event_success(self):
        """_emit_ico_response_event emits event when log is available."""
        from src.protocols.runtime.compliance.uk.schema import ICOComplaintRecord

        mock_log = MagicMock()
        mock_log.append_event.return_value = "event-ico-resp-001"

        record = ICOComplaintRecord(
            complaint_ref="ICO-resp-001",
            data_subject_id="ds-resp-001",
            system_id="test-system-ico-resp",
            complaint_basis="right_of_access",
            lodged_at="2026-04-01T00:00:00Z",
            ico_response_expected_by="2026-07-01T00:00:00Z",
            status="under_review",
        )

        with patch("runtime.compliance.uk.uk_gdpr_module._get_event_log", return_value=mock_log):
            result = _emit_ico_response_event(
                record=record,
                response_summary="ICO dismissed complaint",
                trace_id="trace-ico-resp-001",
                turn_number=17,
                sequence=170,
                region="UK",
                jurisdiction="UK",
            )

        assert result == "event-ico-resp-001"
        call_kwargs = mock_log.append_event.call_args.kwargs
        assert call_kwargs["event_type"] == "uk_ico_complaint_response_received"
        assert call_kwargs["payload"]["complaint_ref"] == "ICO-resp-001"

    def test_emit_ico_response_event_no_log_returns_empty(self):
        """_emit_ico_response_event returns empty string when no log."""
        from src.protocols.runtime.compliance.uk.schema import ICOComplaintRecord

        record = ICOComplaintRecord(
            complaint_ref="ICO-resp-no-log-001",
            data_subject_id="ds-resp-no-log-001",
            system_id="test-system-ico-resp-no-log",
            complaint_basis="right_of_access",
            lodged_at="2026-04-01T00:00:00Z",
            ico_response_expected_by="2026-07-01T00:00:00Z",
            status="under_review",
        )

        with patch("runtime.compliance.uk.uk_gdpr_module._get_event_log", return_value=None):
            result = _emit_ico_response_event(
                record=record,
                response_summary="ICO dismissed",
                trace_id="trace-ico-resp-002",
                turn_number=18,
                sequence=180,
                region="UK",
                jurisdiction="UK",
            )

        assert result == ""


# ---------------------------------------------------------------------------
# WQ-UNI-429: ControlViolationWriter wiring tests
# ---------------------------------------------------------------------------

class TestUKGDPRControlViolationWriterWiring:
    """WQ-UNI-429: Tests for control_violation_writer wiring."""

    def test_emit_violation_no_writer(self):
        """_emit_uk_gdpr_violation is no-op when no writer configured."""
        # Should not raise even with None writer
        _emit_uk_gdpr_violation(
            system_id="test-system-violation",
            violation_type="uk_gdpr_violation",
            detected_at="2026-04-22T00:00:00Z",
        )

    def test_emit_violation_with_writer(self):
        """_emit_uk_gdpr_violation writes violation record when writer configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-uk-gdpr-001"

        import runtime.compliance.uk.uk_gdpr_module as mod
        with patch.object(mod, "_uk_gdpr_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_uk_gdpr_violation(
                    system_id="test-system-cv",
                    violation_type="uk_gdpr_violation",
                    detected_at="2026-04-22T12:00:00Z",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-039"
        assert record.violation_type == "uk_gdpr_violation"
        assert record.actor_id == "test-system-cv"
        assert record.rule_id == "uk-gdpr-divergence-gap"

    def test_configure_uk_gdpr_control_writer(self):
        """configure_uk_gdpr_control_writer sets the module-level writer."""
        mock_writer = MagicMock()
        configure_uk_gdpr_control_writer(mock_writer)
        # Module-level writer should be set
        import runtime.compliance.uk.uk_gdpr_module as mod
        assert mod._uk_gdpr_control_writer is mock_writer

    def test_evaluate_returns_false_on_violation(self):
        """evaluate() returns False and emits violation when no divergence on file."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-eval-001"

        with patch("runtime.compliance.uk.uk_gdpr_module._uk_gdpr_control_writer", mock_writer):
            with patch("runtime.compliance.uk.uk_gdpr_module._CONTROL_VIOLATION_AVAILABLE", True):
                result = evaluate(system_id="test-system-no-divergence")

        assert result is False
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-039"
        assert record.violation_type == "uk_gdpr_violation"

    def test_evaluate_returns_true_when_divergence_exists(self):
        """evaluate() returns True and emits no violation when divergence is on file."""
        mock_writer = MagicMock()
        # Pre-condition: divergence exists
        document_divergence(
            system_id="test-system-with-div",
            eu_gdpr_reference="Art. 77",
            uk_gdpr_reference="Art. 77",
            divergence_description="ICO as lead SA",
            legal_basis="adequacy",
            applicable_scope="both",
            reviewed_by="DPO",
        )

        result = evaluate(system_id="test-system-with-div")

        assert result is True
        mock_writer.write.assert_not_called()

    def test_evaluate_with_writer_parameter(self):
        """evaluate() accepts control_writer as a parameter."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-param-001"

        with patch("runtime.compliance.uk.uk_gdpr_module._uk_gdpr_control_writer", None):
            result = evaluate(
                system_id="test-system-param-writer",
                control_writer=mock_writer,
            )

        assert result is False
        mock_writer.write.assert_called_once()
