"""Tests for runtime.availability.capability -- WQ-UNI-3507."""

import pytest
from src.protocols.runtime.availability.capability import (
    CapabilityState,
    capability_state_from_string,
)


class TestCapabilityState:
    def test_not_implemented_cannot_serve(self):
        assert CapabilityState.NOT_IMPLEMENTED.can_serve() is False

    def test_available_can_serve(self):
        assert CapabilityState.AVAILABLE.can_serve() is True

    def test_degraded_can_serve(self):
        assert CapabilityState.DEGRADED.can_serve() is True

    def test_unavailable_cannot_serve(self):
        assert CapabilityState.UNAVAILABLE.can_serve() is False

    def test_not_implemented_is_terminal(self):
        assert CapabilityState.NOT_IMPLEMENTED.is_terminal() is True

    def test_available_is_not_terminal(self):
        assert CapabilityState.AVAILABLE.is_terminal() is False

    def test_degraded_is_not_terminal(self):
        assert CapabilityState.DEGRADED.is_terminal() is False

    def test_unavailable_is_not_terminal(self):
        assert CapabilityState.UNAVAILABLE.is_terminal() is False

    def test_not_implemented_distinct_from_unavailable(self):
        assert CapabilityState.NOT_IMPLEMENTED != CapabilityState.UNAVAILABLE

    def test_not_implemented_distinct_from_degraded(self):
        assert CapabilityState.NOT_IMPLEMENTED != CapabilityState.DEGRADED

    def test_str_values(self):
        assert CapabilityState.NOT_IMPLEMENTED.value == "not_implemented"
        assert CapabilityState.AVAILABLE.value == "available"
        assert CapabilityState.DEGRADED.value == "degraded"
        assert CapabilityState.UNAVAILABLE.value == "unavailable"


class TestCapabilityStateFromString:
    def test_known_values(self):
        assert capability_state_from_string("available") == CapabilityState.AVAILABLE
        assert capability_state_from_string("degraded") == CapabilityState.DEGRADED
        assert capability_state_from_string("unavailable") == CapabilityState.UNAVAILABLE
        assert capability_state_from_string("not_implemented") == CapabilityState.NOT_IMPLEMENTED

    def test_unknown_defaults_to_not_implemented(self):
        """Safe refusal: unknown string -> NOT_IMPLEMENTED, never silently
        assumes available."""
        assert capability_state_from_string("bogus") == CapabilityState.NOT_IMPLEMENTED
        assert capability_state_from_string("") == CapabilityState.NOT_IMPLEMENTED

    def test_empty_string_not_available(self):
        """Empty string must NOT map to AVAILABLE."""
        result = capability_state_from_string("")
        assert result != CapabilityState.AVAILABLE
        assert result == CapabilityState.NOT_IMPLEMENTED
