"""
Tests for WQ-UNI-279: Vendor Cryptographic Attestation & Supply-Chain Binding.

Coverage targets:
  - runtime/boundary/vendor_crypto_attestation.py  (100%)
  - runtime/boundary/writer.py additions            (100% of new lines)
  - runtime/compliance/invariant/enforcement_gate.py additions (VendorDriftPolicy, VendorDriftBlockedError)
"""

from __future__ import annotations

import os
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.boundary.vendor_crypto_attestation import (
    AttestationSource,
    VendorAttestationRegistry,
    VendorCryptoDriftEvent,
    VendorCryptoRecord,
    _default_pqc_required_by,
)
from src.protocols.runtime.boundary.writer import BoundaryEnforcementWriter
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    VendorDriftBlockedError,
    VendorDriftPolicy,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_PAST = datetime(2020, 1, 1, tzinfo=timezone.utc)
_FUTURE = datetime(2099, 1, 1, tzinfo=timezone.utc)
_NOW = datetime(2026, 4, 22, 12, 0, 0, tzinfo=timezone.utc)


def _make_record(
    vendor_id: str = "vendor-a",
    algorithms: tuple = ("RSA-2048",),
    key_types: tuple = ("RSA",),
    fips_status: str = "FIPS-140-2",
    pqc_certified: bool = True,
    deprecations: tuple = (),
    attestation_source: AttestationSource = AttestationSource.SOC2_REPORT,
    last_verified_at: datetime = _NOW,
) -> VendorCryptoRecord:
    return VendorCryptoRecord(
        vendor_id=vendor_id,
        algorithms=algorithms,
        key_types=key_types,
        fips_status=fips_status,
        pqc_certified=pqc_certified,
        deprecations=deprecations,
        attestation_source=attestation_source,
        last_verified_at=last_verified_at,
    )


def _registry(pqc_required_by=None, now=_NOW) -> VendorAttestationRegistry:
    return VendorAttestationRegistry(
        pqc_required_by=pqc_required_by,
        now_fn=lambda: now,
    )


# ---------------------------------------------------------------------------
# VendorCryptoRecord
# ---------------------------------------------------------------------------


class TestVendorCryptoRecord:
    def test_valid_record_constructs(self):
        r = _make_record()
        assert r.vendor_id == "vendor-a"
        assert r.algorithms == ("RSA-2048",)
        assert r.pqc_certified is True

    def test_empty_algorithms_raises(self):
        with pytest.raises(ValueError, match="algorithms.*non-empty"):
            _make_record(algorithms=())

    def test_last_verified_at_non_datetime_raises(self):
        with pytest.raises(TypeError, match="last_verified_at.*datetime"):
            VendorCryptoRecord(
                vendor_id="v",
                algorithms=("AES",),
                key_types=(),
                fips_status="",
                pqc_certified=True,
                deprecations=(),
                attestation_source=AttestationSource.UNKNOWN,
                last_verified_at="not-a-datetime",  # type: ignore[arg-type]
            )

    def test_attestation_source_variants(self):
        for src in AttestationSource:
            r = _make_record(attestation_source=src)
            assert r.attestation_source == src


# ---------------------------------------------------------------------------
# VendorAttestationRegistry — core
# ---------------------------------------------------------------------------


class TestVendorAttestationRegistryCore:
    def test_register_and_get(self):
        reg = _registry()
        r = _make_record()
        reg.register_vendor(r)
        assert reg.get_vendor("vendor-a") is r

    def test_get_unknown_returns_none(self):
        reg = _registry()
        assert reg.get_vendor("nonexistent") is None

    def test_list_vendors_empty(self):
        reg = _registry()
        assert reg.list_vendors() == []

    def test_list_vendors_returns_all(self):
        reg = _registry()
        r1 = _make_record("v1")
        r2 = _make_record("v2")
        reg.register_vendor(r1)
        reg.register_vendor(r2)
        result = reg.list_vendors()
        assert len(result) == 2
        assert r1 in result and r2 in result

    def test_register_replaces_existing(self):
        reg = _registry()
        r1 = _make_record("v1", algorithms=("RSA-2048",))
        r2 = _make_record("v1", algorithms=("ECDSA-256",))
        reg.register_vendor(r1)
        reg.register_vendor(r2)
        assert reg.get_vendor("v1").algorithms == ("ECDSA-256",)


# ---------------------------------------------------------------------------
# check_drift
# ---------------------------------------------------------------------------


