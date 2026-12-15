"""
WQ-UNI-511 — Audit engine + QA failure tracking + revocation.

Quarterly random audit of ≥10% partner-originated engagements.
3 QA failures in rolling 12 months → 90-day holdback.
Revocation triggers: fraud, compliance failure, holdback failure, customer complaint.
24-month lockout period.
"""

from __future__ import annotations

import hashlib
import random
from datetime import datetime, timedelta, timezone
from typing import Any

from src.protocols.runtime.billing.partner import Partner, PartnerRepository

AUDIT_SAMPLE_FRACTION = 0.10
QA_FAILURE_THRESHOLD = 3
HOLDBACK_DAYS = 90
LOCKOUT_DAYS = 730  # 24 months


class AuditError(RuntimeError):
    """Raised on audit operations that violate business rules."""


class AuditEngine:
    """Quarterly audit sampling, QA failure tracking, holdback, revocation."""

    def __init__(
        self,
        repo: PartnerRepository,
        seed: int | None = None,
    ):
        self._repo = repo
        self._seed = seed or random.randint(0, 2**31)
        self._audits: dict[str, dict[str, Any]] = {}       # audit_id → record
        self._qa_tracker: dict[str, dict[str, Any]] = {}   # partner_id → qa state
        self._lockouts: dict[str, datetime] = {}            # partner_id → lockout_until

    # ── Audit sampling ─────────────────────────────────────────────────

    def select_sample(
        self,
        engagement_ids: list[str],
        quarter: str,
        fraction: float = AUDIT_SAMPLE_FRACTION,
    ) -> list[str]:
        """Deterministic random sample of engagements for auditing.

        Uses per-quarter seed for reproducibility.
        """
        rng = random.Random(self._seed + hash(quarter))
        sample_size = max(1, int(len(engagement_ids) * fraction))
        return rng.sample(sorted(engagement_ids), min(sample_size, len(engagement_ids)))

    def record_audit(
        self,
        audit_id: str,
        partner_id: str,
        engagement_id: str,
        quarter: str,
        check_attribution: bool = True,
        check_calculation: bool = True,
        check_customer_confirm: bool | None = None,
        result: str = "pass",
        notes: str | None = None,
    ) -> dict[str, Any]:
        """Record an audit result. If fail, increment QA failure count."""
        record = {
            "audit_id": audit_id,
            "partner_id": partner_id,
            "engagement_id": engagement_id,
            "audit_date": datetime.now(timezone.utc),
            "quarter": quarter,
            "check_attribution": check_attribution,
            "check_calculation": check_calculation,
            "check_customer_confirm": check_customer_confirm,
            "result": result,
            "notes": notes,
        }
        self._audits[audit_id] = record

        if result == "fail":
            self._increment_qa_failure(partner_id)

        return record

    # ── QA failure tracking ─────────────────────────────────────────────

    def _increment_qa_failure(self, partner_id: str) -> None:
        now = datetime.now(timezone.utc)
        tracker = self._qa_tracker.get(partner_id, {
            "partner_id": partner_id,
            "failures": [],
            "holdback_active": False,
            "holdback_start": None,
            "holdback_end": None,
            "holdback_release_pending": False,
        })
        tracker["failures"].append(now)

        # Prune failures outside rolling 12-month window
        cutoff = now - timedelta(days=365)
        tracker["failures"] = [f for f in tracker["failures"] if f >= cutoff]

        # Check holdback threshold
        if len(tracker["failures"]) >= QA_FAILURE_THRESHOLD and not tracker["holdback_active"]:
            tracker["holdback_active"] = True
            tracker["holdback_start"] = now
            tracker["holdback_end"] = now + timedelta(days=HOLDBACK_DAYS)
            tracker["holdback_release_pending"] = True

        self._qa_tracker[partner_id] = tracker

    def get_qa_status(self, partner_id: str) -> dict[str, Any]:
        """Return QA failure summary for partner."""
        return self._qa_tracker.get(partner_id, {
            "partner_id": partner_id,
            "failures": [],
            "holdback_active": False,
            "holdback_start": None,
            "holdback_end": None,
            "holdback_release_pending": False,
        })

    def resolve_holdback(self, partner_id: str) -> str:
        """Check and resolve holdback. Returns status string."""
        tracker = self._qa_tracker.get(partner_id)
        if tracker is None or not tracker["holdback_active"]:
            return "no_holdback"

        now = datetime.now(timezone.utc)

        # Check if holdback period has ended
        if tracker["holdback_end"] and now >= tracker["holdback_end"]:
            # Check for new failures during holdback (strictly after start)
            holdback_failures = [
                f for f in tracker["failures"]
                if tracker["holdback_start"] and f > tracker["holdback_start"]
            ]
            if not holdback_failures:
                tracker["holdback_active"] = False
                tracker["holdback_release_pending"] = False
                self._qa_tracker[partner_id] = tracker
                return "released"
            else:
                # New failure during holdback → forfeit + escalation
                tracker["holdback_release_pending"] = False
                self._qa_tracker[partner_id] = tracker
                return "forfeit"

        return "in_holdback"

    # ── Revocation ──────────────────────────────────────────────────────

    def revoke_partner(self, partner_id: str, reason: str) -> None:
        """Revoke partner certification and apply 24-month lockout."""
        partner = self._repo.get_partner(partner_id)
        if partner is None:
            raise AuditError(f"Partner {partner_id} not found")

        self._repo.update_partner(
            partner_id,
            certification_status="revoked",
        )
        lockout_until = datetime.now(timezone.utc) + timedelta(days=LOCKOUT_DAYS)
        self._lockouts[partner_id] = lockout_until

        # Expire active attributions
        for attr in self._repo.get_attributions_by_partner(partner_id):
            if attr.status == "active":
                self._repo.update_attribution(attr.attribution_id, status="expired")

    def is_locked_out(self, partner_id: str) -> bool:
        """Check if partner is in lockout period."""
        lockout_until = self._lockouts.get(partner_id)
        if lockout_until is None:
            return False
        if datetime.now(timezone.utc) >= lockout_until:
            self._lockouts.pop(partner_id, None)
            return False
        return True

    def get_lockout_until(self, partner_id: str) -> datetime | None:
        return self._lockouts.get(partner_id)
