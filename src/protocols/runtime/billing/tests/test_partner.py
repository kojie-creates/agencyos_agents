"""Tests for WQ-UNI-511 billing partner module."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.billing.partner import (
    AttributionRecord,
    CommissionSchedule,
    Partner,
    PartnerRepository,
)


class TestPartnerRepository:
    """PartnerRepository CRUD operations."""

    def test_add_and_get_partner(self):
        repo = PartnerRepository()
        p = Partner(partner_id="p1", name="Test Partner", tier=1, certification_status="active")
        repo.add_partner(p)
        assert repo.get_partner("p1") is p

    def test_get_missing_partner_returns_none(self):
        repo = PartnerRepository()
        assert repo.get_partner("nonexistent") is None

    def test_update_partner(self):
        repo = PartnerRepository()
        p = Partner(partner_id="p1", name="Old Name", tier=1, certification_status="active")
        repo.add_partner(p)
        repo.update_partner("p1", name="New Name", tier=2)
        updated = repo.get_partner("p1")
        assert updated is not None
        assert updated.name == "New Name"
        assert updated.tier == 2

    def test_update_missing_partner_returns_false(self):
        repo = PartnerRepository()
        assert repo.update_partner("nonexistent", name="X") is False

    def test_list_partners_by_status(self):
        repo = PartnerRepository()
        repo.add_partner(Partner(partner_id="p1", name="A", tier=1, certification_status="active"))
        repo.add_partner(Partner(partner_id="p2", name="B", tier=2, certification_status="revoked"))
        repo.add_partner(Partner(partner_id="p3", name="C", tier=3, certification_status="active"))

        active = repo.list_partners(status="active")
        assert len(active) == 2
        assert all(p.certification_status == "active" for p in active)

    def test_list_all_partners(self):
        repo = PartnerRepository()
        repo.add_partner(Partner(partner_id="p1", name="A", tier=1, certification_status="active"))
        repo.add_partner(Partner(partner_id="p2", name="B", tier=2, certification_status="revoked"))
        assert len(repo.list_partners()) == 2

    def test_attribution_crud(self):
        repo = PartnerRepository()
        a = AttributionRecord(
            attribution_id="a1", partner_id="p1",
            engagement_id="e1", customer_id="c1",
        )
        repo.add_attribution(a)
        assert repo.get_attribution("a1") is a
        assert len(repo.get_attributions_by_partner("p1")) == 1
        assert len(repo.get_attributions_by_engagement("e1")) == 1

    def test_attribution_update(self):
        repo = PartnerRepository()
        a = AttributionRecord(
            attribution_id="a1", partner_id="p1",
            engagement_id="e1", customer_id="c1",
        )
        repo.add_attribution(a)
        repo.update_attribution("a1", status="converted")
        assert repo.get_attribution("a1").status == "converted"

    def test_schedule_crud(self):
        repo = PartnerRepository()
        s = CommissionSchedule(
            schedule_id="s1", partner_id="p1", revenue_type="evf_fee",
        )
        repo.add_schedule(s)
        assert repo.get_schedule("s1") is s
        assert len(repo.get_schedules_by_partner("p1")) == 1

    def test_state_dump_and_load(self):
        repo = PartnerRepository()
        repo.add_partner(Partner(partner_id="p1", name="A", tier=1, certification_status="active"))
        repo.add_attribution(AttributionRecord(
            attribution_id="a1", partner_id="p1",
            engagement_id="e1", customer_id="c1",
        ))
        repo.add_schedule(CommissionSchedule(
            schedule_id="s1", partner_id="p1", revenue_type="evf_fee",
        ))

        state = repo.state
        assert "partners" in state
        assert "attributions" in state
        assert "schedules" in state

        # Load into new repo
        repo2 = PartnerRepository(store=state)
        assert repo2.get_partner("p1") is not None
        assert repo2.get_attribution("a1") is not None
        assert repo2.get_schedule("s1") is not None