class TestCheckDrift:
    def test_no_drift_clean_record(self):
        reg = _registry()
        reg.register_vendor(_make_record())
        assert reg.check_drift("vendor-a") is False

    def test_drift_deprecated_algorithm_in_use(self):
        reg = _registry()
        reg.register_vendor(
            _make_record(algorithms=("MD5",), deprecations=("MD5",))
        )
        assert reg.check_drift("vendor-a") is True

    def test_drift_one_of_many_algos_deprecated(self):
        reg = _registry()
        reg.register_vendor(
            _make_record(
                algorithms=("AES-256", "MD5"),
                deprecations=("MD5",),
            )
        )
        assert reg.check_drift("vendor-a") is True

    def test_no_drift_deprecation_not_in_algorithms(self):
        reg = _registry()
        reg.register_vendor(
            _make_record(
                algorithms=("AES-256",),
                deprecations=("MD5",),
            )
        )
        assert reg.check_drift("vendor-a") is False

    def test_drift_pqc_not_certified_deadline_passed(self):
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record(pqc_certified=False))
        assert reg.check_drift("vendor-a") is True

    def test_no_drift_pqc_not_certified_deadline_not_passed(self):
        reg = _registry(pqc_required_by=_FUTURE, now=_NOW)
        reg.register_vendor(_make_record(pqc_certified=False))
        assert reg.check_drift("vendor-a") is False

    def test_no_drift_pqc_certified_deadline_passed(self):
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record(pqc_certified=True))
        assert reg.check_drift("vendor-a") is False

    def test_no_drift_no_deadline_configured(self):
        reg = _registry(pqc_required_by=None, now=_NOW)
        reg.register_vendor(_make_record(pqc_certified=False))
        assert reg.check_drift("vendor-a") is False

    def test_check_drift_unregistered_vendor(self):
        reg = _registry()
        assert reg.check_drift("ghost") is False

    def test_drift_deadline_at_exactly_now(self):
        # now >= deadline → drift (boundary inclusive)
        reg = _registry(pqc_required_by=_NOW, now=_NOW)
        reg.register_vendor(_make_record(pqc_certified=False))
        assert reg.check_drift("vendor-a") is True

    def test_drift_naive_datetime_in_now_fn(self):
        """now_fn returning naive datetime is handled gracefully."""
        naive_now = datetime(2026, 4, 22, 12, 0, 0)  # no tzinfo
        reg = VendorAttestationRegistry(
            pqc_required_by=_PAST,
            now_fn=lambda: naive_now,
        )
        reg.register_vendor(_make_record(pqc_certified=False))
        assert reg.check_drift("vendor-a") is True

    def test_drift_naive_deadline(self):
        """Naive pqc_required_by is handled gracefully."""
        naive_past = datetime(2020, 1, 1)  # no tzinfo
        reg = VendorAttestationRegistry(
            pqc_required_by=naive_past,
            now_fn=lambda: _NOW,
        )
        reg.register_vendor(_make_record(pqc_certified=False))
        assert reg.check_drift("vendor-a") is True


# ---------------------------------------------------------------------------
# bind_vendor_attestation
# ---------------------------------------------------------------------------


class TestBindVendorAttestation:
    def test_bind_succeeds(self):
        reg = _registry()
        reg.register_vendor(_make_record("v1"))
        reg.bind_vendor_attestation("boundary-1", "v1")
        assert "v1" in reg.get_bound_vendors("boundary-1")

    def test_bind_empty_boundary_id_raises(self):
        reg = _registry()
        reg.register_vendor(_make_record("v1"))
        with pytest.raises(ValueError, match="boundary_id.*non-empty"):
            reg.bind_vendor_attestation("", "v1")

    def test_bind_none_boundary_id_raises(self):
        reg = _registry()
        reg.register_vendor(_make_record("v1"))
        with pytest.raises((ValueError, TypeError)):
            reg.bind_vendor_attestation(None, "v1")  # type: ignore[arg-type]

    def test_bind_unregistered_vendor_raises(self):
        reg = _registry()
        with pytest.raises(ValueError, match="not registered"):
            reg.bind_vendor_attestation("boundary-1", "ghost")

    def test_bind_multiple_vendors_to_same_boundary(self):
        reg = _registry()
        reg.register_vendor(_make_record("v1"))
        reg.register_vendor(_make_record("v2"))
        reg.bind_vendor_attestation("b1", "v1")
        reg.bind_vendor_attestation("b1", "v2")
        assert set(reg.get_bound_vendors("b1")) == {"v1", "v2"}

    def test_bind_same_vendor_twice_is_idempotent(self):
        reg = _registry()
        reg.register_vendor(_make_record("v1"))
        reg.bind_vendor_attestation("b1", "v1")
        reg.bind_vendor_attestation("b1", "v1")
        assert reg.get_bound_vendors("b1").count("v1") == 1

    def test_get_bound_vendors_unknown_boundary(self):
        reg = _registry()
        assert reg.get_bound_vendors("unknown") == []


# ---------------------------------------------------------------------------
# emit_vendor_drift_events
# ---------------------------------------------------------------------------


