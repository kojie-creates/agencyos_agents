"""WQ-UNI-3110 — orchestration_event registration + payload tests."""

from __future__ import annotations

from src.protocols.runtime.compliance.orchestrator import orchestration_event as oe
from src.protocols.runtime.compliance.orchestrator.orchestration_event import (
    ORCHESTRATION_EVENT_TYPE,
    UCL_050_CONTROL_ID,
    build_orchestration_event_payload,
    register_orchestration_event_type,
)


def test_register_event_type_idempotent_and_only_once(monkeypatch):
    # Force re-registration regardless of prior test order.
    monkeypatch.setattr(oe, "_REGISTRATION_DONE", False)
    register_orchestration_event_type()
    register_orchestration_event_type()  # idempotent

    from src.protocols.runtime.diagnostics import causal_trace as ct
    assert ORCHESTRATION_EVENT_TYPE in ct.EVENT_TYPES

    from src.protocols.runtime.compliance.invariant import ucl_criticality_registry as ucr
    assert UCL_050_CONTROL_ID in ucr._REGISTRY_INDEX
    entry = ucr._REGISTRY_INDEX[UCL_050_CONTROL_ID]
    assert entry.tier is ucr.CriticalityTier.T2
    assert entry.exception_eligible is True


def test_register_short_circuits_when_done(monkeypatch):
    monkeypatch.setattr(oe, "_REGISTRATION_DONE", True)
    # Should be a no-op even if causal_trace is reset; we just confirm no raise.
    register_orchestration_event_type()


def test_build_payload_shape():
    aggregated = {"overall_state": "allowed", "blocked_by": []}
    payload = build_orchestration_event_payload(
        aggregated=aggregated,
        tenant_id="ida-nz",
        selected_framework_ids=("gdpr_art22",),
    )
    assert payload["tenant_id"] == "ida-nz"
    assert payload["selected_framework_ids"] == ["gdpr_art22"]
    assert payload["aggregated"]["overall_state"] == "allowed"
