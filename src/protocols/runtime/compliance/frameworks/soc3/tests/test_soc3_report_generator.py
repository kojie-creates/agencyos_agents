"""
Tests for SOC3ReportGenerator — WQ-UNI-2970.

Coverage targets (100%):
  - unqualified opinion: all 5 TSC categories pass
  - qualified opinion: 1 failing category
  - qualified opinion: 2 failing categories
  - adverse opinion: 3+ failing categories
  - frozen dataclass (immutability)
  - ISO 8601 UTC timestamp format
  - emit violation with writer (qualified)
  - emit violation with writer (adverse)
  - no emit when unqualified
  - no emit when writer is None
  - bool inputs accepted (True/False)
  - ComplianceResult inputs accepted
  - mixed bool/ComplianceResult inputs
  - tsc_results keys match expected categories
"""

from __future__ import annotations

import re
from dataclasses import FrozenInstanceError
from unittest.mock import MagicMock, call

import pytest

from src.protocols.runtime.compliance.frameworks.soc3.soc3_report_generator import (
    SOC3Report,
    SOC3ReportGenerator,
    ComplianceResult,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_ALL_PASS = dict(
    security_cc=True,
    availability_a1=True,
    confidentiality_cc=True,
    processing_integrity_pi1=True,
    privacy_p1_p8=True,
)

_ISO8601_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?\+00:00$"
)


def _make_gen(writer=None) -> SOC3ReportGenerator:
    return SOC3ReportGenerator(control_writer=writer)


# ---------------------------------------------------------------------------
# Opinion thresholds
# ---------------------------------------------------------------------------


def test_unqualified_all_pass():
    gen = _make_gen()
    report = gen.generate(**_ALL_PASS)
    assert report.overall_opinion == "unqualified"


def test_qualified_one_fail():
    gen = _make_gen()
    report = gen.generate(
        security_cc=False,
        availability_a1=True,
        confidentiality_cc=True,
        processing_integrity_pi1=True,
        privacy_p1_p8=True,
    )
    assert report.overall_opinion == "qualified"


def test_qualified_two_fail():
    gen = _make_gen()
    report = gen.generate(
        security_cc=False,
        availability_a1=False,
        confidentiality_cc=True,
        processing_integrity_pi1=True,
        privacy_p1_p8=True,
    )
    assert report.overall_opinion == "qualified"


def test_adverse_three_fail():
    gen = _make_gen()
    report = gen.generate(
        security_cc=False,
        availability_a1=False,
        confidentiality_cc=False,
        processing_integrity_pi1=True,
        privacy_p1_p8=True,
    )
    assert report.overall_opinion == "adverse"


def test_adverse_all_fail():
    gen = _make_gen()
    report = gen.generate(
        security_cc=False,
        availability_a1=False,
        confidentiality_cc=False,
        processing_integrity_pi1=False,
        privacy_p1_p8=False,
    )
    assert report.overall_opinion == "adverse"


# ---------------------------------------------------------------------------
# Frozen dataclass
# ---------------------------------------------------------------------------


def test_soc3_report_is_frozen():
    gen = _make_gen()
    report = gen.generate(**_ALL_PASS)
    with pytest.raises((FrozenInstanceError, AttributeError)):
        report.overall_opinion = "adverse"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# ISO 8601 timestamp
# ---------------------------------------------------------------------------


def test_generated_at_iso8601_utc():
    gen = _make_gen()
    report = gen.generate(**_ALL_PASS)
    assert _ISO8601_RE.match(report.generated_at), (
        f"generated_at '{report.generated_at}' does not match ISO 8601 UTC"
    )


# ---------------------------------------------------------------------------
# report_id
# ---------------------------------------------------------------------------


def test_report_id_is_hex_string():
    gen = _make_gen()
    report = gen.generate(**_ALL_PASS)
    assert isinstance(report.report_id, str)
    assert len(report.report_id) == 32
    int(report.report_id, 16)  # raises ValueError if not hex


def test_report_ids_are_unique():
    gen = _make_gen()
    r1 = gen.generate(**_ALL_PASS)
    r2 = gen.generate(**_ALL_PASS)
    assert r1.report_id != r2.report_id


# ---------------------------------------------------------------------------
# tsc_results structure
# ---------------------------------------------------------------------------


