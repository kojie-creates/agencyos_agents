"""
ControlViolationWriter wiring tests for NIS2 Supply Chain Engine — WQ-UNI-428.

Tests:
  - test_violation_path: incomplete supply chain -> writer.write() called
  - test_compliant_path: complete supply chain -> writer.write() not called
  - test_none_writer: writer=None -> no crash
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.nis2.supply_chain.engine import (
    NIS2SupplyChainEngine,
    SupplyChainElement,
)


class TestNIS2SupplyChainControlViolationWriter:
    """WQ-UNI-428: NIS2SupplyChainEngine control_violation_writer wiring."""

    def _complete_assessments(self) -> dict:
        """Return a fully compliant supplier assessment dict."""
        return {
            SupplyChainElement.SUPPLIER_RISK_ASSESSMENT: True,
            SupplyChainElement.CONTRACTUAL_SECURITY_REQUIREMENTS: True,
            SupplyChainElement.INCIDENT_NOTIFICATION: True,
            SupplyChainElement.AUDIT_RIGHTS: True,
            SupplyChainElement.SUBCONTRACTOR_APPROVAL: True,
        }

    def _incomplete_assessments(self) -> dict:
        """Return a non-compliant assessment dict (missing audit rights)."""
        return {
            SupplyChainElement.SUPPLIER_RISK_ASSESSMENT: True,
            SupplyChainElement.CONTRACTUAL_SECURITY_REQUIREMENTS: True,
            SupplyChainElement.INCIDENT_NOTIFICATION: True,
            SupplyChainElement.AUDIT_RIGHTS: False,
            SupplyChainElement.SUBCONTRACTOR_APPROVAL: True,
        }

    # ---- Violation path ----

    def test_violation_path(self):
        """Incomplete supply chain -> writer.write() is called."""
        mock_writer = MagicMock()
        engine = NIS2SupplyChainEngine(control_writer=mock_writer)

        report = engine.generate_report(
            system_id="sys-001",
            supplier_assessments=self._incomplete_assessments(),
        )

        assert report.complete is False
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args[1]
        violation = call_kwargs["violation"]
        assert violation.control_id == "UCL-038"
        assert violation.violation_type == "nis2_supply_chain_violation"
        assert violation.actor_id == "sys-001"
        assert violation.rule_id == "nis2-supply-chain-gap"
        assert violation.blocked is False

    # ---- Compliant path ----

    def test_compliant_path(self):
        """Complete supply chain -> writer.write() is not called."""
        mock_writer = MagicMock()
        engine = NIS2SupplyChainEngine(control_writer=mock_writer)

        report = engine.generate_report(
            system_id="sys-002",
            supplier_assessments=self._complete_assessments(),
        )

        assert report.complete is True
        mock_writer.write.assert_not_called()

    # ---- None writer ----

    def test_none_writer(self):
        """writer=None -> no crash."""
        engine = NIS2SupplyChainEngine(control_writer=None)

        # Should not raise
        report = engine.generate_report(
            system_id="sys-003",
            supplier_assessments=self._incomplete_assessments(),
        )

        assert report.complete is False