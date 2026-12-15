"""
WQ-UNI-511 — Programme fund ledger.

Accrues percentage of partner-originated revenue monthly.
Disbursements above threshold require cmo approval.
Model: billing credit line (not separate account).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class FundEntry:
    entry_id: str
    entry_type: str           # "accrual" | "disbursement"
    amount: float
    source: str               # partner_originated_revenue | bonus | co_marketing | dispute | escalation_coverage
    partner_id: str | None = None
    approved_by: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    description: str = ""


class ProgrammeFund:
    """Programme fund ledger — accrual, disbursement, balance."""

    def __init__(
        self,
        fund_percentage: float | None = None,
        disbursement_threshold: float | None = None,
    ):
        self._fund_percentage = fund_percentage       # None until Niti sign-off
        self._disbursement_threshold = disbursement_threshold  # None until Niti sign-off
        self._entries: list[FundEntry] = []

    @property
    def balance(self) -> float:
        """Net balance: total accruals minus total disbursements."""
        total = 0.0
        for e in self._entries:
            if e.entry_type == "accrual":
                total += e.amount
            elif e.entry_type == "disbursement":
                total -= e.amount
        return total

    @property
    def total_accrued(self) -> float:
        return sum(e.amount for e in self._entries if e.entry_type == "accrual")

    @property
    def total_disbursed(self) -> float:
        return sum(e.amount for e in self._entries if e.entry_type == "disbursement")

    def accrue(self, entry_id: str, amount: float, partner_id: str | None = None) -> FundEntry:
        """Record monthly accrual from partner-originated revenue."""
        entry = FundEntry(
            entry_id=entry_id,
            entry_type="accrual",
            amount=amount,
            source="partner_originated_revenue",
            partner_id=partner_id,
            description=f"Monthly accrual based on partner-originated revenue",
        )
        self._entries.append(entry)
        return entry

    def disburse(
        self,
        entry_id: str,
        amount: float,
        source: str,
        partner_id: str | None = None,
        approved_by: str | None = None,
        description: str = "",
    ) -> FundEntry:
        """Record a fund disbursement.

        Raises ValueError if amount exceeds balance.
        Raises ValueError if disbursement above threshold without approval.
        """
        if amount > self.balance:
            raise ValueError(
                f"Disbursement ${amount:.2f} exceeds fund balance ${self.balance:.2f}"
            )

        # Check approval threshold
        if (
            self._disbursement_threshold is not None
            and amount > self._disbursement_threshold
            and not approved_by
        ):
            raise ValueError(
                f"Disbursement ${amount:.2f} exceeds approval threshold "
                f"${self._disbursement_threshold:.2f} — cmo approval required"
            )

        entry = FundEntry(
            entry_id=entry_id,
            entry_type="disbursement",
            amount=amount,
            source=source,
            partner_id=partner_id,
            approved_by=approved_by,
            description=description or f"Disbursement for {source}",
        )
        self._entries.append(entry)
        return entry

    def partner_contribution(self, partner_id: str) -> float:
        """Total partner-originated revenue accrued to fund."""
        return sum(
            e.amount for e in self._entries
            if e.entry_type == "accrual" and e.partner_id == partner_id
        )

    @property
    def ledger(self) -> list[FundEntry]:
        """Return all entries in insertion order."""
        return list(self._entries)
