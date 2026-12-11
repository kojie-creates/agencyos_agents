"""Tests for WQ-UNI-511 programme fund."""

from __future__ import annotations

import pytest

from src.protocols.runtime.billing.fund import ProgrammeFund


class TestProgrammeFund:
    """Fund accrual, disbursement, balance tracking."""

    def test_empty_balance(self):
        fund = ProgrammeFund()
        assert fund.balance == 0.0
        assert fund.total_accrued == 0.0
        assert fund.total_disbursed == 0.0

    def test_accrue_increases_balance(self):
        fund = ProgrammeFund()
        fund.accrue("e1", 1000.0, partner_id="p1")
        assert fund.balance == 1000.0
        assert fund.total_accrued == 1000.0

    def test_disburse_decreases_balance(self):
        fund = ProgrammeFund()
        fund.accrue("e1", 1000.0)
        fund.disburse("d1", 400.0, source="bonus")
        assert fund.balance == 600.0
        assert fund.total_disbursed == 400.0

    def test_disburse_exceeding_balance_raises(self):
        fund = ProgrammeFund()
        fund.accrue("e1", 100.0)
        with pytest.raises(ValueError, match="exceeds fund balance"):
            fund.disburse("d1", 200.0, source="bonus")

    def test_disburse_above_threshold_requires_approval(self):
        fund = ProgrammeFund(disbursement_threshold=500.0)
        fund.accrue("e1", 10000.0)
        with pytest.raises(ValueError, match="cmo approval required"):
            fund.disburse("d1", 600.0, source="bonus")

    def test_disburse_above_threshold_with_approval(self):
        fund = ProgrammeFund(disbursement_threshold=500.0)
        fund.accrue("e1", 10000.0)
        entry = fund.disburse("d1", 600.0, source="bonus", approved_by="cmo@org")
        assert entry.approved_by == "cmo@org"
        assert fund.balance == 9400.0

    def test_disburse_below_threshold_no_approval(self):
        fund = ProgrammeFund(disbursement_threshold=500.0)
        fund.accrue("e1", 10000.0)
        fund.disburse("d1", 300.0, source="dispute")
        assert fund.balance == 9700.0

    def test_partner_contribution(self):
        fund = ProgrammeFund()
        fund.accrue("e1", 1000.0, partner_id="p1")
        fund.accrue("e2", 500.0, partner_id="p1")
        fund.accrue("e3", 200.0, partner_id="p2")
        assert fund.partner_contribution("p1") == 1500.0
        assert fund.partner_contribution("p2") == 200.0

    def test_ledger_order(self):
        fund = ProgrammeFund()
        fund.accrue("e1", 100.0)
        fund.disburse("d1", 50.0, source="bonus")
        fund.accrue("e2", 200.0)
        assert len(fund.ledger) == 3
        assert fund.ledger[0].entry_type == "accrual"
        assert fund.ledger[1].entry_type == "disbursement"
        assert fund.ledger[2].entry_type == "accrual"
