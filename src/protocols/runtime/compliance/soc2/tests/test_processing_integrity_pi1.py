"""
Tests for SOC 2/3 Processing Integrity PI1 Engine — WQ-UNI-2969.

Coverage targets:
  - Every criterion (PI1.1–PI1.5): compliant path + each violation branch
  - Emission with and without ControlViolationWriter
  - Aggregate evaluate_all: all-pass, single-fail per criterion, multiple failures
  - ProcessingIntegrityReport frozen dataclass enforcement
  - ISO8601 UTC timestamps on emitted records and reports
"""

from __future__ import annotations

import re
import unittest
from dataclasses import FrozenInstanceError
from unittest.mock import MagicMock, call, patch

from src.protocols.runtime.compliance.soc2.processing_integrity_pi1 import (
    ComplianceResult,
    ProcessingIntegrityReport,
    SOC2ProcessingIntegrityEngine,
)

# ISO8601 UTC pattern (datetime.isoformat() with timezone produces +00:00 suffix)
_ISO8601_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?\+00:00")

SYSTEM_ID = "test-system"


def _make_writer():
    """Return a MagicMock writer with a .write method."""
    writer = MagicMock()
    writer.write = MagicMock()
    return writer


class TestComplianceResult(unittest.TestCase):
    def test_compliant_default_reason(self):
        r = ComplianceResult(compliant=True)
        self.assertTrue(r.compliant)
        self.assertEqual(r.reason, "")

    def test_non_compliant_with_reason(self):
        r = ComplianceResult(compliant=False, reason="some reason")
        self.assertFalse(r.compliant)
        self.assertEqual(r.reason, "some reason")


class TestProcessingIntegrityReportFrozen(unittest.TestCase):
    def _make_report(self):
        engine = SOC2ProcessingIntegrityEngine()
        return engine.evaluate_all(SYSTEM_ID)

    def test_report_is_frozen(self):
        report = self._make_report()
        with self.assertRaises((FrozenInstanceError, TypeError, AttributeError)):
            report.overall_compliant = False

    def test_report_has_iso8601_timestamp(self):
        report = self._make_report()
        self.assertRegex(report.evaluated_at, _ISO8601_UTC)

    def test_report_system_id(self):
        report = self._make_report()
        self.assertEqual(report.system_id, SYSTEM_ID)


