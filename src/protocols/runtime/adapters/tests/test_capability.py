"""Tests for runtime.adapters.capability -- WQ-UNI-3506."""

import pytest
from src.protocols.runtime.adapters.capability import (
    AdapterCapability,
    CapabilityFlag,
    capability_flag_from_string,
)
from src.protocols.runtime.availability.capability import CapabilityState


class TestCapabilityFlag:
    def test_supported_can_serve(self):
        assert CapabilityFlag.SUPPORTED.can_serve() is True

    def test_degraded_can_serve(self):
        assert CapabilityFlag.DEGRADED.can_serve() is True

    def test_unavailable_cannot_serve(self):
        assert CapabilityFlag.UNAVAILABLE.can_serve() is False

    def test_blocked_cannot_serve(self):
        assert CapabilityFlag.BLOCKED.can_serve() is False

    def test_not_implemented_cannot_serve(self):
        assert CapabilityFlag.NOT_IMPLEMENTED.can_serve() is False

    def test_str_values(self):
        assert CapabilityFlag.SUPPORTED.value == "supported"
        assert CapabilityFlag.DEGRADED.value == "degraded"
        assert CapabilityFlag.UNAVAILABLE.value == "unavailable"
        assert CapabilityFlag.BLOCKED.value == "blocked"
        assert CapabilityFlag.NOT_IMPLEMENTED.value == "not_implemented"


class TestCapabilityFlagToCapabilityState:
    """Verify alignment with WQ-UNI-3507 CapabilityState."""

    def test_supported_maps_to_available(self):
        assert CapabilityFlag.SUPPORTED.to_capability_state() == CapabilityState.AVAILABLE

    def test_degraded_maps_to_degraded(self):
        assert CapabilityFlag.DEGRADED.to_capability_state() == CapabilityState.DEGRADED

    def test_unavailable_maps_to_unavailable(self):
        assert CapabilityFlag.UNAVAILABLE.to_capability_state() == CapabilityState.UNAVAILABLE

    def test_blocked_maps_to_unavailable(self):
        assert CapabilityFlag.BLOCKED.to_capability_state() == CapabilityState.UNAVAILABLE

    def test_not_implemented_maps_to_not_implemented(self):
        assert CapabilityFlag.NOT_IMPLEMENTED.to_capability_state() == CapabilityState.NOT_IMPLEMENTED


class TestCapabilityFlagFromString:
    def test_known_values(self):
        assert capability_flag_from_string("supported") == CapabilityFlag.SUPPORTED
        assert capability_flag_from_string("degraded") == CapabilityFlag.DEGRADED
        assert capability_flag_from_string("unavailable") == CapabilityFlag.UNAVAILABLE
        assert capability_flag_from_string("blocked") == CapabilityFlag.BLOCKED
        assert capability_flag_from_string("not_implemented") == CapabilityFlag.NOT_IMPLEMENTED

    def test_unknown_defaults_to_not_implemented(self):
        assert capability_flag_from_string("bogus") == CapabilityFlag.NOT_IMPLEMENTED

    def test_empty_string_not_supported(self):
        result = capability_flag_from_string("")
        assert result != CapabilityFlag.SUPPORTED
        assert result == CapabilityFlag.NOT_IMPLEMENTED


class TestAdapterCapability:
    def test_to_dict(self):
        cap = AdapterCapability(
            adapter_id="test_adapter",
            capability=CapabilityFlag.SUPPORTED,
            detail=None,
            checked_at="2026-05-22T00:00:00Z",
        )
        d = cap.to_dict()
        assert d["adapter_id"] == "test_adapter"
        assert d["capability"] == "supported"
        assert d["detail"] is None
        assert d["checked_at"] == "2026-05-22T00:00:00Z"

    def test_blocked_with_detail(self):
        cap = AdapterCapability(
            adapter_id="blocked_adapter",
            capability=CapabilityFlag.BLOCKED,
            detail="Credentials expired",
            checked_at="2026-05-22T00:00:00Z",
        )
        assert cap.capability == CapabilityFlag.BLOCKED
        assert cap.detail == "Credentials expired"

    def test_not_implemented_with_detail(self):
        cap = AdapterCapability(
            adapter_id="nonexistent",
            capability=CapabilityFlag.NOT_IMPLEMENTED,
            detail="GCP integration not yet implemented",
            checked_at="2026-05-22T00:00:00Z",
        )
        assert cap.capability == CapabilityFlag.NOT_IMPLEMENTED
        assert cap.detail == "GCP integration not yet implemented"
