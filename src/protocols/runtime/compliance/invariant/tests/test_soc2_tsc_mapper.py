# coding: utf-8
"""
Tests for SOC 2 TSC Mapper — WQ-UNI-227.

Authority: team/handoffs/WQ-UNI-227_architect_design.md

Required invariants (per contract §Invariants):
  1. Every in-scope TSC criterion has at least one mapped OBEXGATE control.
  2. All evidence locations reference valid runtime artifacts.
  3. Control-to-criterion mapping is bidirectional.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.invariant.soc2_tsc_mapper import (
    TSC_CRITERIA,
    EvidenceLocationType,
    get_tsc_to_ucl_mapping,
    get_ucl_controls_for_tsc_criterion,
    get_privacy_controls_for_tsc_criterion,
    get_ucl_to_tsc_mapping,
    get_tsc_criteria_for_ucl_control,
    lookup_by_tsc_criterion,
    lookup_by_ucl_control,
    get_unmapped_tsc_criteria,
    get_unmapped_ucl_controls,
    get_coverage_summary,
    get_evidence_location_type,
    EVENT_TYPE_EVIDENCE_LOCATIONS,
    REPORT_TYPE_LOCATIONS,
)


# ---------------------------------------------------------------------------
# Invariant 1: Every in-scope TSC criterion has at least one mapped OBEXGATE control
# ---------------------------------------------------------------------------

class TestEveryTSCCriterionMapped:
    """Invariant 1: Every in-scope TSC criterion has at least one mapped OBEXGATE control."""

    def test_all_tsc_criteria_are_in_catalog(self):
        """All in-scope TSC criteria are in the TSC_CRITERIA catalog."""
        assert len(TSC_CRITERIA) == 43
        assert "CC6.1" in TSC_CRITERIA
        assert "A1.1" in TSC_CRITERIA
        assert "PI1.1" in TSC_CRITERIA
        assert "C1.1" in TSC_CRITERIA
        assert "P3.1" in TSC_CRITERIA
        # P1.x (Notice/Communication)
        assert "P1.1" in TSC_CRITERIA
        assert "P1.2" in TSC_CRITERIA
        assert "P1.3" in TSC_CRITERIA
        assert "P1.4" in TSC_CRITERIA
        assert "P1.5" in TSC_CRITERIA
        assert "P1.6" in TSC_CRITERIA
        assert "P1.7" in TSC_CRITERIA
        assert "P1.8" in TSC_CRITERIA
        assert "P1.9" in TSC_CRITERIA
        # P5.x (Use/Retention/Disposal)
        assert "P5.1" in TSC_CRITERIA
        assert "P5.2" in TSC_CRITERIA
        assert "P5.3" in TSC_CRITERIA

    def test_no_unmapped_tsc_criteria(self):
        """All TSC criteria have at least one UCL control mapped."""
        unmapped = get_unmapped_tsc_criteria()
        assert len(unmapped) == 0, f"Unmapped TSC criteria: {sorted(unmapped)}"

    def test_each_tsc_criterion_returns_controls(self):
        """Each TSC criterion maps to at least one UCL control."""
        for criterion in TSC_CRITERIA:
            controls = get_ucl_controls_for_tsc_criterion(criterion)
            assert len(controls) >= 1, f"{criterion} has no UCL controls mapped"

    def test_forward_mapping_completeness(self):
        """The forward mapping (TSC->UCL) covers all 43 criteria."""
        mapping = get_tsc_to_ucl_mapping()
        assert len(mapping) == 43
        for criterion, controls in mapping.items():
            assert isinstance(controls, list)
            assert len(controls) >= 1


# ---------------------------------------------------------------------------
# Invariant 2: All evidence locations reference valid runtime artifacts
# ---------------------------------------------------------------------------

class TestEvidenceLocationsValid:
    """Invariant 2: All evidence locations reference valid runtime artifacts."""

    def test_event_type_locations_are_known(self):
        """All event type locations are in EVENT_TYPE_EVIDENCE_LOCATIONS."""
        for event_type in EVENT_TYPE_EVIDENCE_LOCATIONS:
            loc = get_evidence_location_type(event_type)
            assert loc == EvidenceLocationType.EVENT_LOG, f"{event_type} should be event_log"

    def test_report_locations_are_known(self):
        """All report type locations are in REPORT_TYPE_LOCATIONS."""
        for report_type in REPORT_TYPE_LOCATIONS:
            loc = get_evidence_location_type(report_type)
            assert loc == EvidenceLocationType.REPORT, f"{report_type} should be report"

    def test_api_endpoint_heuristic(self):
        """API endpoints starting with /api/ are classified as api_endpoint."""
        loc = get_evidence_location_type("/api/v1/governance/status")
        assert loc == EvidenceLocationType.API_ENDPOINT

    def test_unknown_location_returns_unknown(self):
        """Unknown evidence refs return 'unknown'."""
        loc = get_evidence_location_type("made_up_evidence_type")
        assert loc == "unknown"

    def test_event_types_match_immutable_event_log(self):
        """Event types in the mapper exist in the EventType enum."""
        from src.protocols.runtime.state.immutable_event_log import EventType

        all_event_types = {e.value for e in EventType}
        for evt in EVENT_TYPE_EVIDENCE_LOCATIONS:
            assert evt in all_event_types, f"EventType {evt} not in enum"

    def test_report_types_match_report_schema(self):
        """Report types in the mapper exist in the ReportType enum."""
        from src.protocols.runtime.reporting.schemas import ReportType

        all_report_types = {r.value for r in ReportType}
        for rpt in REPORT_TYPE_LOCATIONS:
            assert rpt in all_report_types, f"ReportType {rpt} not in enum"


# ---------------------------------------------------------------------------
# Invariant 3: Control-to-criterion mapping is bidirectional
# ---------------------------------------------------------------------------

class TestBidirectionalMapping:
    """Invariant 3: Control-to-criterion mapping is bidirectional."""

    def test_reverse_mapping_returns_tsc_for_ucl(self):
        """UCL control lookup returns TSC criteria."""
        # UCL-011 maps to CC6.1 per the mapping JSON
        criteria = get_tsc_criteria_for_ucl_control("UCL-011")
        assert isinstance(criteria, list)
        assert len(criteria) >= 1

    def test_reverse_mapping_all_controls_mapped(self):
        """All UCL controls appear in the reverse mapping."""
        reverse = get_ucl_to_tsc_mapping()
        assert len(reverse) >= 21

    def test_bidirectional_consistency(self):
        """Forward and reverse mappings are consistent."""
        forward = get_tsc_to_ucl_mapping()
        reverse = get_ucl_to_tsc_mapping()

        # For each TSC criterion, every UCL control it maps to
        # should also map back to that criterion
        for criterion, controls in forward.items():
            for control in controls:
                back = reverse.get(control, [])
                assert criterion in back, (
                    f"Inconsistent mapping: {criterion} -> {control} "
                    f"but {control} does not map back to {criterion}"
                )

    def test_coverage_summary_shows_full_coverage(self):
        """Coverage summary confirms all criteria and controls are mapped."""
        summary = get_coverage_summary()
        assert summary["all_tsc_mapped"] is True
        assert summary["all_controls_mapped"] is True
        assert summary["mapped_tsc_criteria"] == 43
        assert summary["unmapped_tsc_criteria"] == []
        assert summary["unmapped_ucl_controls"] == []


# ---------------------------------------------------------------------------
# Lookup helpers
# ---------------------------------------------------------------------------

class TestLookupHelpers:
    """Verify lookup helper functions."""

    def test_lookup_by_tsc_criterion(self):
        result = lookup_by_tsc_criterion("CC6.1")
        assert result["criterion_id"] == "CC6.1"
        assert "ucl_controls" in result
        assert result["coverage"] == "full"

    def test_lookup_by_ucl_control(self):
        result = lookup_by_ucl_control("UCL-011")
        assert result["control_id"] == "UCL-011"
        assert "tsc_criteria" in result
        assert "tier" in result

    def test_lookup_by_invalid_ucl_raises(self):
        with pytest.raises(ValueError, match="Invalid UCL|UCL-999"):
            get_tsc_criteria_for_ucl_control("UCL-999")

    def test_get_unmapped_tsc_returns_empty_set(self):
        unmapped = get_unmapped_tsc_criteria()
        assert isinstance(unmapped, set)
        assert len(unmapped) == 0

    def test_get_unmapped_ucl_returns_empty_set(self):
        unmapped = get_unmapped_ucl_controls()
        assert isinstance(unmapped, set)
        assert len(unmapped) == 0

    def test_get_privacy_controls_for_tsc_criterion_p1(self):
        """Bridge function returns UCL controls for P1.x criteria."""
        controls = get_privacy_controls_for_tsc_criterion("P1.1")
        assert controls == ["UCL-014"]

    def test_get_privacy_controls_for_tsc_criterion_p5(self):
        """Bridge function returns UCL controls for P5.x criteria."""
        assert get_privacy_controls_for_tsc_criterion("P5.1") == ["UCL-012"]
        assert get_privacy_controls_for_tsc_criterion("P5.2") == ["UCL-007"]
        assert get_privacy_controls_for_tsc_criterion("P5.3") == ["UCL-008"]

    def test_get_privacy_controls_for_non_privacy_raises(self):
        """Bridge function raises KeyError for non-privacy criteria."""
        with pytest.raises(KeyError, match="Not a privacy criterion"):
            get_privacy_controls_for_tsc_criterion("CC6.1")

    def test_get_privacy_controls_for_unknown_raises(self):
        """Bridge function raises KeyError for unknown criteria."""
        with pytest.raises(KeyError, match="Unknown TSC criterion"):
            get_privacy_controls_for_tsc_criterion("P99.9")


class TestPrivacyP1AndP5Criteria:
    """Verify all P1.x (Notice/Communication) and P5.x (Use/Retention/Disposal) criteria are present and mapped."""

    _new_criteria = [
        "P1.1", "P1.2", "P1.3", "P1.4", "P1.5", "P1.6", "P1.7", "P1.8", "P1.9",
        "P5.1", "P5.2", "P5.3",
    ]

    def test_p1_p5_criteria_in_tsc_catalog(self):
        """All 12 new P1.x and P5.x criteria are in TSC_CRITERIA."""
        for criterion in self._new_criteria:
            assert criterion in TSC_CRITERIA, f"{criterion} not in TSC_CRITERIA"

    def test_p1_criteria_mapped_to_ucl(self):
        """Each P1.x criterion maps to at least one UCL control."""
        for criterion in ["P1.1", "P1.2", "P1.3", "P1.4", "P1.5", "P1.6", "P1.7", "P1.8", "P1.9"]:
            controls = get_ucl_controls_for_tsc_criterion(criterion)
            assert len(controls) >= 1, f"{criterion} has no UCL controls mapped"

    def test_p5_criteria_mapped_to_ucl(self):
        """Each P5.x criterion maps to at least one UCL control."""
        for criterion in ["P5.1", "P5.2", "P5.3"]:
            controls = get_ucl_controls_for_tsc_criterion(criterion)
            assert len(controls) >= 1, f"{criterion} has no UCL controls mapped"

    def test_p1_criteria_use_specific_ucl_controls(self):
        """P1.x criteria map to the correct UCL controls per WQ-UNI-387 spec."""
        # P1.1 → UCL-014 (audit trail / notice records)
        assert get_ucl_controls_for_tsc_criterion("P1.1") == ["UCL-014"]
        # P1.4 → UCL-012 (retention/disposal)
        assert get_ucl_controls_for_tsc_criterion("P1.4") == ["UCL-012"]
        # P1.8 → UCL-014 (monitoring via audit)
        assert get_ucl_controls_for_tsc_criterion("P1.8") == ["UCL-014"]

    def test_p5_criteria_mapped_to_ucl(self):
        """Each P5.x criterion maps to at least one UCL control."""
        for criterion in ["P5.1", "P5.2", "P5.3"]:
            controls = get_ucl_controls_for_tsc_criterion(criterion)
            assert len(controls) >= 1, f"{criterion} has no UCL controls mapped"

    def test_p5_criteria_use_specific_ucl_controls(self):
        """P5.x criteria map to the correct UCL controls per WQ-UNI-387 spec."""
        # P5.1 → UCL-012 (Use, Retention, Disposal)
        assert get_ucl_controls_for_tsc_criterion("P5.1") == ["UCL-012"]
        # P5.2 → UCL-007 (Retention)
        assert get_ucl_controls_for_tsc_criterion("P5.2") == ["UCL-007"]
        # P5.3 → UCL-008 (Disposal)
        assert get_ucl_controls_for_tsc_criterion("P5.3") == ["UCL-008"]

class TestPublicExports:
    """Verify soc2_tsc_mapper module exports required public API."""

    def test_module_exports_tsc_criteria(self):
        from src.protocols.runtime.compliance.invariant.soc2_tsc_mapper import TSC_CRITERIA
        assert TSC_CRITERIA is not None

    def test_module_exports_evidence_location_type(self):
        from src.protocols.runtime.compliance.invariant.soc2_tsc_mapper import EvidenceLocationType
        assert EvidenceLocationType.EVENT_LOG == "event_log"

    def test_module_exports_coverage_functions(self):
        from src.protocols.runtime.compliance.invariant.soc2_tsc_mapper import get_coverage_summary
        summary = get_coverage_summary()
        assert "all_tsc_mapped" in summary
        assert "all_controls_mapped" in summary
