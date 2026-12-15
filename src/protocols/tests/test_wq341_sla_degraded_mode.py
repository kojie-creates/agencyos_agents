"""
Tests for WQ-341: SLA Definition & Degraded Mode Behavior.

Validates that:
- SLA tier is correctly derived from active degraded modes
- All four DegradedMode values are defined and enumerable
- SystemStatus.to_dict() produces a serialisable representation
- get_system_status() surfaces a user-readable message in every tier
- System is operational for FULL and DEGRADED; not operational for UNAVAILABLE
"""

import pytest
from src.protocols.runtime.availability.sla import (
    SLATier,
    DegradedMode,
    SystemStatus,
    get_system_status,
)


class TestSLATier:
    def test_full_tier_string_value(self):
        assert SLATier.FULL.value == "full"

    def test_degraded_tier_string_value(self):
        assert SLATier.DEGRADED.value == "degraded"

    def test_unavailable_tier_string_value(self):
        assert SLATier.UNAVAILABLE.value == "unavailable"


class TestDegradedModes:
    def test_all_four_modes_defined(self):
        modes = {m.value for m in DegradedMode}
        assert modes == {
            "memory_unavailable",
            "profile_unavailable",
            "governance_readonly",
            "execution_suspended",
        }


class TestGetSystemStatus:
    def test_no_modes_yields_full_tier(self):
        status = get_system_status()
        assert status.tier is SLATier.FULL
        assert status.active_degraded_modes == frozenset()

    def test_empty_frozenset_yields_full_tier(self):
        status = get_system_status(frozenset())
        assert status.tier is SLATier.FULL

    def test_memory_unavailable_yields_degraded(self):
        status = get_system_status(frozenset({DegradedMode.MEMORY_UNAVAILABLE}))
        assert status.tier is SLATier.DEGRADED

    def test_profile_unavailable_yields_degraded(self):
        status = get_system_status(frozenset({DegradedMode.PROFILE_UNAVAILABLE}))
        assert status.tier is SLATier.DEGRADED

    def test_governance_readonly_yields_degraded(self):
        status = get_system_status(frozenset({DegradedMode.GOVERNANCE_READONLY}))
        assert status.tier is SLATier.DEGRADED

    def test_execution_suspended_yields_unavailable(self):
        status = get_system_status(frozenset({DegradedMode.EXECUTION_SUSPENDED}))
        assert status.tier is SLATier.UNAVAILABLE

    def test_execution_suspended_with_other_modes_yields_unavailable(self):
        modes = frozenset({DegradedMode.EXECUTION_SUSPENDED, DegradedMode.MEMORY_UNAVAILABLE})
        status = get_system_status(modes)
        assert status.tier is SLATier.UNAVAILABLE

    def test_multiple_non_suspended_modes_yield_degraded(self):
        modes = frozenset({DegradedMode.MEMORY_UNAVAILABLE, DegradedMode.PROFILE_UNAVAILABLE})
        status = get_system_status(modes)
        assert status.tier is SLATier.DEGRADED

    def test_active_modes_preserved_on_status(self):
        modes = frozenset({DegradedMode.GOVERNANCE_READONLY})
        status = get_system_status(modes)
        assert status.active_degraded_modes == modes


class TestSystemStatusOperational:
    def test_full_is_operational(self):
        status = get_system_status()
        assert status.is_operational() is True

    def test_degraded_is_operational(self):
        status = get_system_status(frozenset({DegradedMode.MEMORY_UNAVAILABLE}))
        assert status.is_operational() is True

    def test_unavailable_is_not_operational(self):
        status = get_system_status(frozenset({DegradedMode.EXECUTION_SUSPENDED}))
        assert status.is_operational() is False


class TestSystemStatusUserMessage:
    def test_full_message_present(self):
        status = get_system_status()
        assert status.user_message
        assert "operational" in status.user_message.lower()

    def test_degraded_message_mentions_degraded(self):
        status = get_system_status(frozenset({DegradedMode.MEMORY_UNAVAILABLE}))
        assert "degraded" in status.user_message.lower()

    def test_degraded_message_includes_mode_description(self):
        status = get_system_status(frozenset({DegradedMode.MEMORY_UNAVAILABLE}))
        assert "memory" in status.user_message.lower()

    def test_unavailable_message_indicates_unavailability(self):
        status = get_system_status(frozenset({DegradedMode.EXECUTION_SUSPENDED}))
        assert "unavailable" in status.user_message.lower()

    def test_all_active_modes_described_in_message(self):
        modes = frozenset({
            DegradedMode.MEMORY_UNAVAILABLE,
            DegradedMode.GOVERNANCE_READONLY,
        })
        status = get_system_status(modes)
        assert "memory" in status.user_message.lower()
        assert "governance" in status.user_message.lower()


class TestSystemStatusToDict:
    def test_to_dict_has_required_keys(self):
        status = get_system_status()
        d = status.to_dict()
        assert set(d.keys()) == {"tier", "active_degraded_modes", "user_message", "operational"}

    def test_to_dict_tier_is_string(self):
        status = get_system_status()
        d = status.to_dict()
        assert isinstance(d["tier"], str)

    def test_to_dict_active_modes_is_list(self):
        status = get_system_status()
        d = status.to_dict()
        assert isinstance(d["active_degraded_modes"], list)

    def test_to_dict_full_operational_true(self):
        status = get_system_status()
        assert status.to_dict()["operational"] is True

    def test_to_dict_unavailable_operational_false(self):
        status = get_system_status(frozenset({DegradedMode.EXECUTION_SUSPENDED}))
        assert status.to_dict()["operational"] is False

    def test_to_dict_degraded_modes_sorted(self):
        modes = frozenset({DegradedMode.PROFILE_UNAVAILABLE, DegradedMode.MEMORY_UNAVAILABLE})
        status = get_system_status(modes)
        d = status.to_dict()
        assert d["active_degraded_modes"] == sorted(d["active_degraded_modes"])