class TestEmitVendorDriftEvents:
    def test_no_events_when_no_drift(self):
        reg = _registry()
        reg.register_vendor(_make_record("v1"))
        assert reg.emit_vendor_drift_events() == []

    def test_events_emitted_for_drifted_vendors(self):
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record("v1", pqc_certified=False))
        reg.register_vendor(_make_record("v2"))  # clean
        events = reg.emit_vendor_drift_events()
        assert len(events) == 1
        assert events[0].vendor_id == "v1"

    def test_event_boundary_id_is_none_when_not_specified(self):
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record("v1", pqc_certified=False))
        events = reg.emit_vendor_drift_events()
        assert events[0].boundary_id is None

    def test_event_boundary_id_set_when_specified(self):
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record("v1", pqc_certified=False))
        reg.bind_vendor_attestation("b1", "v1")
        events = reg.emit_vendor_drift_events(boundary_id="b1")
        assert events[0].boundary_id == "b1"

    def test_boundary_filter_only_checks_bound_vendors(self):
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record("v1", pqc_certified=False))
        reg.register_vendor(_make_record("v2", pqc_certified=False))
        reg.bind_vendor_attestation("b1", "v1")
        events = reg.emit_vendor_drift_events(boundary_id="b1")
        vendor_ids = [e.vendor_id for e in events]
        assert "v1" in vendor_ids
        assert "v2" not in vendor_ids

    def test_drift_event_has_reasons(self):
        reg = _registry()
        reg.register_vendor(
            _make_record("v1", algorithms=("MD5",), deprecations=("MD5",))
        )
        events = reg.emit_vendor_drift_events()
        assert len(events) == 1
        assert any("MD5" in r for r in events[0].drift_reasons)

    def test_event_detected_at_is_now(self):
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record("v1", pqc_certified=False))
        events = reg.emit_vendor_drift_events()
        assert events[0].detected_at == _NOW

    def test_vendor_not_in_registry_skipped_during_emit(self):
        """Simulate a stale boundary binding whose vendor was removed."""
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record("v1", pqc_certified=False))
        reg.bind_vendor_attestation("b1", "v1")
        # Remove vendor from internal dict directly (edge case)
        del reg._vendors["v1"]
        events = reg.emit_vendor_drift_events(boundary_id="b1")
        assert events == []


# ---------------------------------------------------------------------------
# get_vendors_out_of_bounds
# ---------------------------------------------------------------------------


class TestGetVendorsOutOfBounds:
    def test_returns_drifted_records(self):
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record("v1", pqc_certified=False))
        reg.register_vendor(_make_record("v2"))
        out = reg.get_vendors_out_of_bounds()
        assert len(out) == 1
        assert out[0].vendor_id == "v1"

    def test_empty_when_no_drift(self):
        reg = _registry()
        reg.register_vendor(_make_record("v1"))
        assert reg.get_vendors_out_of_bounds() == []


# ---------------------------------------------------------------------------
# _default_pqc_required_by
# ---------------------------------------------------------------------------


class TestDefaultPqcRequiredBy:
    def test_returns_none_when_env_not_set(self, monkeypatch):
        monkeypatch.delenv("PQC_REQUIRED_BY_ISO", raising=False)
        assert _default_pqc_required_by() is None

    def test_parses_valid_iso_string(self, monkeypatch):
        monkeypatch.setenv("PQC_REQUIRED_BY_ISO", "2026-01-01T00:00:00")
        result = _default_pqc_required_by()
        assert result is not None
        assert result.year == 2026
        assert result.tzinfo == timezone.utc

    def test_returns_none_for_invalid_iso_string(self, monkeypatch):
        monkeypatch.setenv("PQC_REQUIRED_BY_ISO", "not-a-date")
        assert _default_pqc_required_by() is None

    def test_preserves_timezone_if_present(self, monkeypatch):
        monkeypatch.setenv("PQC_REQUIRED_BY_ISO", "2026-01-01T00:00:00+00:00")
        result = _default_pqc_required_by()
        assert result is not None
        assert result.tzinfo is not None


# ---------------------------------------------------------------------------
# VendorAttestationRegistry default now_fn
# ---------------------------------------------------------------------------


class TestRegistryDefaultNowFn:
    def test_default_now_fn_is_utc_aware(self):
        reg = VendorAttestationRegistry(pqc_required_by=None)
        # Just verify registry constructs without error and now_fn callable
        now = reg._now_fn()
        assert isinstance(now, datetime)


# ---------------------------------------------------------------------------
# BoundaryEnforcementWriter integration (WQ-UNI-279 additions)
# ---------------------------------------------------------------------------


