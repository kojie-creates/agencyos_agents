"""
WQ-UNI-511 — Attribution tracker.

First-touch, per-engagement attribution with 90-day window.
Partner-of-record is first certified partner to register engagement.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from src.protocols.runtime.billing.partner import AttributionRecord, Partner, PartnerRepository

ATTRIBUTION_WINDOW_DAYS = 90


class AttributionError(RuntimeError):
    """Raised when attribution cannot be registered."""


class AttributionTracker:
    """Manages partner-of-record attribution with window expiry."""

    def __init__(self, repo: PartnerRepository, window_days: int = ATTRIBUTION_WINDOW_DAYS):
        self._repo = repo
        self._window_days = window_days

    def register(
        self,
        attribution_id: str,
        partner_id: str,
        engagement_id: str,
        customer_id: str,
    ) -> AttributionRecord:
        """Register first-touch attribution.

        Returns the new AttributionRecord.
        Raises AttributionError if partner not certified or engagement already attributed.
        """
        partner = self._repo.get_partner(partner_id)
        if partner is None:
            raise AttributionError(f"Partner {partner_id} not found")
        if partner.certification_status != "active":
            raise AttributionError(
                f"Partner {partner_id} not certified (status={partner.certification_status})"
            )

        existing = self._repo.get_attributions_by_engagement(engagement_id)
        active = [a for a in existing if a.status == "active"]
        if active:
            raise AttributionError(
                f"Engagement {engagement_id} already attributed to partner {active[0].partner_id}"
            )

        now = datetime.now(timezone.utc)
        record = AttributionRecord(
            attribution_id=attribution_id,
            partner_id=partner_id,
            engagement_id=engagement_id,
            customer_id=customer_id,
            attribution_date=now,
            window_expiry=now + timedelta(days=self._window_days),
            status="active",
        )
        self._repo.add_attribution(record)
        return record

    def get_partner_of_record(self, engagement_id: str) -> AttributionRecord | None:
        """Return active PoR for engagement, or None."""
        records = self._repo.get_attributions_by_engagement(engagement_id)
        for r in records:
            if r.status == "active":
                return r
        return None

    def expire_window(self, attribution_id: str) -> bool:
        """Mark attribution as expired past window."""
        record = self._repo.get_attribution(attribution_id)
        if record is None:
            return False
        if record.status != "active":
            return False
        self._repo.update_attribution(attribution_id, status="expired")
        return True

    def convert(self, attribution_id: str) -> bool:
        """Mark attribution as converted (engagement closed)."""
        now = datetime.now(timezone.utc)
        self._repo.update_attribution(attribution_id, status="converted", converted_at=now)
        return True

    def expire_all(self) -> list[str]:
        """Expire all active attributions past their window. Return expired IDs."""
        expired: list[str] = []
        for partner in self._repo.list_partners():
            for attr in self._repo.get_attributions_by_partner(partner.partner_id):
                if attr.status == "active" and attr.window_expiry:
                    if datetime.now(timezone.utc) >= attr.window_expiry:
                        self._repo.update_attribution(attr.attribution_id, status="expired")
                        expired.append(attr.attribution_id)
        return expired
