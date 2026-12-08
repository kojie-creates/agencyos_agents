"""
WQ-UNI-2958 — eIDAS 2.0 Art 34 long-term archival re-stamp policy.

Pure, no-I/O, no-scheduler policy module. Given the latest-generation cert
expiry, "now", and a warn window, decides whether a ReStampDueEvent should
fire. Callers (operators, PRISM, dashboards) do the actual invocation.

Design constraints (architect sign-off, WQ-UNI-2958 fences):
  - No auto-enforcement. Alerts only.
  - No scheduler, no background worker, no queue here.
  - Pure: injected clock + warn_window_days -> bool.
  - Testable with a frozen clock.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Optional, Sequence

from .signature_schema import (
    ReStampDueEvent,
    ReStampRecord,
    SignatureRecord,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse_iso(ts: str) -> datetime:
    """Parse an ISO8601 timestamp; treat naive as UTC."""
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


@dataclass
class ReStampPolicy:
    """
    Pure decision policy for Art 34 re-stamp cadence.

    ``warn_window_days``: emit ReStampDueEvent when the latest-generation
        TSA cert will expire within this many days.
    ``clock``: injected ``() -> datetime`` for frozen-clock tests.
    """

    warn_window_days: int = 90
    clock: Callable[[], datetime] = _utcnow

    def needs_restamp(
        self,
        record: SignatureRecord,
        chain: Sequence[ReStampRecord],
        tsa_cert_expiry: Optional[str],
    ) -> bool:
        """
        True iff the latest generation's TSA cert expires within the warn
        window (or is already expired). False when ``tsa_cert_expiry`` is
        unknown (None) — absence of data is not a trigger.
        """
        if tsa_cert_expiry is None:
            return False
        expiry = _parse_iso(tsa_cert_expiry)
        now = self.clock()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        delta_days = (expiry - now).total_seconds() / 86400.0
        return delta_days <= self.warn_window_days

    def event_for(
        self,
        record: SignatureRecord,
        chain: Sequence[ReStampRecord],
        tsa_cert_expiry: Optional[str],
    ) -> Optional[ReStampDueEvent]:
        """
        Build a ReStampDueEvent when ``needs_restamp`` is True, else None.
        Derives ``current_generation`` + ``current_authority_id`` from the
        tail of the chain (or the original SignatureRecord if chain is empty).
        """
        if not self.needs_restamp(record, chain, tsa_cert_expiry):
            return None
        assert tsa_cert_expiry is not None  # needs_restamp returned True

        if chain:
            tail = chain[-1]
            current_generation = tail.generation
            current_authority_id = tail.authority_id
        else:
            current_generation = 0
            current_authority_id = record.timestamp_authority or ""

        expiry = _parse_iso(tsa_cert_expiry)
        now = self.clock()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        days_until_expiry = int((expiry - now).total_seconds() // 86400)

        return ReStampDueEvent(
            signature_id=record.signature_id,
            current_generation=current_generation,
            current_authority_id=current_authority_id,
            current_cert_expires_at=tsa_cert_expiry,
            days_until_expiry=days_until_expiry,
            detected_at=now.isoformat(),
        )