class TestPI1_1(unittest.TestCase):
    def setUp(self):
        self.engine = SOC2ProcessingIntegrityEngine()

    def test_all_true_compliant(self):
        result = self.engine.evaluate_pi1_1(True, True, True, SYSTEM_ID)
        self.assertTrue(result.compliant)
        self.assertEqual(result.reason, "")

    def test_incomplete_violation(self):
        result = self.engine.evaluate_pi1_1(False, True, True, SYSTEM_ID)
        self.assertFalse(result.compliant)
        self.assertIn("complete", result.reason)

    def test_inaccurate_violation(self):
        result = self.engine.evaluate_pi1_1(True, False, True, SYSTEM_ID)
        self.assertFalse(result.compliant)
        self.assertIn("accurate", result.reason)

    def test_untimely_violation(self):
        result = self.engine.evaluate_pi1_1(True, True, False, SYSTEM_ID)
        self.assertFalse(result.compliant)
        self.assertIn("timely", result.reason)

    def test_emits_on_incomplete(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_1(False, True, True, SYSTEM_ID)
        writer.write.assert_called_once()

    def test_emits_on_inaccurate(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_1(True, False, True, SYSTEM_ID)
        writer.write.assert_called_once()

    def test_emits_on_untimely(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_1(True, True, False, SYSTEM_ID)
        writer.write.assert_called_once()

    def test_no_emit_on_compliant(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_1(True, True, True, SYSTEM_ID)
        writer.write.assert_not_called()

    def test_no_writer_no_error_on_violation(self):
        engine = SOC2ProcessingIntegrityEngine()
        result = engine.evaluate_pi1_1(False, False, False, SYSTEM_ID)
        self.assertFalse(result.compliant)


class TestPI1_2(unittest.TestCase):
    def setUp(self):
        self.engine = SOC2ProcessingIntegrityEngine()

    def test_all_true_compliant(self):
        result = self.engine.evaluate_pi1_2(True, True, True, SYSTEM_ID)
        self.assertTrue(result.compliant)

    def test_incomplete_processing_violation(self):
        result = self.engine.evaluate_pi1_2(False, True, True, SYSTEM_ID)
        self.assertFalse(result.compliant)
        self.assertIn("complete", result.reason)

    def test_inaccurate_processing_violation(self):
        result = self.engine.evaluate_pi1_2(True, False, True, SYSTEM_ID)
        self.assertFalse(result.compliant)
        self.assertIn("accurate", result.reason)

    def test_unauthorized_violation(self):
        result = self.engine.evaluate_pi1_2(True, True, False, SYSTEM_ID)
        self.assertFalse(result.compliant)
        self.assertIn("authorized", result.reason)

    def test_emits_on_incomplete(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_2(False, True, True, SYSTEM_ID)
        writer.write.assert_called_once()

    def test_emits_on_inaccurate(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_2(True, False, True, SYSTEM_ID)
        writer.write.assert_called_once()

    def test_emits_on_unauthorized(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_2(True, True, False, SYSTEM_ID)
        writer.write.assert_called_once()

    def test_no_emit_on_compliant(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_2(True, True, True, SYSTEM_ID)
        writer.write.assert_not_called()


class TestPI1_3(unittest.TestCase):
    def setUp(self):
        self.engine = SOC2ProcessingIntegrityEngine()

    def test_all_true_compliant(self):
        result = self.engine.evaluate_pi1_3(True, True, True, SYSTEM_ID)
        self.assertTrue(result.compliant)

    def test_incomplete_output_violation(self):
        result = self.engine.evaluate_pi1_3(False, True, True, SYSTEM_ID)
        self.assertFalse(result.compliant)
        self.assertIn("complete", result.reason)

    def test_inaccurate_output_violation(self):
        result = self.engine.evaluate_pi1_3(True, False, True, SYSTEM_ID)
        self.assertFalse(result.compliant)
        self.assertIn("accurate", result.reason)

    def test_unauthorized_recipients_violation(self):
        result = self.engine.evaluate_pi1_3(True, True, False, SYSTEM_ID)
        self.assertFalse(result.compliant)
        self.assertIn("authorized", result.reason)

    def test_emits_on_incomplete(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_3(False, True, True, SYSTEM_ID)
        writer.write.assert_called_once()

    def test_emits_on_inaccurate(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_3(True, False, True, SYSTEM_ID)
        writer.write.assert_called_once()

    def test_emits_on_unauthorized_recipients(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_3(True, True, False, SYSTEM_ID)
        writer.write.assert_called_once()

    def test_no_emit_on_compliant(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_3(True, True, True, SYSTEM_ID)
        writer.write.assert_not_called()


class TestPI1_4(unittest.TestCase):
    def setUp(self):
        self.engine = SOC2ProcessingIntegrityEngine()

    def test_all_true_compliant(self):
        result = self.engine.evaluate_pi1_4(True, True, SYSTEM_ID)
        self.assertTrue(result.compliant)

    def test_errors_not_identified_violation(self):
        result = self.engine.evaluate_pi1_4(False, True, SYSTEM_ID)
        self.assertFalse(result.compliant)
        self.assertIn("identified", result.reason)

    def test_errors_not_corrected_violation(self):
        result = self.engine.evaluate_pi1_4(True, False, SYSTEM_ID)
        self.assertFalse(result.compliant)
        self.assertIn("corrected", result.reason)

    def test_emits_on_not_identified(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_4(False, True, SYSTEM_ID)
        writer.write.assert_called_once()

    def test_emits_on_not_corrected(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_4(True, False, SYSTEM_ID)
        writer.write.assert_called_once()

    def test_no_emit_on_compliant(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_4(True, True, SYSTEM_ID)
        writer.write.assert_not_called()


class TestPI1_5(unittest.TestCase):
    def setUp(self):
        self.engine = SOC2ProcessingIntegrityEngine()

    def test_both_true_compliant(self):
        result = self.engine.evaluate_pi1_5(True, True, SYSTEM_ID)
        self.assertTrue(result.compliant)

    def test_prevented_only_compliant(self):
        result = self.engine.evaluate_pi1_5(True, False, SYSTEM_ID)
        self.assertTrue(result.compliant)

    def test_detected_only_compliant(self):
        result = self.engine.evaluate_pi1_5(False, True, SYSTEM_ID)
        self.assertTrue(result.compliant)

    def test_neither_violation(self):
        result = self.engine.evaluate_pi1_5(False, False, SYSTEM_ID)
        self.assertFalse(result.compliant)
        self.assertIn("prevented", result.reason)

    def test_emits_on_neither(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_5(False, False, SYSTEM_ID)
        writer.write.assert_called_once()

    def test_no_emit_when_prevented(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_5(True, False, SYSTEM_ID)
        writer.write.assert_not_called()

    def test_no_emit_when_detected(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_pi1_5(False, True, SYSTEM_ID)
        writer.write.assert_not_called()


class TestEvaluateAll(unittest.TestCase):
    def test_all_defaults_pass(self):
        engine = SOC2ProcessingIntegrityEngine()
        report = engine.evaluate_all(SYSTEM_ID)
        self.assertTrue(report.overall_compliant)
        self.assertEqual(report.violations, [])
        self.assertEqual(set(report.criteria_results.keys()), {"PI1.1", "PI1.2", "PI1.3", "PI1.4", "PI1.5"})

    def test_pi1_1_fail_propagates(self):
        engine = SOC2ProcessingIntegrityEngine()
        report = engine.evaluate_all(SYSTEM_ID, input_complete=False)
        self.assertFalse(report.overall_compliant)
        self.assertIn("PI1.1", report.violations)

    def test_pi1_2_fail_propagates(self):
        engine = SOC2ProcessingIntegrityEngine()
        report = engine.evaluate_all(SYSTEM_ID, authorized=False)
        self.assertFalse(report.overall_compliant)
        self.assertIn("PI1.2", report.violations)

    def test_pi1_3_fail_propagates(self):
        engine = SOC2ProcessingIntegrityEngine()
        report = engine.evaluate_all(SYSTEM_ID, output_accurate=False)
        self.assertFalse(report.overall_compliant)
        self.assertIn("PI1.3", report.violations)

    def test_pi1_4_fail_propagates(self):
        engine = SOC2ProcessingIntegrityEngine()
        report = engine.evaluate_all(SYSTEM_ID, errors_corrected=False)
        self.assertFalse(report.overall_compliant)
        self.assertIn("PI1.4", report.violations)

    def test_pi1_5_fail_propagates(self):
        engine = SOC2ProcessingIntegrityEngine()
        report = engine.evaluate_all(
            SYSTEM_ID,
            unauthorized_changes_prevented=False,
            unauthorized_changes_detected=False,
        )
        self.assertFalse(report.overall_compliant)
        self.assertIn("PI1.5", report.violations)

    def test_multiple_failures(self):
        engine = SOC2ProcessingIntegrityEngine()
        report = engine.evaluate_all(
            SYSTEM_ID,
            input_complete=False,
            errors_corrected=False,
        )
        self.assertFalse(report.overall_compliant)
        self.assertIn("PI1.1", report.violations)
        self.assertIn("PI1.4", report.violations)
        self.assertEqual(len(report.violations), 2)

    def test_all_failures(self):
        engine = SOC2ProcessingIntegrityEngine()
        report = engine.evaluate_all(
            SYSTEM_ID,
            input_complete=False,
            processing_complete=False,
            output_complete=False,
            errors_identified=False,
            unauthorized_changes_prevented=False,
            unauthorized_changes_detected=False,
        )
        self.assertFalse(report.overall_compliant)
        self.assertEqual(len(report.violations), 5)

    def test_evaluate_all_with_writer_emits_on_failure(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_all(SYSTEM_ID, input_complete=False, errors_corrected=False)
        self.assertEqual(writer.write.call_count, 2)

    def test_evaluate_all_with_writer_no_emit_on_all_pass(self):
        writer = _make_writer()
        engine = SOC2ProcessingIntegrityEngine(control_writer=writer)
        engine.evaluate_all(SYSTEM_ID)
        writer.write.assert_not_called()

    def test_report_timestamp_is_iso8601_utc(self):
        engine = SOC2ProcessingIntegrityEngine()
        report = engine.evaluate_all(SYSTEM_ID)
        self.assertRegex(report.evaluated_at, _ISO8601_UTC)

    def test_control_id(self):
        self.assertEqual(SOC2ProcessingIntegrityEngine.CONTROL_ID, "SOC2-PI1")


if __name__ == "__main__":
    unittest.main()
