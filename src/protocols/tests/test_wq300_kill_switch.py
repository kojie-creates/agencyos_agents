"""WQ-300: Emergency Shutdown / Kill Switch — QA tests.

Validates:
- System can be halted globally or selectively (scope model)
- Shutdown prevents new execution (is_active returns True)
- Shutdown events are auditable (KillSwitchEvent append-only log)
- Recovery path exists (deactivate restores is_active=False)
- Reason is required for activation and deactivation
- Historical data is unaffected (store records state, never deletes data)
- Global kill switch blocks all is_active() checks regardless of scope
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.protocols.runtime.governance.kill_switch import (
    KillSwitch,
    KillSwitchEvent,
    KillSwitchStore,
)


# ---------------------------------------------------------------------------
# Activation
# ---------------------------------------------------------------------------

class TestKillSwitchActivation:
    def test_global_activation(self):
        store = KillSwitchStore()
        event = store.activate("global", "admin-001", "Emergency: runaway loop detected")
        assert event.action == "activate"
        assert event.scope == "global"
        assert event.actor_id == "admin-001"

    def test_scoped_activation_workflow(self):
        store = KillSwitchStore()
        store.activate("workflow:wf-001", "admin-001", "Malfunction in workflow")
        assert store.is_active("workflow:wf-001") is True

    def test_scoped_activation_does_not_affect_other_scopes(self):
        store = KillSwitchStore()
        store.activate("workflow:wf-001", "admin-001", "Reason")
        assert store.is_active("workflow:wf-002") is False

    def test_activation_requires_reason(self):
        store = KillSwitchStore()
        with pytest.raises(ValueError, match="reason"):
            store.activate("global", "admin-001", "")

    def test_activation_requires_non_whitespace_reason(self):
        store = KillSwitchStore()
        with pytest.raises(ValueError, match="reason"):
            store.activate("global", "admin-001", "   ")

    def test_is_active_returns_true_after_activation(self):
        store = KillSwitchStore()
        store.activate("global", "admin-001", "Regulatory requirement")
        assert store.is_active("global") is True

    def test_global_activation_blocks_all_scope_checks(self):
        """When global is active, is_active() returns True for any scope."""
        store = KillSwitchStore()
        store.activate("global", "admin-001", "System-wide emergency")
        assert store.is_active("workflow:wf-001") is True
        assert store.is_active("org:org-001") is True
        assert store.is_active("any_scope") is True

    def test_state_records_activation_metadata(self):
        store = KillSwitchStore()
        store.activate("global", "admin-001", "Test reason")
        state = store.get_state("global")
        assert state is not None
        assert state.activated is True
        assert state.activated_by == "admin-001"
        assert state.reason == "Test reason"
        assert state.activated_at is not None


# ---------------------------------------------------------------------------
# Deactivation (recovery)
# ---------------------------------------------------------------------------

class TestKillSwitchDeactivation:
    def test_deactivation_restores_is_active_false(self):
        store = KillSwitchStore()
        store.activate("global", "admin-001", "Emergency")
        assert store.is_active("global") is True
        store.deactivate("global", "admin-002", "Emergency resolved")
        assert store.is_active("global") is False

    def test_deactivation_requires_reason(self):
        store = KillSwitchStore()
        store.activate("global", "admin-001", "Emergency")
        with pytest.raises(ValueError, match="reason"):
            store.deactivate("global", "admin-002", "")

    def test_deactivation_on_inactive_scope_raises(self):
        store = KillSwitchStore()
        with pytest.raises(ValueError):
            store.deactivate("global", "admin-001", "Not active")

    def test_deactivation_records_deactivated_by(self):
        store = KillSwitchStore()
        store.activate("global", "admin-001", "Emergency")
        store.deactivate("global", "admin-002", "Resolved")
        state = store.get_state("global")
        assert state.deactivated_by == "admin-002"
        assert state.deactivated_at is not None

    def test_reactivation_after_deactivation(self):
        """Kill switch can be reactivated after deactivation."""
        store = KillSwitchStore()
        store.activate("global", "admin-001", "Emergency 1")
        store.deactivate("global", "admin-001", "Resolved 1")
        store.activate("global", "admin-001", "Emergency 2")
        assert store.is_active("global") is True


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------

class TestKillSwitchAuditLog:
    def test_activation_appends_event(self):
        store = KillSwitchStore()
        store.activate("global", "admin-001", "Emergency")
        events = store.get_events("global")
        assert len(events) == 1
        assert events[0].action == "activate"

    def test_deactivation_appends_event(self):
        store = KillSwitchStore()
        store.activate("global", "admin-001", "Emergency")
        store.deactivate("global", "admin-002", "Resolved")
        events = store.get_events("global")
        assert len(events) == 2
        assert events[0].action == "activate"
        assert events[1].action == "deactivate"

    def test_events_are_frozen(self):
        store = KillSwitchStore()
        store.activate("global", "admin-001", "Emergency")
        events = store.get_events("global")
        event = events[0]
        with pytest.raises((AttributeError, TypeError)):
            event.action = "modified"  # type: ignore[misc]

    def test_events_filtered_by_scope(self):
        store = KillSwitchStore()
        store.activate("global", "admin-001", "Emergency")
        store.activate("workflow:wf-001", "admin-001", "Workflow issue")
        global_events = store.get_events("global")
        wf_events = store.get_events("workflow:wf-001")
        assert len(global_events) == 1
        assert len(wf_events) == 1

    def test_event_to_dict_has_required_keys(self):
        store = KillSwitchStore()
        store.activate("global", "admin-001", "Emergency")
        event = store.get_events("global")[0]
        d = event.to_dict()
        for key in ["event_id", "switch_id", "scope", "action",
                    "actor_id", "reason", "timestamp"]:
            assert key in d

    def test_event_id_prefix(self):
        store = KillSwitchStore()
        store.activate("global", "admin-001", "Emergency")
        event = store.get_events()[0]
        assert event.event_id.startswith("kse_")


# ---------------------------------------------------------------------------
# KillSwitch serialization
# ---------------------------------------------------------------------------

class TestKillSwitchSerialization:
    def test_to_dict_has_required_keys(self):
        store = KillSwitchStore()
        store.activate("global", "admin-001", "Emergency")
        state = store.get_state("global")
        d = state.to_dict()
        for key in ["switch_id", "scope", "activated", "activated_by",
                    "activated_at", "reason", "deactivated_by", "deactivated_at"]:
            assert key in d


# ---------------------------------------------------------------------------
# list_active_scopes
# ---------------------------------------------------------------------------

class TestListActiveScopes:
    def test_empty_initially(self):
        store = KillSwitchStore()
        assert store.list_active_scopes() == []

    def test_includes_activated_scope(self):
        store = KillSwitchStore()
        store.activate("workflow:wf-001", "admin-001", "Reason")
        assert "workflow:wf-001" in store.list_active_scopes()

    def test_excludes_deactivated_scope(self):
        store = KillSwitchStore()
        store.activate("workflow:wf-001", "admin-001", "Reason")
        store.deactivate("workflow:wf-001", "admin-001", "Resolved")
        assert "workflow:wf-001" not in store.list_active_scopes()
