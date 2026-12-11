# coding: utf-8
"""
WQ-UNI-410 — Tests for LGPD Article 33 Cross-Border Transfer Engine.

Tests verify:
  1. Violation emits when legal_basis is not in (adequate, sccs, bcrs, consent)
  2. Compliant path (valid legal basis) does NOT emit violation
  3. None writer does not crash
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.lgpd.article_33_cross_border import (
    CrossBorderTransferEngine,
    CrossBorderTransferRequest,
    CrossBorderTransferRecord,
    CrossBorderTransferError,
    VALID_LEGAL_BASES,
)


class MockControlWriter:
    """Minimal mock matching ControlViolationWriter interface."""

    def __init__(self):
        self.written = []

    def write(self, violation, trace_id, turn_number, sequence):
        self.written.append({
            "violation": violation,
            "trace_id": trace_id,
            "turn_number": turn_number,
            "sequence": sequence,
        })


class TestCrossBorderTransferEngine(unittest.TestCase):
    """Tests for CrossBorderTransferEngine."""

    def test_violation_emits_when_legal_basis_invalid(self):
        """When legal_basis is not permitted, a control violation must be emitted."""
        writer = MockControlWriter()
        engine = CrossBorderTransferEngine(control_writer=writer)

        record = engine.validate_transfer(
            transfer_id="xfer-001",
            destination_jurisdiction="US",
            legal_basis="legitimate_interest",  # Not in VALID_LEGAL_BASES
            data_subject_id="ds-001",
            data_categories=("financial",),
            transfer_volume=100,
            trace_id="trace-001",
        )

        # Violation path
        self.assertFalse(record.valid_basis)
        self.assertTrue(record.violation_emitted)

        # Violation was written
        self.assertEqual(len(writer.written), 1)
        cv_record = writer.written[0]["violation"]
        self.assertEqual(cv_record.control_id, "UCL-020")
        self.assertEqual(cv_record.rule_id, "lgpd-art33-no-legal-basis")
        self.assertEqual(cv_record.violation_type, "lgpd_art33_cross_border_violation")

    def test_violation_emits_for_empty_legal_basis(self):
        """When legal_basis is empty string, a control violation must be emitted."""
        writer = MockControlWriter()
        engine = CrossBorderTransferEngine(control_writer=writer)

        record = engine.validate_transfer(
            transfer_id="xfer-002",
            destination_jurisdiction="RU",
            legal_basis="",
            data_subject_id="ds-002",
            data_categories=("health",),
            transfer_volume=50,
            trace_id="trace-002",
        )

        self.assertFalse(record.valid_basis)
        self.assertTrue(record.violation_emitted)
        self.assertEqual(len(writer.written), 1)

    def test_compliant_path_adequate_does_not_emit_violation(self):
        """When legal_basis='adequate', no control violation is emitted."""
        writer = MockControlWriter()
        engine = CrossBorderTransferEngine(control_writer=writer)

        record = engine.validate_transfer(
            transfer_id="xfer-003",
            destination_jurisdiction="PT",
            legal_basis="adequate",
            data_subject_id="ds-003",
            data_categories=("financial",),
            transfer_volume=200,
            trace_id="trace-003",
        )

        self.assertTrue(record.valid_basis)
        self.assertFalse(record.violation_emitted)
        self.assertEqual(len(writer.written), 0)

    def test_compliant_path_sccs_does_not_emit_violation(self):
        """When legal_basis='sccs', no control violation is emitted."""
        writer = MockControlWriter()
        engine = CrossBorderTransferEngine(control_writer=writer)

        record = engine.validate_transfer(
            transfer_id="xfer-004",
            destination_jurisdiction="US",
            legal_basis="sccs",
            data_subject_id="ds-004",
            data_categories=("contact",),
            transfer_volume=75,
            trace_id="trace-004",
        )

        self.assertTrue(record.valid_basis)
        self.assertFalse(record.violation_emitted)
        self.assertEqual(len(writer.written), 0)

    def test_compliant_path_bcrs_does_not_emit_violation(self):
        """When legal_basis='bcrs', no control violation is emitted."""
        writer = MockControlWriter()
        engine = CrossBorderTransferEngine(control_writer=writer)

        record = engine.validate_transfer(
            transfer_id="xfer-005",
            destination_jurisdiction="DE",
            legal_basis="bcrs",
            data_subject_id="ds-005",
            data_categories=("employment",),
            transfer_volume=30,
            trace_id="trace-005",
        )

        self.assertTrue(record.valid_basis)
        self.assertFalse(record.violation_emitted)
        self.assertEqual(len(writer.written), 0)

    def test_compliant_path_consent_does_not_emit_violation(self):
        """When legal_basis='consent', no control violation is emitted."""
        writer = MockControlWriter()
        engine = CrossBorderTransferEngine(control_writer=writer)

        record = engine.validate_transfer(
            transfer_id="xfer-006",
            destination_jurisdiction="AR",
            legal_basis="consent",
            data_subject_id="ds-006",
            data_categories=("profile",),
            transfer_volume=10,
            trace_id="trace-006",
        )

        self.assertTrue(record.valid_basis)
        self.assertFalse(record.violation_emitted)
        self.assertEqual(len(writer.written), 0)

    def test_none_writer_does_not_crash_on_violation(self):
        """Engine must not raise when control_writer is None on violation path."""
        engine = CrossBorderTransferEngine(control_writer=None)

        # Violation path — must not crash
        record = engine.validate_transfer(
            transfer_id="xfer-007",
            destination_jurisdiction="CN",
            legal_basis="unknown_basis",
            data_subject_id="ds-007",
            data_categories=("location",),
            transfer_volume=500,
            trace_id="trace-007",
        )
        self.assertFalse(record.valid_basis)
        self.assertTrue(record.violation_emitted)

    def test_none_writer_does_not_crash_on_compliant(self):
        """Engine must not raise when control_writer is None on compliant path."""
        engine = CrossBorderTransferEngine(control_writer=None)

        # Compliant path — must not crash
        record = engine.validate_transfer(
            transfer_id="xfer-008",
            destination_jurisdiction="FR",
            legal_basis="adequate",
            data_subject_id="ds-008",
            data_categories=("financial",),
            transfer_volume=150,
            trace_id="trace-008",
        )
        self.assertTrue(record.valid_basis)
        self.assertFalse(record.violation_emitted)

    def test_record_fields(self):
        """Record must carry all required fields correctly."""
        writer = MockControlWriter()
        engine = CrossBorderTransferEngine(control_writer=writer)

        record = engine.validate_transfer(
            transfer_id="xfer-009",
            destination_jurisdiction="JP",
            legal_basis="sccs",
            data_subject_id="ds-009",
            data_categories=("purchase_history", "preferences"),
            transfer_volume=250,
            trace_id="trace-009",
        )

        self.assertEqual(record.transfer_id, "xfer-009")
        self.assertEqual(record.destination_jurisdiction, "JP")
        self.assertEqual(record.legal_basis, "sccs")
        self.assertTrue(record.valid_basis)
        self.assertFalse(record.violation_emitted)
        self.assertEqual(record.trace_id, "trace-009")
        self.assertIsNotNone(record.validated_at)

    def test_record_and_request_to_dict_serialization(self):
        """WQ-ATTEST-15: Record + Request to_dict() serialize their fields."""
        writer = MockControlWriter()
        engine = CrossBorderTransferEngine(control_writer=writer)
        record = engine.validate_transfer(
            transfer_id="xfer-dict", destination_jurisdiction="EU", legal_basis="sccs",
            data_subject_id="ds-dict", data_categories=("operational",),
            transfer_volume=10, trace_id="trace-dict",
        )
        rd = record.to_dict()
        self.assertEqual(rd["transfer_id"], "xfer-dict")
        self.assertEqual(rd["destination_jurisdiction"], "EU")
        req = CrossBorderTransferRequest(
            transfer_id="xfer-dict", origin_jurisdiction="BR", destination_jurisdiction="EU",
            legal_basis="sccs", data_subject_id="ds-dict", data_categories=("operational",),
            transfer_volume=10, trace_id="trace-dict",
            initiated_at="2026-06-15T00:00:00+00:00",
        )
        qd = req.to_dict()
        self.assertEqual(qd["transfer_id"], "xfer-dict")
        self.assertEqual(qd["origin_jurisdiction"], "BR")


if __name__ == "__main__":
    unittest.main()
