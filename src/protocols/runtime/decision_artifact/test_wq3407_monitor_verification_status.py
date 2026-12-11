"""Tests for monitor_verification_status on TrustReceipt — WQ-UNI-3407.

Schema-only addition that mirrors WQ-UNI-3375 reviewer_calibration_status.
String-typed (AssuranceStatus.value), Optional default None, included in
to_dict()/for_export(), participates in receipt hash.

No adapter wiring, no MonitorRegistry import, no consumer changes.
"""
from __future__ import annotations

from src.protocols.runtime.decision_artifact.trust_receipt import (
    BoundaryState,
    TrustReceipt,
    compute_receipt_hash,
    generate_trust_receipt,
)


_FIXED_TS = "2026-05-18T00:00:00+00:00"


def _build_receipt(**overrides):
    """Build TrustReceipt directly with a fixed generated_at so that the
    receipt-hash inputs are deterministic across calls. generate_trust_receipt
    uses datetime.now() for generated_at, which legitimately changes the hash
    per invocation; that path is exercised by the schema/serialization tests
    above."""
    base = dict(
        receipt_id="rct-hash",
        decision_id="dec-hash",
        action_id="act-hash",
        trace_id="trc-hash",
        boundary_state=BoundaryState.approve,
        production_event=True,
        simulated=False,
        action_type="api_call",
        reason_code="policy_permit",
        decision_outcome="allowed",
        generated_at=_FIXED_TS,
        artifact_content_hash="hash-fixed",
    )
    base.update(overrides)
    receipt = TrustReceipt(**base)
    return TrustReceipt(
        **{
            **receipt.to_dict(),
            "boundary_state": base["boundary_state"],
            "receipt_hash": compute_receipt_hash(receipt.to_dict()),
        }
    )


def _base_kwargs(**overrides):
    base = dict(
        receipt_id="rct-mvs-base",
        decision_id="dec-mvs-base",
        action_id="act-mvs-base",
        trace_id="trc-mvs-base",
        boundary_state=BoundaryState.approve,
        production_event=True,
        simulated=False,
        action_type="api_call",
        reason_code="policy_permit",
        decision_outcome="allowed",
        artifact_content_hash="hash-base",
    )
    base.update(overrides)
    return base


class TestSchemaField:
    """Field present on TrustReceipt with correct default."""

    def test_default_is_none(self):
        receipt = generate_trust_receipt(**_base_kwargs())
        assert receipt.monitor_verification_status is None

    def test_explicit_current_preserved(self):
        receipt = generate_trust_receipt(
            **_base_kwargs(monitor_verification_status="current")
        )
        assert receipt.monitor_verification_status == "current"

    def test_explicit_stale_preserved(self):
        receipt = generate_trust_receipt(
            **_base_kwargs(monitor_verification_status="stale")
        )
        assert receipt.monitor_verification_status == "stale"

    def test_explicit_failed_preserved(self):
        receipt = generate_trust_receipt(
            **_base_kwargs(monitor_verification_status="failed")
        )
        assert receipt.monitor_verification_status == "failed"

    def test_explicit_saturated_preserved(self):
        receipt = generate_trust_receipt(
            **_base_kwargs(monitor_verification_status="saturated")
        )
        assert receipt.monitor_verification_status == "saturated"

    def test_explicit_unknown_preserved(self):
        receipt = generate_trust_receipt(
            **_base_kwargs(monitor_verification_status="unknown")
        )
        assert receipt.monitor_verification_status == "unknown"


class TestDictSerialization:
    """to_dict() and for_export() include the field."""

    def test_to_dict_default_none(self):
        receipt = generate_trust_receipt(**_base_kwargs())
        d = receipt.to_dict()
        assert "monitor_verification_status" in d
        assert d["monitor_verification_status"] is None

    def test_to_dict_explicit_value(self):
        receipt = generate_trust_receipt(
            **_base_kwargs(monitor_verification_status="stale")
        )
        d = receipt.to_dict()
        assert d["monitor_verification_status"] == "stale"

    def test_for_export_includes_field(self):
        receipt = generate_trust_receipt(
            **_base_kwargs(monitor_verification_status="failed")
        )
        d = receipt.for_export()
        assert d["monitor_verification_status"] == "failed"

    def test_round_trip_through_to_dict(self):
        receipt = generate_trust_receipt(
            **_base_kwargs(monitor_verification_status="saturated")
        )
        d = receipt.to_dict()
        assert d["monitor_verification_status"] == receipt.monitor_verification_status


class TestHashDeterminism:
    """Hash deterministic when inputs (including generated_at) are equal;
    changes when monitor_verification_status changes."""

    def test_hash_deterministic_when_field_unset(self):
        r1 = _build_receipt()
        r2 = _build_receipt()
        assert r1.receipt_hash == r2.receipt_hash
        assert r1.receipt_hash is not None

    def test_hash_deterministic_when_field_set(self):
        r1 = _build_receipt(monitor_verification_status="current")
        r2 = _build_receipt(monitor_verification_status="current")
        assert r1.receipt_hash == r2.receipt_hash

    def test_hash_changes_when_status_added(self):
        r_none = _build_receipt()
        r_set = _build_receipt(monitor_verification_status="current")
        assert r_none.receipt_hash != r_set.receipt_hash

    def test_hash_changes_between_statuses(self):
        r_current = _build_receipt(monitor_verification_status="current")
        r_stale = _build_receipt(monitor_verification_status="stale")
        assert r_current.receipt_hash != r_stale.receipt_hash


class TestBackwardsCompatibility:
    """Pre-existing callers (no kwarg) keep working unchanged."""

    def test_construct_without_kwarg(self):
        receipt = TrustReceipt(
            receipt_id="rct-bc",
            decision_id="dec-bc",
            action_id="act-bc",
            trace_id="trc-bc",
            boundary_state=BoundaryState.approve,
            production_event=True,
            simulated=False,
            action_type="api_call",
            reason_code="ok",
            decision_outcome="allowed",
            generated_at="2026-05-18T00:00:00+00:00",
            artifact_content_hash="hash-bc",
        )
        assert receipt.monitor_verification_status is None
        assert receipt.reviewer_calibration_status is None

    def test_generate_without_kwarg(self):
        receipt = generate_trust_receipt(**_base_kwargs())
        assert receipt.monitor_verification_status is None