class TestBoundaryEnforcementWriterVendor:
    def _make_writer(self, vendor_registry=None):
        event_log = MagicMock()
        return BoundaryEnforcementWriter(
            event_log=event_log,
            vendor_registry=vendor_registry,
        )

    def test_bind_vendor_attestation_delegates_to_registry(self):
        reg = _registry()
        reg.register_vendor(_make_record("v1"))
        writer = self._make_writer(vendor_registry=reg)
        writer.bind_vendor_attestation("b1", "v1")
        assert "v1" in reg.get_bound_vendors("b1")

    def test_bind_vendor_attestation_no_registry_raises(self):
        writer = self._make_writer(vendor_registry=None)
        with pytest.raises(RuntimeError, match="VendorAttestationRegistry"):
            writer.bind_vendor_attestation("b1", "v1")

    def test_emit_vendor_drift_events_returns_empty_no_registry(self):
        writer = self._make_writer(vendor_registry=None)
        assert writer.emit_vendor_drift_events() == []

    def test_emit_vendor_drift_events_delegates_to_registry(self):
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record("v1", pqc_certified=False))
        writer = self._make_writer(vendor_registry=reg)
        events = writer.emit_vendor_drift_events()
        assert len(events) == 1
        assert events[0].vendor_id == "v1"

    def test_emit_vendor_drift_events_with_boundary_id(self):
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record("v1", pqc_certified=False))
        reg.bind_vendor_attestation("b1", "v1")
        writer = self._make_writer(vendor_registry=reg)
        events = writer.emit_vendor_drift_events(boundary_id="b1")
        assert len(events) == 1

    def test_writer_still_works_without_vendor_registry(self):
        """Existing write() behavior is unaffected when no vendor registry supplied."""
        from src.protocols.runtime.boundary.schema import BoundaryCheckRecord, BoundaryVerdict

        event_log = MagicMock()
        writer = BoundaryEnforcementWriter(event_log=event_log)
        rec = BoundaryCheckRecord(
            decision_id="d1",
            boundary_type="execution",
            verdict=BoundaryVerdict.enforced,
            detail=None,
            checked_at=_NOW,
        )
        writer.write(rec)
        event_log.append_event.assert_called_once()


# ---------------------------------------------------------------------------
# VendorDriftBlockedError
# ---------------------------------------------------------------------------


class TestVendorDriftBlockedError:
    def test_carries_drift_events(self):
        events = [
            VendorCryptoDriftEvent(
                vendor_id="v1",
                drift_reasons=("deprecated algo",),
                boundary_id=None,
                detected_at=_NOW,
            )
        ]
        err = VendorDriftBlockedError("drift detected", drift_events=events)
        assert err.drift_events is events
        assert "drift detected" in str(err)


# ---------------------------------------------------------------------------
# VendorDriftPolicy
# ---------------------------------------------------------------------------


class TestVendorDriftPolicy:
    def test_assert_no_drift_passes_when_clean(self):
        reg = _registry()
        reg.register_vendor(_make_record("v1"))
        policy = VendorDriftPolicy(registry=reg)
        policy.assert_no_drift()  # should not raise

    def test_assert_no_drift_raises_when_drift(self):
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record("v1", pqc_certified=False))
        policy = VendorDriftPolicy(registry=reg)
        with pytest.raises(VendorDriftBlockedError) as exc_info:
            policy.assert_no_drift()
        err = exc_info.value
        assert len(err.drift_events) == 1
        assert err.drift_events[0].vendor_id == "v1"
        assert "v1" in str(err)

    def test_assert_no_drift_with_boundary_filter(self):
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record("v1", pqc_certified=False))
        reg.register_vendor(_make_record("v2", pqc_certified=False))
        reg.bind_vendor_attestation("b1", "v1")
        policy = VendorDriftPolicy(registry=reg)
        # Only v1 is bound to b1; v2 drift should not trigger
        with pytest.raises(VendorDriftBlockedError) as exc_info:
            policy.assert_no_drift(boundary_id="b1")
        assert len(exc_info.value.drift_events) == 1

    def test_assert_no_drift_passes_when_boundary_has_no_drifted_vendors(self):
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record("v1"))  # clean
        reg.bind_vendor_attestation("b1", "v1")
        policy = VendorDriftPolicy(registry=reg)
        policy.assert_no_drift(boundary_id="b1")  # should not raise

    def test_assert_no_drift_multiple_vendors_drift(self):
        reg = _registry(pqc_required_by=_PAST, now=_NOW)
        reg.register_vendor(_make_record("v1", pqc_certified=False))
        reg.register_vendor(_make_record("v2", pqc_certified=False))
        policy = VendorDriftPolicy(registry=reg)
        with pytest.raises(VendorDriftBlockedError) as exc_info:
            policy.assert_no_drift()
        assert len(exc_info.value.drift_events) == 2
