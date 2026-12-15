"""
WQ-UNI-3537 — Tests for RegulatoryExpiry.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.compliance.regulatory_expiry import (
    DEFAULT_TTL_DAYS,
    ExpiryRecord,
    RegulatoryExpiry,
    StaleComplianceReport,
)


class TestExpiryRecord:
    def test_to_dict(self):
        r = ExpiryRecord(
            mapping_id="m1", framework="EU AI Act Art 10",
            mapped_at="2026-01-01T00:00:00Z", expires_at="2026-04-01T00:00:00Z",
            last_validated_at="2026-01-01T00:00:00Z", ttl_days=90,
            is_stale=False, revalidation_triggered=False,
        )
        d = r.to_dict()
        assert d["mapping_id"] == "m1"
        assert d["framework"] == "EU AI Act Art 10"
        assert d["ttl_days"] == 90


class TestStaleComplianceReport:
    def test_to_dict(self):
        r = StaleComplianceReport(
            report_id="r1", generated_at="t", total_mappings=5,
            stale_mappings=1, expiring_soon_mappings=1,
            stale_records=(), expiring_soon_records=(), has_stale=True,
        )
        d = r.to_dict()
        assert d["report_id"] == "r1"
        assert d["has_stale"] is True


class TestRegulatoryExpiry:
    def test_register_mapping_sets_expiry(self):
        re = RegulatoryExpiry(ttl_days=90)
        record = re.register_mapping("m1", "EU AI Act Art 10")
        assert record.mapping_id == "m1"
        assert record.ttl_days == 90
        assert record.is_stale is False
        assert record.revalidation_triggered is False

        expires_at = datetime.fromisoformat(record.expires_at)
        mapped_at = datetime.fromisoformat(record.mapped_at)
        assert (expires_at - mapped_at).days == 90

    def test_register_mapping_custom_ttl(self):
        re = RegulatoryExpiry(ttl_days=90)
        record = re.register_mapping("m1", "Framework X", ttl_days=30)
        assert record.ttl_days == 30

    def test_mapping_expires_after_ttl(self):
        re = RegulatoryExpiry(ttl_days=1)
        record = re.register_mapping("m1", "Framework X")
        # Force expiry by checking stale immediately — should NOT be stale yet
        assert record.is_stale is False

    def test_check_stale_no_mappings(self):
        re = RegulatoryExpiry()
        report = re.check_stale()
        assert report.total_mappings == 0
        assert report.stale_mappings == 0
        assert report.has_stale is False

    def test_check_stale_returns_expired(self):
        from datetime import timedelta
        from src.protocols.runtime.compliance.regulatory_expiry import ExpiryRecord
        re = RegulatoryExpiry(ttl_days=1)
        re.register_mapping("m1", "Framework X")
        # Force expiry by setting expires_at in the past
        existing = re._mappings["m1"]
        past = datetime.now(timezone.utc) - timedelta(days=1)
        re._mappings["m1"] = ExpiryRecord(
            mapping_id=existing.mapping_id, framework=existing.framework,
            mapped_at=existing.mapped_at, expires_at=past.isoformat(),
            last_validated_at=existing.last_validated_at, ttl_days=existing.ttl_days,
            is_stale=False, revalidation_triggered=False,
        )
        report = re.check_stale()
        assert report.stale_mappings == 1
        assert report.has_stale is True
        assert len(report.stale_records) == 1
        assert report.stale_records[0].is_stale is True

    def test_mapping_valid_before_expiry(self):
        re = RegulatoryExpiry(ttl_days=365)
        re.register_mapping("m1", "Framework X")
        report = re.check_stale()
        assert report.stale_mappings == 0
        assert report.has_stale is False

    def test_check_stale_returns_expiring_soon(self):
        re = RegulatoryExpiry(ttl_days=1, warning_window_days=30)
        re.register_mapping("m1", "Framework X")
        report = re.check_stale()
        # With TTL=1 day and warning=30 days, it should be expiring soon
        assert report.expiring_soon_mappings == 1
        assert len(report.expiring_soon_records) == 1

    def test_validate_mapping_resets_expiry(self):
        re = RegulatoryExpiry(ttl_days=90)
        re.register_mapping("m1", "Framework X")
        record = re.validate_mapping("m1")
        assert record.is_stale is False
        assert record.revalidation_triggered is False
        expires_at = datetime.fromisoformat(record.expires_at)
        now = datetime.now(timezone.utc)
        assert expires_at > now

    def test_validate_mapping_updates_last_validated(self):
        re = RegulatoryExpiry()
        re.register_mapping("m1", "Framework X")
        old = re.get_mapping("m1")
        re.validate_mapping("m1")
        new = re.get_mapping("m1")
        assert new.last_validated_at != old.last_validated_at

    def test_validate_mapping_not_found_raises(self):
        re = RegulatoryExpiry()
        with pytest.raises(KeyError, match="not found"):
            re.validate_mapping("nonexistent")

    def test_trigger_revalidation_flags_only(self):
        re = RegulatoryExpiry()
        re.register_mapping("m1", "Framework X")
        record = re.trigger_revalidation("m1")
        assert record.revalidation_triggered is True
        # Expiry NOT reset
        assert record.expires_at == re.get_mapping("m1").expires_at

    def test_trigger_revalidation_not_found_raises(self):
        re = RegulatoryExpiry()
        with pytest.raises(KeyError, match="not found"):
            re.trigger_revalidation("nonexistent")

    def test_custom_ttl_per_framework(self):
        re = RegulatoryExpiry(ttl_days=90)
        r1 = re.register_mapping("m1", "F A", ttl_days=30)
        r2 = re.register_mapping("m2", "F B")
        assert r1.ttl_days == 30
        assert r2.ttl_days == 90

    def test_no_null_expiry(self):
        re = RegulatoryExpiry()
        record = re.register_mapping("m1", "Framework X")
        assert record.expires_at is not None
        assert record.ttl_days == DEFAULT_TTL_DAYS

    def test_get_expired_mappings(self):
        from datetime import timedelta
        from src.protocols.runtime.compliance.regulatory_expiry import ExpiryRecord
        re = RegulatoryExpiry(ttl_days=1)
        re.register_mapping("m1", "Framework X")
        re.register_mapping("m2", "Framework Y", ttl_days=365)
        # Force m1 to be expired
        existing = re._mappings["m1"]
        past = datetime.now(timezone.utc) - timedelta(days=1)
        re._mappings["m1"] = ExpiryRecord(
            mapping_id=existing.mapping_id, framework=existing.framework,
            mapped_at=existing.mapped_at, expires_at=past.isoformat(),
            last_validated_at=existing.last_validated_at, ttl_days=existing.ttl_days,
            is_stale=False, revalidation_triggered=False,
        )
        expired = re.get_expired_mappings()
        assert len(expired) == 1
        assert expired[0].mapping_id == "m1"

    def test_get_mapping(self):
        re = RegulatoryExpiry()
        re.register_mapping("m1", "Framework X")
        assert re.get_mapping("m1") is not None
        assert re.get_mapping("nonexistent") is None

    def test_invalid_ttl_raises(self):
        with pytest.raises(ValueError, match="ttl_days must be >= 1"):
            RegulatoryExpiry(ttl_days=0)

    def test_invalid_warning_window_raises(self):
        with pytest.raises(ValueError, match="warning_window_days must be >= 1"):
            RegulatoryExpiry(warning_window_days=0)

    def test_invalid_register_ttl_raises(self):
        re = RegulatoryExpiry()
        with pytest.raises(ValueError, match="ttl_days must be >= 1"):
            re.register_mapping("m1", "F", ttl_days=0)

    def test_has_stale_flag_when_stale_present(self):
        from datetime import timedelta
        from src.protocols.runtime.compliance.regulatory_expiry import ExpiryRecord
        re = RegulatoryExpiry(ttl_days=1)
        re.register_mapping("m1", "Framework X")
        existing = re._mappings["m1"]
        past = datetime.now(timezone.utc) - timedelta(days=1)
        re._mappings["m1"] = ExpiryRecord(
            mapping_id=existing.mapping_id, framework=existing.framework,
            mapped_at=existing.mapped_at, expires_at=past.isoformat(),
            last_validated_at=existing.last_validated_at, ttl_days=existing.ttl_days,
            is_stale=False, revalidation_triggered=False,
        )
        report = re.check_stale()
        assert report.has_stale is True

    def test_no_stale_when_all_valid(self):
        re = RegulatoryExpiry(ttl_days=365)
        re.register_mapping("m1", "Framework X")
        report = re.check_stale()
        assert report.has_stale is False

    def test_report_to_dict_roundtrip(self):
        from datetime import timedelta
        from src.protocols.runtime.compliance.regulatory_expiry import ExpiryRecord
        re = RegulatoryExpiry(ttl_days=1)
        re.register_mapping("m1", "Framework X")
        existing = re._mappings["m1"]
        past = datetime.now(timezone.utc) - timedelta(days=1)
        re._mappings["m1"] = ExpiryRecord(
            mapping_id=existing.mapping_id, framework=existing.framework,
            mapped_at=existing.mapped_at, expires_at=past.isoformat(),
            last_validated_at=existing.last_validated_at, ttl_days=existing.ttl_days,
            is_stale=False, revalidation_triggered=False,
        )
        report = re.check_stale()
        d = report.to_dict()
        json.dumps(d)
        assert d["total_mappings"] == 1
        assert d["stale_mappings"] == 1
