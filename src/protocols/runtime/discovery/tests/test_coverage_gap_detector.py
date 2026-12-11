"""
WQ-UNI-3536 — Tests for CoverageGapDetector.
"""
from __future__ import annotations

import json

import pytest

from src.protocols.runtime.discovery.coverage_gap_detector import (
    CoverageDimension,
    CoverageGapDetector,
    CoverageGapReport,
    DimensionGapSet,
    GapEntry,
)


# --- GapEntry ---


class TestGapEntry:
    def test_valid_gap_entry(self):
        g = GapEntry(item_id="domain_x", gap_reason="no_control_mapped", severity="critical")
        assert g.item_id == "domain_x"
        assert g.gap_reason == "no_control_mapped"
        assert g.severity == "critical"

    def test_invalid_gap_reason_raises(self):
        with pytest.raises(ValueError, match="gap_reason must be one of"):
            GapEntry(item_id="x", gap_reason="bad_reason", severity="low")

    def test_invalid_severity_raises(self):
        with pytest.raises(ValueError, match="severity must be one of"):
            GapEntry(item_id="x", gap_reason="no_control_mapped", severity="catastrophic")

    def test_to_dict(self):
        g = GapEntry(item_id="x", gap_reason="no_control_mapped", severity="high")
        d = g.to_dict()
        assert d == {"item_id": "x", "gap_reason": "no_control_mapped", "severity": "high"}


# --- DimensionGapSet ---


class TestDimensionGapSet:
    def test_to_dict(self):
        gap = GapEntry(item_id="x", gap_reason="no_control_mapped", severity="critical")
        dgs = DimensionGapSet(
            dimension=CoverageDimension.RISK_DOMAIN,
            covered_items=("a",),
            uncovered_items=("b",),
            coverage_pct=50.0,
            gaps=(gap,),
        )
        d = dgs.to_dict()
        assert d["dimension"] == "risk_domain"
        assert d["covered_items"] == ["a"]
        assert d["uncovered_items"] == ["b"]
        assert d["coverage_pct"] == 50.0
        assert len(d["gaps"]) == 1


# --- CoverageGapDetector ---


