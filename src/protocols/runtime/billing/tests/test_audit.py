"""Tests for WQ-UNI-511 audit engine."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.billing.audit import AuditEngine
from src.protocols.runtime.billing.partner import Partner, PartnerRepository


@pytest.fixture
def repo():
    r = PartnerRepository()
    r.add_partner(Partner(partner_id="p1", name="Partner A", tier=1, certification_status="active"))
    r.add_partner(Partner(partner_id="p2", name="Partner B", tier=2, certification_status="active"))
    return r


@pytest.fixture
def engine(repo):
    return AuditEngine(repo, seed=42)


class TestAuditEngine:
    """REQ-511-009 through REQ-511-017."""

    def test_select_sample_size(self, engine):
        """REQ-511-009: ≥10% sample."""
        engagements = [f"e{i}" for i in range(20)]
        sample = engine.select_sample(engagements, "2026-Q1")
        assert len(sample) >= 2  # 10% of 20

    def test_select_sample_deterministic(self, engine):
        """Same seed + quarter gives same sample."""
        engagements = [f"e{i}" for i in range(20)]
        s1 = engine.select_sample(engagements, "2026-Q1")
        s2 = engine.select_sample(engagements, "2026-Q1")
        assert s1 == s2

    def test_select_sample_different_quarter(self, engine):
        """Different quarter gives different sample."""
        engagements = [f"e{i}" for i in range(20)]
        s1 = engine.select_sample(engagements, "2026-Q1")
        s2 = engine.select_sample(engagements, "2026-Q2")
        assert s1 != s2

    def test_audit_pass(self, engine):
        result = engine.record_audit(
            audit_id="audit-1", partner_id="p1", engagement_id="e1",
            quarter="2026-Q1", result="pass",
        )
        assert result["result"] == "pass"

    def test_audit_failure_increments_qa(self, engine):
        """REQ-511-010: Any check fails = 1 QA failure."""
        engine.record_audit("a1", "p1", "e1", "2026-Q1", result="fail")
        status = engine.get_qa_status("p1")
        assert len(status["failures"]) == 1

    def test_holdback_at_3_failures(self, engine):
        """REQ-511-011: 3+ failures → holdback."""
        for i in range(3):
            engine.record_audit(f"a{i}", "p1", f"e{i}", "2026-Q1", result="fail")
        status = engine.get_qa_status("p1")
        assert status["holdback_active"] is True
        assert status["holdback_end"] is not None

    def test_holdback_not_active_below_threshold(self, engine):
        for i in range(2):
            engine.record_audit(f"a{i}", "p1", f"e{i}", "2026-Q1", result="fail")
        status = engine.get_qa_status("p1")
        assert status["holdback_active"] is False

    def test_holdback_release_after_90d_clean(self, engine):
        """REQ-511-011: No new failure during holdback → release."""
        for i in range(3):
            engine.record_audit(f"a{i}", "p1", f"e{i}", "2026-Q1", result="fail")
        # Manually set holdback_end to past
        engine._qa_tracker["p1"]["holdback_end"] = (
            datetime.now(timezone.utc) - timedelta(days=1)
        )
        status = engine.resolve_holdback("p1")
        assert status == "released"

    def test_forfeit_on_new_failure_during_holdback(self, engine):
        """REQ-511-011: New failure during holdback → forfeit."""
        for i in range(3):
            engine.record_audit(f"a{i}", "p1", f"e{i}", "2026-Q1", result="fail")
        # Simulate holdback past end date
        engine._qa_tracker["p1"]["holdback_end"] = (
            datetime.now(timezone.utc) - timedelta(days=1)
        )
        # Add a failure after holdback start
        engine.record_audit("a-new", "p1", "e-new", "2026-Q1", result="fail")
        status = engine.resolve_holdback("p1")
        assert status == "forfeit"

    def test_revocation_triggers_lockout(self, engine):
        """REQ-511-015 through REQ-511-017."""
        engine.revoke_partner("p1", reason="billing_fraud")
        partner = engine._repo.get_partner("p1")
        assert partner.certification_status == "revoked"
        assert engine.is_locked_out("p1") is True
        assert engine.get_lockout_until("p1") is not None

    def test_lockout_expires_after_24_months(self, engine):
        engine.revoke_partner("p1", reason="compliance_failure")
        # Manually move lockout to past
        engine._lockouts["p1"] = datetime.now(timezone.utc) - timedelta(days=731)
        assert engine.is_locked_out("p1") is False

    def test_revocation_expires_attributions(self, engine):
        from src.protocols.runtime.billing.attribution import AttributionTracker
        tracker = AttributionTracker(engine._repo)
        tracker.register("a1", "p1", "e1", "c1")
        engine.revoke_partner("p1", reason="fraud")
        attr = engine._repo.get_attribution("a1")
        assert attr.status == "expired"

    def test_revocation_unknown_partner(self, engine):
        with pytest.raises(Exception):
            engine.revoke_partner("nonexistent", reason="test")
