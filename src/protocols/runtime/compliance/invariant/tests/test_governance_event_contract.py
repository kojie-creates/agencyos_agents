"""
Tests for GovernedEventContract — WQ-UNI-239 (GAP-207-2 CI gate foundation).

Covers:
  1. Gate rejects governance events missing actor_id with GovernanceEventContractError
  2. Gate rejects governance events with empty/invalid actor_id format
  3. Gate accepts governance events with valid actor_id
  4. Waiver registry allows time-limited exceptions
  5. Existing events without actor_id are not invalidated (retroactivity test)
  6. Non-governance events are not affected

Architect design: team/handoffs/WQ-UNI-239_architect_design.md
"""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.invariant.governance_event_contract import (
    ACTIVATION_DATE,
    GOVERNANCE_EVENT_CATEGORIES,
    GovernanceEventContractError,
    GovernedEventContract,
    WaiverEntry,
    WaiverRegistry,
    get_waiver_registry,
    UCL_GOV_001_VIOLATION,
)


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------

def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Tests: Gate rejects governance events missing actor_id
# ---------------------------------------------------------------------------

class TestMissingActorId:
    """Test that gate rejects governed events without actor_id."""

    @pytest.mark.parametrize("event_type", [
        "governance_decision",
        "enforcement_decision",
        "governance_incident",
        "ucl_control_violation",
        "sod_violation",
        "appeal_filed",
        "human_override",
        "override_applied",
    ])
    def test_rejects_missing_actor_id(self, event_type: str) -> None:
        """Gate rejects governed events missing actor_id."""
        contract = GovernedEventContract(activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        with pytest.raises(GovernanceEventContractError) as exc_info:
            contract.validate(event_type, payload={})
        assert exc_info.value.failure_mode == GovernanceEventContractError.MISSING_ACTOR_ID
        assert exc_info.value.event_type == event_type
        assert exc_info.value.violation_code == UCL_GOV_001_VIOLATION

    @pytest.mark.parametrize("event_type", [
        "governance_decision",
        "enforcement_decision",
        "governance_incident",
        "ucl_control_violation",
        "sod_violation",
    ])
    def test_rejects_none_actor_id(self, event_type: str) -> None:
        """Gate rejects governed events where actor_id is explicitly None."""
        contract = GovernedEventContract(activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        with pytest.raises(GovernanceEventContractError) as exc_info:
            contract.validate(event_type, payload={"actor_id": None})
        assert exc_info.value.failure_mode == GovernanceEventContractError.MISSING_ACTOR_ID

    def test_error_payload_contains_full_context(self) -> None:
        """Error includes event_type and payload for debugging."""
        contract = GovernedEventContract(activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        payload = {"control_id": "ucl_ctrl_001", "rule_id": "rule_abc"}
        with pytest.raises(GovernanceEventContractError) as exc_info:
            contract.validate("ucl_control_violation", payload=payload)
        assert exc_info.value.event_type == "ucl_control_violation"
        assert exc_info.value.payload == payload


# ---------------------------------------------------------------------------
# Tests: Gate rejects governance events with empty/invalid actor_id format
# ---------------------------------------------------------------------------

class TestInvalidActorIdFormat:
    """Test that gate rejects governed events with invalid actor_id format."""

    @pytest.mark.parametrize("event_type", [
        "governance_decision",
        "enforcement_decision",
        "governance_incident",
        "ucl_control_violation",
        "sod_violation",
        "appeal_filed",
        "human_override",
        "override_applied",
    ])
    def test_rejects_empty_string(self, event_type: str) -> None:
        """Gate rejects governed events with empty string actor_id."""
        contract = GovernedEventContract(activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        with pytest.raises(GovernanceEventContractError) as exc_info:
            contract.validate(event_type, payload={"actor_id": ""})
        assert exc_info.value.failure_mode == GovernanceEventContractError.INVALID_ACTOR_ID_FORMAT

    @pytest.mark.parametrize("event_type", [
        "governance_decision",
        "enforcement_decision",
        "governance_incident",
    ])
    def test_rejects_whitespace_only(self, event_type: str) -> None:
        """Gate rejects governed events with whitespace-only actor_id."""
        contract = GovernedEventContract(activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        with pytest.raises(GovernanceEventContractError) as exc_info:
            contract.validate(event_type, payload={"actor_id": "   "})
        assert exc_info.value.failure_mode == GovernanceEventContractError.INVALID_ACTOR_ID_FORMAT

    @pytest.mark.parametrize("event_type", [
        "governance_decision",
        "ucl_control_violation",
        "sod_violation",
    ])
    def test_rejects_non_string_actor_id(self, event_type: str) -> None:
        """Gate rejects governed events with non-string actor_id."""
        contract = GovernedEventContract(activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        with pytest.raises(GovernanceEventContractError) as exc_info:
            contract.validate(event_type, payload={"actor_id": 12345})
        assert exc_info.value.failure_mode == GovernanceEventContractError.INVALID_ACTOR_ID_FORMAT


# ---------------------------------------------------------------------------
# Tests: Gate accepts governance events with valid actor_id
# ---------------------------------------------------------------------------

class TestValidActorId:
    """Test that gate accepts governed events with valid actor_id."""

    @pytest.mark.parametrize("event_type", [
        "governance_decision",
        "enforcement_decision",
        "governance_incident",
        "ucl_control_violation",
        "sod_violation",
        "appeal_filed",
        "human_override",
        "override_applied",
    ])
    def test_accepts_valid_actor_id(self, event_type: str) -> None:
        """Gate accepts governed events with a non-empty actor_id string."""
        contract = GovernedEventContract(activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        # Should not raise
        contract.validate(event_type, payload={"actor_id": "user_123"})

    @pytest.mark.parametrize("event_type", [
        "governance_decision",
        "enforcement_decision",
    ])
    def test_accepts_actor_id_with_underscores_and_hyphens(self, event_type: str) -> None:
        """Gate accepts actor_ids with typical identifier characters."""
        contract = GovernedEventContract(activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        contract.validate(event_type, payload={"actor_id": "user-abc_123"})

    def test_accepts_actor_id_with_extras_in_payload(self) -> None:
        """Gate accepts valid actor_id even when payload has other fields."""
        contract = GovernedEventContract(activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        payload = {
            "actor_id": "user_123",
            "control_id": "ucl_ctrl_001",
            "rule_id": "rule_abc",
            "detected_at": "2026-04-20T10:00:00Z",
        }
        # Should not raise
        contract.validate("ucl_control_violation", payload=payload)


# ---------------------------------------------------------------------------
# Tests: Waiver registry allows time-limited exceptions
# ---------------------------------------------------------------------------

class TestWaiverRegistry:
    """Test the WaiverRegistry for time-limited exceptions."""

    def test_is_waived_returns_true_for_active_waiver(self) -> None:
        """is_waived returns True when event_type has an active waiver."""
        registry = WaiverRegistry()
        expires = datetime(2099, 12, 31, tzinfo=timezone.utc)  # Far future
        entry = WaiverEntry(
            event_type="governance_decision",
            reason="Test waiver",
            expires_at=expires,
            granted_by="architect",
            granted_at=datetime.now(timezone.utc),
        )
        registry.add_waiver(entry)
        assert registry.is_waived("governance_decision") is True

    def test_is_waived_returns_false_for_expired_waiver(self) -> None:
        """is_waived returns False when waiver has expired."""
        registry = WaiverRegistry()
        expired = datetime(2020, 1, 1, tzinfo=timezone.utc)  # In the past
        entry = WaiverEntry(
            event_type="governance_decision",
            reason="Expired waiver",
            expires_at=expired,
            granted_by="architect",
            granted_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
        )
        registry.add_waiver(entry)
        assert registry.is_waived("governance_decision") is False

    def test_is_waived_returns_false_for_unknown_event_type(self) -> None:
        """is_waived returns False when event_type has no waiver."""
        registry = WaiverRegistry()
        assert registry.is_waived("governance_decision") is False

    def test_clear_expired_removes_only_expired_entries(self) -> None:
        """clear_expired removes expired entries but not active ones."""
        registry = WaiverRegistry()
        now = datetime(2026, 4, 20, tzinfo=timezone.utc)

        # Expired entry
        expired_entry = WaiverEntry(
            event_type="governance_decision",
            reason="Expired",
            expires_at=datetime(2026, 4, 1, tzinfo=timezone.utc),
            granted_by="architect",
            granted_at=now,
        )
        # Active entry
        active_entry = WaiverEntry(
            event_type="enforcement_decision",
            reason="Active",
            expires_at=datetime(2099, 12, 31, tzinfo=timezone.utc),
            granted_by="architect",
            granted_at=now,
        )
        registry.add_waiver(expired_entry)
        registry.add_waiver(active_entry)

        removed = registry.clear_expired(now=now)
        assert removed == 1
        # Active entry still present
        assert registry.is_waived("enforcement_decision", now=now) is True
        # Expired entry gone
        assert registry.is_waived("governance_decision", now=now) is False

    def test_waiver_suppresses_error(self) -> None:
        """A valid waiver suppresses GovernanceEventContractError."""
        registry = WaiverRegistry()
        expires = datetime(2099, 12, 31, tzinfo=timezone.utc)
        entry = WaiverEntry(
            event_type="governance_decision",
            reason="Architect-approved test waiver",
            expires_at=expires,
            granted_by="architect",
            granted_at=datetime.now(timezone.utc),
        )
        registry.add_waiver(entry)

        contract = GovernedEventContract(
            waiver_registry=registry,
            activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        # Should NOT raise because waiver applies
        contract.validate(
            "governance_decision",
            payload={},  # Missing actor_id
            allow_waiver=True,
        )

    def test_waiver_requires_allow_waiver_flag(self) -> None:
        """Waiver only suppresses error when allow_waiver=True is passed."""
        registry = WaiverRegistry()
        expires = datetime(2099, 12, 31, tzinfo=timezone.utc)
        entry = WaiverEntry(
            event_type="governance_decision",
            reason="Architect-approved test waiver",
            expires_at=expires,
            granted_by="architect",
            granted_at=datetime.now(timezone.utc),
        )
        registry.add_waiver(entry)

        contract = GovernedEventContract(
            waiver_registry=registry,
            activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        # Without allow_waiver=True, the error is still raised
        with pytest.raises(GovernanceEventContractError):
            contract.validate(
                "governance_decision",
                payload={},  # Missing actor_id
                allow_waiver=False,  # Default
            )


# ---------------------------------------------------------------------------
# Tests: Retroactivity — existing events are not invalidated
# ---------------------------------------------------------------------------

class TestRetroactivity:
    """Test that gate does not apply retroactively to events before activation date."""

    def test_before_activation_date_passes(self) -> None:
        """Events before activation date are not validated."""
        before_activation = datetime(2026, 4, 19, 23, 59, 59, tzinfo=timezone.utc)
        contract = GovernedEventContract(activation_date=ACTIVATION_DATE)
        # Should not raise — before activation
        contract.validate(
            "governance_decision",
            payload={},  # Missing actor_id
            now=before_activation,
        )

    def test_at_activation_date_passes(self) -> None:
        """Exactly at activation date, events are not yet validated."""
        at_activation = datetime(2026, 4, 20, 0, 0, 0, tzinfo=timezone.utc)
        contract = GovernedEventContract(activation_date=ACTIVATION_DATE)
        # Should not raise — at activation boundary
        contract.validate(
            "governance_decision",
            payload={},  # Missing actor_id
            now=at_activation,
        )

    def test_after_activation_date_rejects(self) -> None:
        """Events after activation date are validated."""
        after_activation = datetime(2026, 4, 20, 0, 0, 1, tzinfo=timezone.utc)
        contract = GovernedEventContract(activation_date=ACTIVATION_DATE)
        with pytest.raises(GovernanceEventContractError):
            contract.validate(
                "governance_decision",
                payload={},  # Missing actor_id
                now=after_activation,
            )


# ---------------------------------------------------------------------------
# Tests: Non-governance events are not affected
# ---------------------------------------------------------------------------

class TestNonGovernedEvents:
    """Test that non-governance events bypass the gate."""

    @pytest.mark.parametrize("event_type", [
        # System events
        "state_snapshot",
        "system_log",
        "audit_export",
        "retention_deletion",
        # Metering events
        "metering_admission",
        "metering_enforcement",
        "metering_violation",
        # API events
        "api_submission_received",
        "api_auth_success",
        # Other non-governed types
        "rule_applied",
        "policy_enforced",
    ])
    def test_non_governed_events_bypass_gate(self, event_type: str) -> None:
        """Non-governance events are not subject to actor_id validation."""
        contract = GovernedEventContract(activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        # Should not raise — non-governed events bypass the gate
        contract.validate(event_type, payload={})


# ---------------------------------------------------------------------------
# Tests: EventType category mapping
# ---------------------------------------------------------------------------

class TestEventTypeCategoryMapping:
    """Test that event_type category is correctly determined."""

    @pytest.mark.parametrize("event_type", [
        "governance_decision",
        "enforcement_decision",
    ])
    def test_decision_category_is_governed(self, event_type: str) -> None:
        """Decision-category events are governed."""
        contract = GovernedEventContract(activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        with pytest.raises(GovernanceEventContractError):
            contract.validate(event_type, payload={})

    @pytest.mark.parametrize("event_type", [
        "human_override",
        "override_applied",
    ])
    def test_override_category_is_governed(self, event_type: str) -> None:
        """Override-category events are governed."""
        contract = GovernedEventContract(activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        with pytest.raises(GovernanceEventContractError):
            contract.validate(event_type, payload={})

    @pytest.mark.parametrize("event_type", [
        "ucl_control_violation",
        "sod_violation",
        "appeal_filed",
    ])
    def test_violation_category_events(self, event_type: str) -> None:
        """Violation-category events in GOVERNANCE_EVENT_CATEGORIES are governed."""
        contract = GovernedEventContract(activation_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        # With valid actor_id, should pass
        contract.validate(event_type, payload={"actor_id": "user_123"})
        # Without actor_id, should fail
        with pytest.raises(GovernanceEventContractError):
            contract.validate(event_type, payload={})


# ---------------------------------------------------------------------------
# Tests: Module-level singleton
# ---------------------------------------------------------------------------

class TestModuleSingleton:
    """Test module-level get_contract() singleton."""

    def test_get_contract_returns_same_instance(self) -> None:
        """get_contract() returns the same instance on repeated calls."""
        from src.protocols.runtime.compliance.invariant.governance_event_contract import get_contract

        c1 = get_contract()
        c2 = get_contract()
        assert c1 is c2

    def test_get_waiver_registry_returns_singleton(self) -> None:
        """get_waiver_registry() returns the same instance on repeated calls."""
        r1 = get_waiver_registry()
        r2 = get_waiver_registry()
        assert r1 is r2