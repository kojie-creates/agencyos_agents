"""
Tests for MismatchDetector — WQ-UNI-008
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.multi_framework.mismatch_detector import MismatchDetector
from src.protocols.runtime.compliance.multi_framework.framework_bridge import NormalizedControl


def _make_control(
    framework: str,
    required_state: str,
    control_id: str = "UCL-001",
    status: str = "ok",
    valid_from: str = "2020-01-01T00:00:00+00:00",
    valid_until: str = "2099-12-31T00:00:00+00:00",
) -> NormalizedControl:
    return NormalizedControl(
        control_id=control_id,
        framework=framework,
        required_state=required_state,
        raw_state=required_state,
        valid_from=valid_from,
        valid_until=valid_until,
        status=status,
    )


class TestSameControlIdenticalNoMismatch:
    """test_same_control_identical_no_mismatch"""

    def test_same_control_identical_no_mismatch(self):
        """
        When two frameworks have identical required_state for the same control,
        no mismatch should be detected.
        """
        controls = {
            "ucl": _make_control("ucl", "compliant"),
            "iso27001": _make_control("iso27001", "compliant"),
        }
        detector = MismatchDetector()
        mismatches = detector.detect("UCL-001", controls)

        assert mismatches == []

    def test_three_frameworks_identical_no_mismatch(self):
        """Three frameworks identical → zero mismatches."""
        controls = {
            "ucl": _make_control("ucl", "compliant"),
            "iso27001": _make_control("iso27001", "compliant"),
            "soc2": _make_control("soc2", "compliant"),
        }
        detector = MismatchDetector()
        mismatches = detector.detect("UCL-001", controls)

        assert mismatches == []


class TestSameControlDivergentEmitsMismatch:
    """test_same_control_divergent_emits_mismatch"""

    def test_same_control_divergent_emits_mismatch(self):
        """
        When two frameworks disagree on required_state for the same control,
        a MismatchResult must be emitted.
        """
        controls = {
            "ucl": _make_control("ucl", "compliant"),
            "iso27001": _make_control("iso27001", "non_compliant"),
        }
        detector = MismatchDetector()
        mismatches = detector.detect("UCL-001", controls)

        assert len(mismatches) == 1
        m = mismatches[0]
        assert m.control_id == "UCL-001"
        assert m.source_framework in ("ucl", "iso27001")
        assert m.target_framework in ("ucl", "iso27001")
        assert m.source_framework != m.target_framework
        assert m.source_state != m.target_state

    def test_three_frameworks_two_divergent_emits_mismatches(self):
        """
        When one framework diverges from two others, multiple mismatches are emitted.
        """
        controls = {
            "ucl": _make_control("ucl", "compliant"),
            "iso27001": _make_control("iso27001", "non_compliant"),
            "soc2": _make_control("soc2", "compliant"),
        }
        detector = MismatchDetector()
        mismatches = detector.detect("UCL-001", controls)

        # iso27001 diverges from ucl and soc2: 2 mismatches.
        assert len(mismatches) == 2

    def test_mismatch_description_is_populated(self):
        """Each MismatchResult must have a non-empty description."""
        controls = {
            "ucl": _make_control("ucl", "compliant"),
            "iso27001": _make_control("iso27001", "non_compliant"),
        }
        detector = MismatchDetector()
        mismatches = detector.detect("UCL-001", controls)

        assert len(mismatches) == 1
        assert mismatches[0].description != ""
        assert "UCL-001" in mismatches[0].description


class TestUnverifiableFrameworkSkipped:
    """test_unverifiable_framework_skipped"""

    def test_unverifiable_framework_skipped(self):
        """
        A framework with status='unverifiable' must be skipped in comparisons.
        It should not be counted as a mismatch source or target.
        """
        controls = {
            "ucl": _make_control("ucl", "compliant"),
            "iso27001": _make_control("iso27001", "unverifiable", status="unverifiable"),
            "soc2": _make_control("soc2", "compliant"),
        }
        detector = MismatchDetector()
        mismatches = detector.detect("UCL-001", controls)

        # iso27001 is unverifiable and must be skipped.
        # ucl and soc2 both agree → no mismatch.
        assert mismatches == []

    def test_unverifiable_none_entry_skipped(self):
        """
        A None entry in the controls dict must be skipped without error.
        """
        controls = {
            "ucl": _make_control("ucl", "compliant"),
            "iso27001": None,
            "soc2": _make_control("soc2", "compliant"),
        }
        detector = MismatchDetector()
        mismatches = detector.detect("UCL-001", controls)

        assert mismatches == []

    def test_unverifiable_framework_not_introduced_as_mismatch(self):
        """
        An unverifiable framework must not introduce a phantom mismatch
        with a verifiable framework.
        """
        controls = {
            "ucl": _make_control("ucl", "non_compliant"),
            "iso27001": _make_control("iso27001", "unverifiable", status="unverifiable"),
        }
        detector = MismatchDetector()
        mismatches = detector.detect("UCL-001", controls)

        # Only one verifiable framework — nothing to compare against.
        assert mismatches == []
