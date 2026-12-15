"""
Tests for WQ-UNI-3255: Sovereignty/resource-pressure receipt posture hooks.

Covers:
- SovereigntyPosture enum values and members
- ResourcePressurePosture enum values and members
- build_sovereignty_kwargs with verified, unknown, violated, exception_approved, not_applicable
- build_resource_pressure_kwargs with normal, unknown, degraded, constrained, denied, emergency
- build_posture_kwargs combines both
- Unknown remains explicit, never upgraded
- Kwargs integrate with build_tca_receipt and generate_trust_receipt
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.decision_artifact.posture import (
    ResourcePressurePosture,
    SovereigntyPosture,
    build_posture_kwargs,
    build_resource_pressure_kwargs,
    build_sovereignty_kwargs,
)
from src.protocols.runtime.decision_artifact.trust_receipt import (
    BoundaryState,
    generate_trust_receipt,
)


# ---------------------------------------------------------------------------
# SovereigntyPosture enum tests
# ---------------------------------------------------------------------------

def test_sovereignty_all_values():
    assert SovereigntyPosture.verified.value == "verified"
    assert SovereigntyPosture.unknown.value == "unknown"
    assert SovereigntyPosture.violated.value == "violated"
    assert SovereigntyPosture.exception_approved.value == "exception_approved"
    assert SovereigntyPosture.not_applicable.value == "not_applicable"


def test_sovereignty_members_count():
    assert len(list(SovereigntyPosture)) == 5


def test_sovereignty_unknown_default():
    """Unknown must be explicit, never converted to compliant."""
    assert SovereigntyPosture.unknown.value == "unknown"
    assert SovereigntyPosture.unknown != SovereigntyPosture.verified


def test_sovereignty_is_str_enum():
    assert SovereigntyPosture.verified == "verified"
    assert SovereigntyPosture.unknown == "unknown"


# ---------------------------------------------------------------------------
# ResourcePressurePosture enum tests
# ---------------------------------------------------------------------------

def test_resource_pressure_all_values():
    assert ResourcePressurePosture.normal.value == "normal"
    assert ResourcePressurePosture.degraded.value == "degraded"
    assert ResourcePressurePosture.constrained.value == "constrained"
    assert ResourcePressurePosture.denied.value == "denied"
    assert ResourcePressurePosture.unknown.value == "unknown"
    assert ResourcePressurePosture.emergency.value == "emergency"


def test_resource_pressure_members_count():
    assert len(list(ResourcePressurePosture)) == 6


def test_resource_pressure_unknown_default():
    """Unknown must be explicit, never converted to normal."""
    assert ResourcePressurePosture.unknown.value == "unknown"
    assert ResourcePressurePosture.unknown != ResourcePressurePosture.normal


def test_resource_pressure_is_str_enum():
    assert ResourcePressurePosture.normal == "normal"
    assert ResourcePressurePosture.emergency == "emergency"


# ---------------------------------------------------------------------------
# build_sovereignty_kwargs tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "posture,expected",
    [
        (SovereigntyPosture.verified, "verified"),
        (SovereigntyPosture.unknown, "unknown"),
        (SovereigntyPosture.violated, "violated"),
        (SovereigntyPosture.exception_approved, "exception_approved"),
        (SovereigntyPosture.not_applicable, "not_applicable"),
    ],
    ids=[p.value for p in SovereigntyPosture],
)
def test_build_sovereignty_kwargs(posture, expected):
    kwargs = build_sovereignty_kwargs(posture)
    assert kwargs == {"sovereignty_status": expected}


# ---------------------------------------------------------------------------
# build_resource_pressure_kwargs tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "posture,expected",
    [
        (ResourcePressurePosture.normal, "normal"),
        (ResourcePressurePosture.degraded, "degraded"),
        (ResourcePressurePosture.constrained, "constrained"),
        (ResourcePressurePosture.denied, "denied"),
        (ResourcePressurePosture.unknown, "unknown"),
        (ResourcePressurePosture.emergency, "emergency"),
    ],
    ids=[p.value for p in ResourcePressurePosture],
)
def test_build_resource_pressure_kwargs(posture, expected):
    kwargs = build_resource_pressure_kwargs(posture)
    assert kwargs == {"resource_pressure_status": expected}


# ---------------------------------------------------------------------------
# build_posture_kwargs tests
# ---------------------------------------------------------------------------

def test_build_posture_kwargs_defaults_unknown():
    kwargs = build_posture_kwargs()
    assert kwargs == {
        "sovereignty_status": "unknown",
        "resource_pressure_status": "unknown",
    }


def test_build_posture_kwargs_custom():
    kwargs = build_posture_kwargs(
        sovereignty=SovereigntyPosture.verified,
        resource_pressure=ResourcePressurePosture.normal,
    )
    assert kwargs == {
        "sovereignty_status": "verified",
        "resource_pressure_status": "normal",
    }


def test_build_posture_kwargs_sovereignty_only():
    kwargs = build_posture_kwargs(sovereignty=SovereigntyPosture.violated)
    assert kwargs["sovereignty_status"] == "violated"
    assert kwargs["resource_pressure_status"] == "unknown"


def test_build_posture_kwargs_pressure_only():
    kwargs = build_posture_kwargs(
        resource_pressure=ResourcePressurePosture.emergency
    )
    assert kwargs["sovereignty_status"] == "unknown"
    assert kwargs["resource_pressure_status"] == "emergency"


# ---------------------------------------------------------------------------
# Integration tests: kwargs feed into generate_trust_receipt
# ---------------------------------------------------------------------------

def _sample_receipt(**extra_kwargs):
    base = {
        "receipt_id": "r-posture-1",
        "decision_id": "dec-posture-1",
        "action_id": "act-posture-1",
        "trace_id": "trace-posture-1",
        "boundary_state": BoundaryState.approve,
        "production_event": True,
        "simulated": False,
        "action_type": "test",
        "reason_code": "OK",
        "decision_outcome": "approved",
        "artifact_content_hash": "a" * 64,
    }
    base.update(extra_kwargs)
    return generate_trust_receipt(**base)


def test_receipt_default_sovereignty_unknown():
    """Default trust receipt has sovereignty_status='unknown'."""
    receipt = _sample_receipt()
    assert receipt.sovereignty_status == "unknown"


def test_receipt_default_resource_pressure_unknown():
    """Default trust receipt has resource_pressure_status='unknown'."""
    receipt = _sample_receipt()
    assert receipt.resource_pressure_status == "unknown"


def test_receipt_with_verified_sovereignty():
    kwargs = build_sovereignty_kwargs(SovereigntyPosture.verified)
    receipt = _sample_receipt(**kwargs)
    assert receipt.sovereignty_status == "verified"
    assert receipt.resource_pressure_status == "unknown"


def test_receipt_with_violated_sovereignty():
    kwargs = build_sovereignty_kwargs(SovereigntyPosture.violated)
    receipt = _sample_receipt(**kwargs)
    assert receipt.sovereignty_status == "violated"


def test_receipt_with_exception_approved_sovereignty():
    kwargs = build_sovereignty_kwargs(SovereigntyPosture.exception_approved)
    receipt = _sample_receipt(**kwargs)
    assert receipt.sovereignty_status == "exception_approved"


def test_receipt_with_not_applicable_sovereignty():
    kwargs = build_sovereignty_kwargs(SovereigntyPosture.not_applicable)
    receipt = _sample_receipt(**kwargs)
    assert receipt.sovereignty_status == "not_applicable"


def test_receipt_with_normal_resource_pressure():
    kwargs = build_resource_pressure_kwargs(ResourcePressurePosture.normal)
    receipt = _sample_receipt(**kwargs)
    assert receipt.resource_pressure_status == "normal"


def test_receipt_with_degraded_resource_pressure():
    kwargs = build_resource_pressure_kwargs(ResourcePressurePosture.degraded)
    receipt = _sample_receipt(**kwargs)
    assert receipt.resource_pressure_status == "degraded"


def test_receipt_with_constrained_resource_pressure():
    kwargs = build_resource_pressure_kwargs(ResourcePressurePosture.constrained)
    receipt = _sample_receipt(**kwargs)
    assert receipt.resource_pressure_status == "constrained"


def test_receipt_with_denied_resource_pressure():
    kwargs = build_resource_pressure_kwargs(ResourcePressurePosture.denied)
    receipt = _sample_receipt(**kwargs)
    assert receipt.resource_pressure_status == "denied"


def test_receipt_with_emergency_resource_pressure():
    kwargs = build_resource_pressure_kwargs(ResourcePressurePosture.emergency)
    receipt = _sample_receipt(**kwargs)
    assert receipt.resource_pressure_status == "emergency"


def test_receipt_with_combined_posture():
    kwargs = build_posture_kwargs(
        sovereignty=SovereigntyPosture.violated,
        resource_pressure=ResourcePressurePosture.denied,
    )
    receipt = _sample_receipt(**kwargs)
    assert receipt.sovereignty_status == "violated"
    assert receipt.resource_pressure_status == "denied"


def test_receipt_posture_round_trip_to_dict():
    kwargs = build_posture_kwargs(
        sovereignty=SovereigntyPosture.exception_approved,
        resource_pressure=ResourcePressurePosture.emergency,
    )
    receipt = _sample_receipt(**kwargs)
    d = receipt.to_dict()
    assert d["sovereignty_status"] == "exception_approved"
    assert d["resource_pressure_status"] == "emergency"


def test_receipt_posture_round_trip_for_export():
    kwargs = build_posture_kwargs(
        sovereignty=SovereigntyPosture.not_applicable,
        resource_pressure=ResourcePressurePosture.normal,
    )
    receipt = _sample_receipt(**kwargs)
    e = receipt.for_export()
    assert e["sovereignty_status"] == "not_applicable"
    assert e["resource_pressure_status"] == "normal"


def test_unknown_never_upgraded_in_dict():
    """Unknown sovereignty must remain unknown in dict output."""
    receipt = _sample_receipt()
    d = receipt.to_dict()
    assert d["sovereignty_status"] == "unknown"
    assert d["resource_pressure_status"] == "unknown"


def test_unknown_never_upgraded_in_export():
    """Unknown resource pressure must remain unknown in export output."""
    receipt = _sample_receipt()
    e = receipt.for_export()
    assert e["resource_pressure_status"] == "unknown"
    assert e["sovereignty_status"] == "unknown"
