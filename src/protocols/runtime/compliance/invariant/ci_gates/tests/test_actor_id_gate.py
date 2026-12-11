"""
Tests for ActorIdGate — WQ-UNI-239 (GAP-207-2 CI gate foundation).

Covers all six invariants:
  1. Gate rejects governance events missing actor_id with GovernanceEventContractError
  2. Gate rejects governance events with empty/invalid actor_id format
  3. Gate accepts governance events with valid actor_id
  4. Waiver registry allows time-limited exceptions
  5. Existing events without actor_id are not invalidated (retroactivity test)
  6. Non-governance events are not affected

Architect design: team/handoffs/WQ-UNI-239_architect_design.md

Relationship to WQ-UNI-185:
  This ticket (WQ-UNI-239) establishes the ci_gates/ directory structure
  and ActorIdGate as the FOUNDATION. WQ-UNI-185 will add additional gates
  under ci_gates/ in future tickets. This ticket does not complete WQ-UNI-185 —
  it creates the infrastructure WQ-UNI-185 will use.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.invariant.ci_gates.actor_id_gate import ActorIdGate
from src.protocols.runtime.compliance.invariant.governance_event_contract import (
    ACTIVATION_DATE,
    GovernanceEventContractError,
    GovernedEventContract,
    WaiverEntry,
    WaiverRegistry,
)


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------

def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Invariant 1: Gate rejects governance events missing actor_id
# ---------------------------------------------------------------------------

class TestActorIdGateRejectsMissingActorId:
    """Invariant 1: Gate rejects governed events without actor_id."""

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
    def test_rejects_governed_event_missing_actor_id(self, event_type: str) -> None:
        """ActorIdGate rejects governed events missing actor_id."""
        gate = ActorIdGate()
        with pytest.raises(GovernanceEventContractError) as exc_info:
            gate.check(event_type, payload={})
        assert exc_info.value.failure_mode == GovernanceEventContractError.MISSING_ACTOR_ID

    @pytest.mark.parametrize("event_type", [
        "governance_decision",
        "enforcement_decision",
        "governance_incident",
        "ucl_control_violation",
        "sod_violation",
    ])
    def test_rejects_none_actor_id(self, event_type: str) -> None:
        """ActorIdGate rejects governed events with actor_id=None."""
        gate = ActorIdGate()
        with pytest.raises(GovernanceEventContractError) as exc_info:
            gate.check(event_type, payload={"actor_id": None})
        assert exc_info.value.failure_mode == GovernanceEventContractError.MISSING_ACTOR_ID


# ---------------------------------------------------------------------------
# Invariant 2: Gate rejects governance events with empty/invalid actor_id format
# ---------------------------------------------------------------------------

class TestActorIdGateRejectsInvalidFormat:
    """Invariant 2: Gate rejects governed events with invalid actor_id format."""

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
        """ActorIdGate rejects governed events with empty string actor_id."""
        gate = ActorIdGate()
        with pytest.raises(GovernanceEventContractError) as exc_info:
            gate.check(event_type, payload={"actor_id": ""})
        assert exc_info.value.failure_mode == GovernanceEventContractError.INVALID_ACTOR_ID_FORMAT

    @pytest.mark.parametrize("event_type", [
        "governance_decision",
        "enforcement_decision",
        "governance_incident",
    ])
    def test_rejects_whitespace_only(self, event_type: str) -> None:
        """ActorIdGate rejects governed events with whitespace-only actor_id."""
        gate = ActorIdGate()
        with pytest.raises(GovernanceEventContractError) as exc_info:
            gate.check(event_type, payload={"actor_id": "   "})
        assert exc_info.value.failure_mode == GovernanceEventContractError.INVALID_ACTOR_ID_FORMAT

    @pytest.mark.parametrize("event_type", [
        "governance_decision",
        "ucl_control_violation",
        "sod_violation",
    ])
    def test_rejects_non_string_actor_id(self, event_type: str) -> None:
        """ActorIdGate rejects governed events with non-string actor_id."""
        gate = ActorIdGate()
        with pytest.raises(GovernanceEventContractError) as exc_info:
            gate.check(event_type, payload={"actor_id": 12345})
        assert exc_info.value.failure_mode == GovernanceEventContractError.INVALID_ACTOR_ID_FORMAT


# ---------------------------------------------------------------------------
# Invariant 3: Gate accepts governance events with valid actor_id
# ---------------------------------------------------------------------------

class TestActorIdGateAcceptsValidActorId:
    """Invariant 3: Gate accepts governed events with valid actor_id."""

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
        """ActorIdGate accepts governed events with non-empty actor_id."""
        gate = ActorIdGate()
        # Should not raise
        gate.check(event_type, payload={"actor_id": "user_123"})

    @pytest.mark.parametrize("event_type", [
        "governance_decision",
        "enforcement_decision",
    ])
    def test_accepts_actor_id_with_underscores_and_hyphens(self, event_type: str) -> None:
        """ActorIdGate accepts actor_ids with typical identifier characters."""
        gate = ActorIdGate()
        gate.check(event_type, payload={"actor_id": "user-abc_123"})

    def test_accepts_with_additional_payload_fields(self) -> None:
        """ActorIdGate accepts valid actor_id even with other fields in payload."""
        gate = ActorIdGate()
        payload = {
            "actor_id": "user_123",
            "control_id": "ucl_ctrl_001",
            "rule_id": "rule_abc",
        }
        # Should not raise
        gate.check("ucl_control_violation", payload=payload)


# ---------------------------------------------------------------------------
# Invariant 4: Waiver registry allows time-limited exceptions
# ---------------------------------------------------------------------------

class TestActorIdGateWaiverRegistry:
    """Invariant 4: Waiver registry allows time-limited exceptions."""

    def test_waiver_suppresses_missing_actor_id_error(self) -> None:
        """Active waiver suppresses MISSING_ACTOR_ID error."""
        registry = WaiverRegistry()
        entry = WaiverEntry(
            event_type="governance_decision",
            reason="Architect-approved test",
            expires_at=datetime(2099, 12, 31, tzinfo=timezone.utc),
            granted_by="architect",
            granted_at=datetime.now(timezone.utc),
        )
        registry.add_waiver(entry)

        gate = ActorIdGate(waiver_registry=registry)
        # Should NOT raise due to active waiver
        gate.check(
            "governance_decision",
            payload={},  # Missing actor_id
            allow_waiver=True,
        )

    def test_waiver_suppresses_empty_actor_id_error(self) -> None:
        """Active waiver suppresses INVALID_ACTOR_ID_FORMAT error for empty string."""
        registry = WaiverRegistry()
        entry = WaiverEntry(
            event_type="ucl_control_violation",
            reason="Architect-approved test",
            expires_at=datetime(2099, 12, 31, tzinfo=timezone.utc),
            granted_by="architect",
            granted_at=datetime.now(timezone.utc),
        )
        registry.add_waiver(entry)

        gate = ActorIdGate(waiver_registry=registry)
        # Should NOT raise due to active waiver
        gate.check(
            "ucl_control_violation",
            payload={"actor_id": ""},
            allow_waiver=True,
        )

    def test_waiver_requires_allow_waiver_flag(self) -> None:
        """Waiver only suppresses error when allow_waiver=True is explicitly passed."""
        registry = WaiverRegistry()
        entry = WaiverEntry(
            event_type="governance_decision",
            reason="Architect-approved test",
            expires_at=datetime(2099, 12, 31, tzinfo=timezone.utc),
            granted_by="architect",
            granted_at=datetime.now(timezone.utc),
        )
        registry.add_waiver(entry)

        gate = ActorIdGate()
        # Without allow_waiver=True, error is still raised
        with pytest.raises(GovernanceEventContractError):
            gate.check(
                "governance_decision",
                payload={},
                allow_waiver=False,
            )

    def test_expired_waiver_does_not_suppress(self) -> None:
        """Expired waiver does not suppress errors."""
        registry = WaiverRegistry()
        entry = WaiverEntry(
            event_type="governance_decision",
            reason="Expired waiver",
            expires_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
            granted_by="architect",
            granted_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
        )
        registry.add_waiver(entry)

        gate = ActorIdGate()
        with pytest.raises(GovernanceEventContractError):
            gate.check(
                "governance_decision",
                payload={},
                allow_waiver=True,
            )


# ---------------------------------------------------------------------------
# Invariant 5: Existing events without actor_id are not invalidated (retroactivity)
# ---------------------------------------------------------------------------

class TestActorIdGateRetroactivity:
    """Invariant 5: Gate does not apply retroactively to events before activation."""

    def test_before_activation_date_passes(self) -> None:
        """Events before activation date bypass validation."""
        before_activation = datetime(2026, 4, 19, 23, 59, 59, tzinfo=timezone.utc)
        gate = ActorIdGate()
        # Should NOT raise — before activation date
        gate.check(
            "governance_decision",
            payload={},  # Missing actor_id
            now=before_activation,
        )

    def test_at_activation_date_passes(self) -> None:
        """Exactly at activation date, events bypass validation."""
        at_activation = datetime(2026, 4, 20, 0, 0, 0, tzinfo=timezone.utc)
        gate = ActorIdGate()
        # Should NOT raise — at activation boundary
        gate.check(
            "governance_decision",
            payload={},
            now=at_activation,
        )

    def test_after_activation_date_rejects(self) -> None:
        """Events after activation date are subject to validation."""
        after_activation = datetime(2026, 4, 20, 0, 0, 1, tzinfo=timezone.utc)
        gate = ActorIdGate()
        with pytest.raises(GovernanceEventContractError):
            gate.check(
                "governance_decision",
                payload={},
                now=after_activation,
            )


# ---------------------------------------------------------------------------
# Invariant 6: Non-governance events are not affected
# ---------------------------------------------------------------------------

class TestActorIdGateNonGovernedEvents:
    """Invariant 6: Non-governance events bypass the gate."""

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
        gate = ActorIdGate()
        # Should not raise — non-governed events bypass the gate
        gate.check(event_type, payload={})


# ---------------------------------------------------------------------------
# Additional tests: is_governed method
# ---------------------------------------------------------------------------

class TestIsGoverned:
    """Test the is_governed() method on ActorIdGate."""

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
    def test_governed_event_types_return_true(self, event_type: str) -> None:
        """is_governed() returns True for governed event types."""
        gate = ActorIdGate()
        assert gate.is_governed(event_type) is True

    @pytest.mark.parametrize("event_type", [
        "state_snapshot",
        "system_log",
        "metering_admission",
        "api_submission_received",
        "rule_applied",
    ])
    def test_non_governed_event_types_return_false(self, event_type: str) -> None:
        """is_governed() returns False for non-governed event types."""
        gate = ActorIdGate()
        assert gate.is_governed(event_type) is False


# ---------------------------------------------------------------------------
# Additional tests: Error message and violation code
# ---------------------------------------------------------------------------

class TestErrorDetails:
    """Test that error contains correct violation code and context."""

    def test_error_contains_ucl_gov_001_violation_code(self) -> None:
        """Error has UCL_GOV_001 violation code."""
        gate = ActorIdGate()
        with pytest.raises(GovernanceEventContractError) as exc_info:
            gate.check("governance_decision", payload={})
        assert exc_info.value.violation_code == "UCL-GOV-001"

    def test_error_contains_event_type_and_payload(self) -> None:
        """Error contains event_type and full payload for debugging."""
        gate = ActorIdGate()
        payload = {"control_id": "ucl_ctrl_001"}
        with pytest.raises(GovernanceEventContractError) as exc_info:
            gate.check("ucl_control_violation", payload=payload)
        assert exc_info.value.event_type == "ucl_control_violation"
        assert exc_info.value.payload == payload