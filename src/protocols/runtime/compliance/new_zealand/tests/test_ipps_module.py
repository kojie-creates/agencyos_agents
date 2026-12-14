# coding: utf-8
"""
Tests for runtime/compliance/new_zealand/ipps_module.py -- WQ-UNI-3079.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.new_zealand.ipps_module import (
    register_ipp_compliance,
    assess_ipp_principle,
    get_ipp_compliance_record,
    assess_all_ipps,
    check_ipp_11_cross_border,
    configure_ipps_control_writer,
    IPPComplianceError,
    NZCrossBorderDataViolation,
    _emit_ipps_violation,
    _ipps_control_writer,
)
from src.protocols.runtime.compliance.new_zealand.schema import (
    IPPComplianceRecord,
    IPPAssessmentResult,
    NZPrivacyFramework,
    NZ_FAILURE_TYPES,
)


class TestIPPComplianceRecord:
    """Tests for IPPComplianceRecord creation and validation."""

    def test_valid_full_record(self):
        """Fully populated valid record is accepted."""
        record = IPPComplianceRecord(
            entity_id="entity-001",
            ipp_1_status="compliant",
            ipp_1_evidence="ev-001",
            ipp_2_status="not_applicable",
            ipp_3_status="compliant",
            ipp_4_status="partial",
            ipp_5_status="compliant",
            ipp_6_status="compliant",
            ipp_7_status="not_applicable",
            ipp_8_status="compliant",
            ipp_9_status="not_applicable",
            ipp_10_status="compliant",
            ipp_11_status="compliant",
            ipp_12_status="not_applicable",
            ipp_13_status="compliant",
            assessed_at="2026-04-27T00:00:00Z",
        )
        assert record.entity_id == "entity-001"
        assert record.ipp_1_status == "compliant"
        assert record.ipp_13_status == "compliant"
        assert record.assessed_at == "2026-04-27T00:00:00Z"

    def test_valid_minimal_record(self):
        """Minimal record with defaults is accepted."""
        record = IPPComplianceRecord(entity_id="entity-002")
        assert record.entity_id == "entity-002"
        assert record.ipp_1_status == "not_applicable"
        assert record.ipp_12_status == "not_applicable"

    def test_invalid_status_raises(self):
        """Invalid status value raises ValueError."""
        with pytest.raises(ValueError, match="IPP status values must be one of"):
            IPPComplianceRecord(
                entity_id="entity-003",
                ipp_1_status="invalid_status",
            )

    def test_non_compliant_status_valid(self):
        """non_compliant is a valid status."""
        record = IPPComplianceRecord(
            entity_id="entity-004",
            ipp_5_status="non_compliant",
            ipp_5_evidence="ev-fail-005",
        )
        assert record.ipp_5_status == "non_compliant"


class TestAssessIPPPrinciple:
    """Tests for assess_ipp_principle."""

    def test_assess_valid_principle(self):
        """Assessing a valid principle returns a record."""
        record = assess_ipp_principle(
            ipp_number=1,
            status="compliant",
            evidence="ev-assessment-001",
            entity_id="entity-assess-001",
        )
        assert record.entity_id == "entity-assess-001"
        assert record.ipp_1_status == "compliant"
        assert record.ipp_1_evidence == "ev-assessment-001"
        assert record.assessed_at != ""

    def test_assess_principle_12_unique_identifiers(self):
        """Assessing IPP 12 (unique identifiers) works correctly."""
        record = assess_ipp_principle(
            ipp_number=12,
            status="compliant",
            evidence="ev-unique-id-001",
            entity_id="entity-assess-012",
        )
        assert record.ipp_12_status == "compliant"
        assert record.ipp_12_evidence == "ev-unique-id-001"

    def test_invalid_principle_low(self):
        """IPP number below 1 raises ValueError."""
        with pytest.raises(ValueError, match="ipp_number must be between 1 and 13"):
            assess_ipp_principle(ipp_number=0, status="compliant", evidence="ev")

    def test_invalid_principle_high(self):
        """IPP number above 13 raises ValueError."""
        with pytest.raises(ValueError, match="ipp_number must be between 1 and 13"):
            assess_ipp_principle(ipp_number=14, status="compliant", evidence="ev")

    def test_invalid_status_value(self):
        """Invalid status raises ValueError."""
        with pytest.raises(ValueError, match="status must be one of"):
            assess_ipp_principle(ipp_number=1, status="invalid", evidence="ev")

    def test_assess_without_entity_id_generates_one(self):
        """Omitting entity_id auto-generates one."""
        record = assess_ipp_principle(
            ipp_number=1,
            status="compliant",
            evidence="ev",
        )
        assert record.entity_id.startswith("entity-")

    @pytest.mark.parametrize("ipp", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13])
    def test_all_principles_assessable(self, ipp):
        """All 13 IPPs can be assessed."""
        field = f"ipp_{ipp}_status"
        record = assess_ipp_principle(
            ipp_number=ipp,
            status="compliant",
            evidence=f"ev-{ipp:02d}",
            entity_id=f"entity-all-{ipp:02d}",
        )
        assert getattr(record, field) == "compliant"


class TestGetIPPComplianceRecord:
    """Tests for get_ipp_compliance_record."""

    def test_not_found_returns_none(self):
        """Returns None for non-existent entity."""
        result = get_ipp_compliance_record("nonexistent-entity")
        assert result is None

    def test_found_returns_record(self):
        """Returns record for existing entity."""
        record = IPPComplianceRecord(
            entity_id="entity-find-001",
            ipp_3_status="partial",
            ipp_3_evidence="ev-find",
            assessed_at="2026-04-27T00:00:00Z",
        )
        register_ipp_compliance(record)
        result = get_ipp_compliance_record("entity-find-001")
        assert result is not None
        assert result.ipp_3_status == "partial"
        assert result.ipp_3_evidence == "ev-find"


class TestFullAssessment:
    """Tests for full_assessment (all 13 IPPs)."""

    def test_full_assessment_all_compliant(self):
        """Full assessment with all compliant returns compliant status."""
        result = assess_all_ipps(
            entity_id="entity-full-001",
            ipp_1_status="compliant",
            ipp_2_status="compliant",
            ipp_3_status="compliant",
            ipp_4_status="compliant",
            ipp_5_status="compliant",
            ipp_6_status="compliant",
            ipp_7_status="compliant",
            ipp_8_status="compliant",
            ipp_9_status="compliant",
            ipp_10_status="compliant",
            ipp_11_status="compliant",
            ipp_12_status="compliant",
            ipp_13_status="compliant",
        )
        assert isinstance(result, IPPAssessmentResult)
        assert result.overall_status == "compliant"
        assert result.compliant_count == 13
        assert result.non_compliant_count == 0

    def test_full_assessment_with_non_compliant(self):
        """Full assessment with a non_compliant principle returns non_compliant."""
        result = assess_all_ipps(
            entity_id="entity-full-002",
            ipp_1_status="compliant",
            ipp_2_status="compliant",
            ipp_3_status="non_compliant",
            ipp_5_status="compliant",
        )
        assert result.overall_status == "non_compliant"
        assert result.non_compliant_count == 1

    def test_full_assessment_with_partial(self):
        """Full assessment with partial returns partial when no non_compliant."""
        result = assess_all_ipps(
            entity_id="entity-full-003",
            ipp_1_status="compliant",
            ipp_2_status="partial",
            ipp_5_status="compliant",
        )
        assert result.overall_status == "partial"
        assert result.partial_count == 1


class TestCrossBorderCheck:
    """Tests for check_ipp_11_cross_border."""

    def test_no_cross_border_disclosure(self):
        """When no cross-border disclosure, always compliant."""
        result = check_ipp_11_cross_border(
            entity_id="entity-cb-001",
            has_cross_border_disclosure=False,
        )
        assert result is True

    def test_compliant_via_individual_authorised(self):
        """Individual authorisation makes IPP 11 compliant."""
        result = check_ipp_11_cross_border(
            entity_id="entity-cb-002",
            has_cross_border_disclosure=True,
            individual_authorised=True,
        )
        assert result is True

    def test_violation_no_safeguards(self):
        """IPP 11 violation when cross-border without safeguards."""
        import runtime.compliance.new_zealand.ipps_module as mod

        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-011-001"

        with patch.object(mod, "_ipps_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                result = check_ipp_11_cross_border(
                    entity_id="entity-cb-005",
                    has_cross_border_disclosure=True,
                    individual_authorised=False,
                    adequate_jurisdiction=False,
                    contractual_safeguards=False,
                )

        assert result is False
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-014"
        assert record.violation_type == "NZ_CROSS_BORDER_DATA_VIOLATION"


class TestIPPAssessmentEngine:
    """Tests for IPPAssessmentEngine class."""

    def test_engine_assess_ipp(self):
        """Engine instance can assess a single IPP."""
        from src.protocols.runtime.compliance.new_zealand.ipps_module import IPPAssessmentEngine

        engine = IPPAssessmentEngine()
        record = engine.assess_ipp(
            ipp_number=5,
            status="compliant",
            evidence="ev-005",
            entity_id="entity-engine-001",
        )
        assert record.ipp_5_status == "compliant"
        assert record.ipp_5_evidence == "ev-005"

        stored = engine.get_compliance_record("entity-engine-001")
        assert stored is not None
        assert stored.ipp_5_status == "compliant"

    def test_engine_full_assessment(self):
        """Engine instance can perform full assessment."""
        from src.protocols.runtime.compliance.new_zealand.ipps_module import IPPAssessmentEngine

        engine = IPPAssessmentEngine()
        result = engine.full_assessment(
            entity_id="entity-engine-002",
            ipp_1_status="compliant",
            ipp_5_status="compliant",
            ipp_10_status="non_compliant",
            ipp_11_evidence="ev-cross-border",
        )
        assert result.overall_status == "non_compliant"
        assert result.non_compliant_count == 1
        assert result.ipp_compliance.ipp_10_status == "non_compliant"
        assert result.ipp_compliance.ipp_11_evidence == "ev-cross-border"

    def test_engine_with_control_writer(self):
        """Engine with control_writer emits violations."""
        from src.protocols.runtime.compliance.new_zealand.ipps_module import IPPAssessmentEngine

        mock_writer = MagicMock()
        engine = IPPAssessmentEngine(control_writer=mock_writer)

        import runtime.compliance.new_zealand.ipps_module as mod
        with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
            with patch.object(mod, "_ipps_control_writer", mock_writer):
                result = engine.full_assessment(
                    entity_id="entity-engine-cv-001",
                    ipp_1_status="non_compliant",
                    ipp_1_evidence="ev-fail",
                )

        assert result.overall_status == "non_compliant"
        mock_writer.write.assert_called()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.violation_type == "NZ_IPP_PRINCIPLE_VIOLATION"


class TestIPPControlViolationWriter:
    """Tests for ControlViolationWriter wiring in IPP module."""

    def test_emit_violation_no_writer(self):
        """_emit_ipps_violation is no-op when no writer configured."""
        _emit_ipps_violation(
            entity_id="entity-cv-001",
            violation_type="NZ_IPP_PRINCIPLE_VIOLATION",
            detected_at="2026-04-27T00:00:00Z",
        )

    def test_emit_violation_with_writer(self):
        """_emit_ipps_violation writes violation when writer is configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-ipp-001"

        import runtime.compliance.new_zealand.ipps_module as mod
        with patch.object(mod, "_ipps_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_ipps_violation(
                    entity_id="entity-cv-002",
                    violation_type="NZ_IPP_PRINCIPLE_VIOLATION",
                    detected_at="2026-04-27T12:00:00Z",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-014"
        assert record.violation_type == "NZ_IPP_PRINCIPLE_VIOLATION"
        assert record.actor_id == "entity-cv-002"

    def test_configure_control_writer(self):
        """configure_ipps_control_writer sets the module-level writer."""
        mock_writer = MagicMock()
        configure_ipps_control_writer(mock_writer)
        import runtime.compliance.new_zealand.ipps_module as mod
        assert mod._ipps_control_writer is mock_writer


class TestNZFailureTypes:
    """Tests for NZ_FAILURE_TYPES."""

    def test_failure_types_include_ipp_violation(self):
        """NZ_FAILURE_TYPES includes IPP violation."""
        assert "NZ_IPP_PRINCIPLE_VIOLATION" in NZ_FAILURE_TYPES

    def test_failure_types_include_cross_border(self):
        """NZ_FAILURE_TYPES includes cross-border violation."""
        assert "NZ_CROSS_BORDER_DATA_VIOLATION" in NZ_FAILURE_TYPES
