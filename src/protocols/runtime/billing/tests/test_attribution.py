"""Tests for WQ-UNI-511 attribution tracker."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.billing.attribution import AttributionError, AttributionTracker
from src.protocols.runtime.billing.partner import Partner, PartnerRepository


@pytest.fixture
def repo():
    r = PartnerRepository()
    r.add_partner(Partner(partner_id="p1", name="Certified Partner", tier=1, certification_status="active"))
    r.add_partner(Partner(partner_id="p2", name="Uncertified Partner", tier=2, certification_status="pending"))
    return r


@pytest.fixture
def tracker(repo):
    return AttributionTracker(repo, window_days=90)


class TestAttributionTracker:
    """REQ-511-001 through REQ-511-003, REQ-511-024."""

    def test_register_first_touch(self, tracker):
        """REQ-511-001: Partner-of-record is first certified partner."""
        attr = tracker.register("a1", "p1", "e1", "c1")
        assert attr.attribution_id == "a1"
        assert attr.status == "active"
        assert attr.window_expiry is not None

    def test_second_registration_rejected(self, tracker):
        """REQ-511-001: Second registration for same engagement rejected."""
        tracker.register("a1", "p1", "e1", "c1")
        with pytest.raises(AttributionError, match="already attributed"):
            tracker.register("a2", "p1", "e1", "c1")

    def test_uncertified_partner_rejected(self, tracker):
        """REQ-511-004: Uncertified partner cannot register."""
        with pytest.raises(AttributionError, match="not certified"):
            tracker.register("a1", "p2", "e1", "c1")

    def test_get_partner_of_record(self, tracker):
        tracker.register("a1", "p1", "e1", "c1")
        por = tracker.get_partner_of_record("e1")
        assert por is not None
        assert por.partner_id == "p1"

    def test_no_partner_of_record(self, tracker):
        assert tracker.get_partner_of_record("nonexistent") is None

    def test_expire_window(self, tracker):
        tracker.register("a1", "p1", "e1", "c1")
        result = tracker.expire_window("a1")
        assert result is True
        assert tracker._repo.get_attribution("a1").status == "expired"

    def test_convert(self, tracker):
        tracker.register("a1", "p1", "e1", "c1")
        tracker.convert("a1")
        attr = tracker._repo.get_attribution("a1")
        assert attr.status == "converted"
        assert attr.converted_at is not None

    def test_new_engagement_new_window(self, tracker):
        """REQ-511-003: New engagement from existing customer opens fresh window."""
        tracker.register("a1", "p1", "e1", "c1")
        tracker.register("a2", "p1", "e2", "c1")
        assert tracker.get_partner_of_record("e1").attribution_id == "a1"
        assert tracker.get_partner_of_record("e2").attribution_id == "a2"

    def test_expire_all(self, tracker):
        tracker.register("a1", "p1", "e1", "c1")
        # Manually set window_expiry in the past
        tracker._repo.get_attribution("a1").window_expiry = (
            datetime.now(timezone.utc) - timedelta(days=1)
        )
        expired = tracker.expire_all()
        assert "a1" in expired
        assert tracker._repo.get_attribution("a1").status == "expired"

    def test_expire_non_active_noop(self, tracker):
        tracker.register("a1", "p1", "e1", "c1")
        tracker.expire_window("a1")
        assert tracker.expire_window("a1") is False  # already expired
