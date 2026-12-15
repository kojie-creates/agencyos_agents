"""Tests for EidasAdmissionGate audit surface registration — WQ-UNI-NEW-A."""
from src.protocols.runtime.compliance.audit_surface_registry import (
    is_registered,
    get_active_surfaces,
    MUST_LOG_SURFACES,
)


def test_eidas_gate_is_registered():
    assert is_registered("eidas_admission_gate.EidasAdmissionGate") is True


def test_eidas_gate_is_active():
    active_ids = {s.surface_id for s in get_active_surfaces()}
    assert "eidas_admission_gate.EidasAdmissionGate" in active_ids


def test_eidas_gate_required_event_type():
    entry = next(
        s for s in MUST_LOG_SURFACES
        if s.surface_id == "eidas_admission_gate.EidasAdmissionGate"
    )
    assert entry.required_event_type == "ucl_control_violation"
    assert entry.surface_type == "emitter"