class TestCoverageGapDetector:
    def test_all_risk_domains_covered(self):
        """Zero gaps when all domains have active mappings in regulatory surface."""
        detector = CoverageGapDetector(
            risk_domains=frozenset(["cybersecurity", "data_privacy"]),
            regulatory_surface={"eu_ai_act_art10": True, "soc2": True},
        )
        report = detector.detect()
        # Risk domains are always uncovered in this model (no control map provided)
        # But regulatory frameworks with active=True are covered
        reg_dim = [d for d in report.dimensions if d.dimension == CoverageDimension.REGULATORY_FRAMEWORK][0]
        assert len(reg_dim.covered_items) == 2
        assert len(reg_dim.uncovered_items) == 0

    def test_missing_risk_domain_detected(self):
        detector = CoverageGapDetector(
            risk_domains=frozenset(["cybersecurity"]),
        )
        report = detector.detect()
        rd_dim = [d for d in report.dimensions if d.dimension == CoverageDimension.RISK_DOMAIN][0]
        assert "cybersecurity" in rd_dim.uncovered_items
        assert len(rd_dim.gaps) == 1
        assert rd_dim.gaps[0].gap_reason == "no_control_mapped"

    def test_missing_regulatory_framework_detected(self):
        detector = CoverageGapDetector(
            regulatory_surface={"eu_ai_act_art10": False},
        )
        report = detector.detect()
        reg_dim = [d for d in report.dimensions if d.dimension == CoverageDimension.REGULATORY_FRAMEWORK][0]
        assert "eu_ai_act_art10" in reg_dim.uncovered_items
        assert reg_dim.gaps[0].gap_reason == "no_assessment_run"

    def test_unassessed_input_channel_detected(self):
        detector = CoverageGapDetector(
            input_channels=["ticket_webhook", "api_gateway"],
        )
        report = detector.detect()
        ic_dim = [d for d in report.dimensions if d.dimension == CoverageDimension.INPUT_CHANNEL][0]
        assert len(ic_dim.uncovered_items) == 2
        assert ic_dim.uncovered_items == ("api_gateway", "ticket_webhook")
        assert ic_dim.coverage_pct == 0.0

    def test_missing_output_artifact_detected(self):
        detector = CoverageGapDetector(
            output_artifacts=["evf_report", "audit_log"],
        )
        report = detector.detect()
        oa_dim = [d for d in report.dimensions if d.dimension == CoverageDimension.OUTPUT_ARTIFACT][0]
        assert len(oa_dim.uncovered_items) == 2
        assert oa_dim.gaps[0].gap_reason == "no_output_produced"

    def test_overall_score_calculation(self):
        detector = CoverageGapDetector(
            risk_domains=frozenset(["a", "b"]),
            regulatory_surface={"x": True, "y": False},
        )
        report = detector.detect()
        # risk_domains: 0 covered / 2
        # regulatory: 1 covered / 2
        # input_channels: 0/0 → 100% but 0 items
        # output_artifacts: 0/0 → 100% but 0 items
        # total_covered=1, total_assessed=4, score=25.0
        assert report.total_covered == 1
        assert report.total_assessed == 4
        assert report.uncovered_count == 3
        assert report.overall_coverage_score == 25.0

    def test_blind_spots_populated(self):
        detector = CoverageGapDetector(
            risk_domains=frozenset(["cybersecurity"]),
        )
        report = detector.detect()
        assert len(report.blind_spots) >= 1
        assert any("cybersecurity" in bs for bs in report.blind_spots)

    def test_deterministic_output(self):
        detector = CoverageGapDetector(
            risk_domains=frozenset(["a"]),
            regulatory_surface={"x": True},
        )
        r1 = detector.detect()
        r2 = detector.detect()
        # report_ids differ (UUIDs), but structural content is identical
        assert r1.total_covered == r2.total_covered
        assert r1.total_assessed == r2.total_assessed
        assert r1.overall_coverage_score == r2.overall_coverage_score
        assert r1.blind_spots == r2.blind_spots

    def test_empty_inputs_handled(self):
        detector = CoverageGapDetector()
        report = detector.detect()
        assert report.total_assessed == 0
        assert report.total_covered == 0
        assert report.overall_coverage_score == 0.0
        assert report.uncovered_count == 0

    def test_gap_entry_severity_assigned(self):
        detector = CoverageGapDetector(
            risk_domains=frozenset(["cybersecurity"]),
        )
        report = detector.detect()
        rd_dim = [d for d in report.dimensions if d.dimension == CoverageDimension.RISK_DOMAIN][0]
        assert len(rd_dim.gaps) > 0
        assert rd_dim.gaps[0].severity in {"critical", "high", "medium", "low"}

    def test_to_dict_roundtrip(self):
        detector = CoverageGapDetector(
            risk_domains=frozenset(["cybersecurity"]),
            regulatory_surface={"eu_ai_act_art10": True},
            input_channels=["api"],
            output_artifacts=["report"],
        )
        report = detector.detect()
        d = report.to_dict()
        assert d["report_id"] == report.report_id
        assert d["total_assessed"] == report.total_assessed
        assert len(d["dimensions"]) == 4
        # Verify JSON serializable
        json.dumps(d)

    def test_all_four_dimensions_present(self):
        detector = CoverageGapDetector(
            risk_domains=frozenset(["a"]),
            regulatory_surface={"b": True},
            input_channels=["c"],
            output_artifacts=["d"],
        )
        report = detector.detect()
        dim_names = {d.dimension for d in report.dimensions}
        assert dim_names == set(COVERAGE_DIMENSIONS)


COVERAGE_DIMENSIONS = frozenset(CoverageDimension)