def test_tsc_results_has_all_five_keys():
    gen = _make_gen()
    report = gen.generate(**_ALL_PASS)
    expected = {
        "security_cc",
        "availability_a1",
        "confidentiality_cc",
        "processing_integrity_pi1",
        "privacy_p1_p8",
    }
    assert set(report.tsc_results.keys()) == expected


def test_tsc_results_values_are_compliance_results():
    gen = _make_gen()
    report = gen.generate(**_ALL_PASS)
    for v in report.tsc_results.values():
        assert isinstance(v, ComplianceResult)


# ---------------------------------------------------------------------------
# Input type acceptance
# ---------------------------------------------------------------------------


def test_bool_inputs():
    gen = _make_gen()
    report = gen.generate(
        security_cc=True,
        availability_a1=True,
        confidentiality_cc=True,
        processing_integrity_pi1=True,
        privacy_p1_p8=True,
    )
    assert report.overall_opinion == "unqualified"


def test_compliance_result_inputs():
    gen = _make_gen()
    report = gen.generate(
        security_cc=ComplianceResult(compliant=True),
        availability_a1=ComplianceResult(compliant=True),
        confidentiality_cc=ComplianceResult(compliant=False, reason="gap"),
        processing_integrity_pi1=ComplianceResult(compliant=True),
        privacy_p1_p8=ComplianceResult(compliant=True),
    )
    assert report.overall_opinion == "qualified"
    assert report.tsc_results["confidentiality_cc"].reason == "gap"


def test_mixed_inputs():
    gen = _make_gen()
    report = gen.generate(
        security_cc=True,
        availability_a1=ComplianceResult(compliant=False, reason="a1 gap"),
        confidentiality_cc=True,
        processing_integrity_pi1=True,
        privacy_p1_p8=True,
    )
    assert report.overall_opinion == "qualified"


# ---------------------------------------------------------------------------
# public_summary content
# ---------------------------------------------------------------------------


def test_unqualified_summary_mentions_all_criteria():
    gen = _make_gen()
    report = gen.generate(**_ALL_PASS)
    assert "unqualified" in report.public_summary
    assert "Security" in report.public_summary


def test_qualified_summary_mentions_failing_category():
    gen = _make_gen()
    report = gen.generate(
        security_cc=False,
        availability_a1=True,
        confidentiality_cc=True,
        processing_integrity_pi1=True,
        privacy_p1_p8=True,
    )
    assert "qualified" in report.public_summary
    assert "security_cc" in report.public_summary


def test_adverse_summary_mentions_adverse():
    gen = _make_gen()
    report = gen.generate(
        security_cc=False,
        availability_a1=False,
        confidentiality_cc=False,
        processing_integrity_pi1=True,
        privacy_p1_p8=True,
    )
    assert "adverse" in report.public_summary


# ---------------------------------------------------------------------------
# ControlViolationWriter emission
# ---------------------------------------------------------------------------


def _make_writer():
    writer = MagicMock()
    writer.write = MagicMock()
    return writer


def test_no_emit_when_unqualified_with_writer():
    writer = _make_writer()
    gen = _make_gen(writer=writer)
    gen.generate(**_ALL_PASS)
    writer.write.assert_not_called()


def test_emit_when_qualified():
    writer = _make_writer()
    gen = _make_gen(writer=writer)
    gen.generate(
        security_cc=False,
        availability_a1=True,
        confidentiality_cc=True,
        processing_integrity_pi1=True,
        privacy_p1_p8=True,
    )
    writer.write.assert_called_once()
    kwargs = writer.write.call_args.kwargs
    assert kwargs["violation"].control_id == "SOC3-REPORT"
    assert "qualified" in kwargs["violation"].violation_type


def test_emit_when_adverse():
    writer = _make_writer()
    gen = _make_gen(writer=writer)
    gen.generate(
        security_cc=False,
        availability_a1=False,
        confidentiality_cc=False,
        processing_integrity_pi1=True,
        privacy_p1_p8=True,
    )
    writer.write.assert_called_once()
    kwargs = writer.write.call_args.kwargs
    assert "adverse" in kwargs["violation"].violation_type


def test_no_emit_when_writer_is_none_qualified():
    # Should not raise; just skips emission
    gen = _make_gen(writer=None)
    report = gen.generate(
        security_cc=False,
        availability_a1=True,
        confidentiality_cc=True,
        processing_integrity_pi1=True,
        privacy_p1_p8=True,
    )
    assert report.overall_opinion == "qualified"
