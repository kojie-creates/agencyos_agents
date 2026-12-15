"""
WQ-UNI-511 — Partner data types and repository.

Partner, AttributionRecord, CommissionSchedule dataclasses.
PartnerRepository provides CRUD over partner data.
Persistence via configurable backend (SQLite/PostgreSQL).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional


# ── Data types ──────────────────────────────────────────────────────────────

@dataclass
class Partner:
    partner_id: str
    name: str
    tier: int                      # 1, 2, 3
    certification_status: str       # "active" | "revoked" | "pending"
    certification_date: datetime | None = None
    recruiter_id: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class AttributionRecord:
    attribution_id: str
    partner_id: str
    engagement_id: str
    customer_id: str
    attribution_date: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    window_expiry: datetime | None = None
    status: str = "active"          # "active" | "converted" | "expired"
    converted_at: datetime | None = None


@dataclass
class CommissionSchedule:
    schedule_id: str
    partner_id: str
    revenue_type: str               # "evf_fee" | "subscription"
    rate: float | None = None       # None until Niti sign-off
    cap: float | None = None        # None until Niti sign-off
    active_from: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    active_until: datetime | None = None


# ── Repository ──────────────────────────────────────────────────────────────

class PartnerRepository:
    """CRUD for partner data. Backend-agnostic via store dict."""

    def __init__(self, store: dict[str, Any] | None = None):
        self._partners: dict[str, Partner] = {}
        self._attributions: dict[str, AttributionRecord] = {}
        self._schedules: dict[str, CommissionSchedule] = {}
        if store is not None:
            self._load(store)

    def _load(self, store: dict[str, Any]) -> None:
        raw = store.get("partners") or {}
        for pid, data in raw.items():
            if isinstance(data, Partner):
                self._partners[pid] = data
            else:
                self._partners[pid] = Partner(**data)
        raw_a = store.get("attributions") or {}
        for aid, data in raw_a.items():
            if isinstance(data, AttributionRecord):
                self._attributions[aid] = data
            else:
                self._attributions[aid] = AttributionRecord(**data)
        raw_s = store.get("schedules") or {}
        for sid, data in raw_s.items():
            if isinstance(data, CommissionSchedule):
                self._schedules[sid] = data
            else:
                self._schedules[sid] = CommissionSchedule(**data)

    # ── Partner CRUD ────────────────────────────────────────────────────

    def add_partner(self, partner: Partner) -> None:
        self._partners[partner.partner_id] = partner

    def get_partner(self, partner_id: str) -> Partner | None:
        return self._partners.get(partner_id)

    def update_partner(self, partner_id: str, **updates: Any) -> bool:
        p = self._partners.get(partner_id)
        if p is None:
            return False
        for k, v in updates.items():
            if hasattr(p, k):
                setattr(p, k, v)
        p.updated_at = datetime.now(timezone.utc)
        return True

    def list_partners(self, status: str | None = None) -> list[Partner]:
        if status is None:
            return list(self._partners.values())
        return [p for p in self._partners.values() if p.certification_status == status]

    # ── Attribution CRUD ────────────────────────────────────────────────

    def add_attribution(self, record: AttributionRecord) -> None:
        self._attributions[record.attribution_id] = record

    def get_attribution(self, attribution_id: str) -> AttributionRecord | None:
        return self._attributions.get(attribution_id)

    def get_attributions_by_partner(self, partner_id: str) -> list[AttributionRecord]:
        return [a for a in self._attributions.values() if a.partner_id == partner_id]

    def get_attributions_by_engagement(self, engagement_id: str) -> list[AttributionRecord]:
        return [a for a in self._attributions.values() if a.engagement_id == engagement_id]

    def update_attribution(self, attribution_id: str, **updates: Any) -> bool:
        a = self._attributions.get(attribution_id)
        if a is None:
            return False
        for k, v in updates.items():
            if hasattr(a, k):
                setattr(a, k, v)
        return True

    # ── Schedule CRUD ───────────────────────────────────────────────────

    def add_schedule(self, schedule: CommissionSchedule) -> None:
        self._schedules[schedule.schedule_id] = schedule

    def get_schedule(self, schedule_id: str) -> CommissionSchedule | None:
        return self._schedules.get(schedule_id)

    def get_schedules_by_partner(self, partner_id: str) -> list[CommissionSchedule]:
        return [s for s in self._schedules.values() if s.partner_id == partner_id]

    # ── State dump (for persistence) ────────────────────────────────────

    @property
    def state(self) -> dict[str, Any]:
        return {
            "partners": {pid: vars(p) for pid, p in self._partners.items()},
            "attributions": {aid: vars(a) for aid, a in self._attributions.items()},
            "schedules": {sid: vars(s) for sid, s in self._schedules.items()},
        }
