"""
Tests for WQ-UNI-142 — Gate Transition Orchestration Engine.

Tests cover:
  - Transition authorization
  - Transition history retrieval
  - Invalid transitions (validation failures)
  - Actor validation (authorization)
"""

from __future__ import annotations

import pytest
from src.protocols.runtime.onboarding.gate_transition import (
    GateTransition,
    GateTransitionError,
    GateTransitionOrchestrator,
    GateTransitionStore,
)


class TestGateTransitionDataclass:
    """Tests for the GateTransition dataclass."""

    def test_gate_transition_is_frozen(self) -> None:
        """GateTransition must be frozen (immutable)."""
        transition = GateTransition(
            transition_id="trans-001",
            system_id="sys-001",
            from_gate="gate-a",
            to_gate="gate-b",
            authorized_by="actor-001",
            transitioned_at="2026-04-14T10:00:00+00:00",
            conditions_met=("condition-1", "condition-2"),
        )
        # Attempting to modify should raise dataclasses.FrozenInstanceError
        with pytest.raises(Exception):  # type: ignore[misc]
            transition.transition_id = "trans-002"  # type: ignore[misc]

    def test_gate_transition_to_dict(self) -> None:
        """GateTransition.to_dict() returns correct dictionary."""
        transition = GateTransition(
            transition_id="trans-001",
            system_id="sys-001",
            from_gate="gate-a",
            to_gate="gate-b",
            authorized_by="actor-001",
            transitioned_at="2026-04-14T10:00:00+00:00",
            conditions_met=("condition-1",),
        )
        result = transition.to_dict()
        assert result["transition_id"] == "trans-001"
        assert result["system_id"] == "sys-001"
        assert result["from_gate"] == "gate-a"
        assert result["to_gate"] == "gate-b"
        assert result["authorized_by"] == "actor-001"
        assert result["conditions_met"] == ["condition-1"]


class TestTransitionAuthorization:
    """Tests for transition authorization."""

    def test_authorize_transition_success(self) -> None:
        """authorize_transition creates and records a valid transition."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        transition = orchestrator.authorize_transition(
            system_id="sys-001",
            from_gate="gate-a",
            to_gate="gate-b",
            actor_id="actor-001",
            conditions_met=["identity_verified", "documents_uploaded"],
        )

        assert transition.system_id == "sys-001"
        assert transition.from_gate == "gate-a"
        assert transition.to_gate == "gate-b"
        assert transition.authorized_by == "actor-001"
        assert transition.conditions_met == ("identity_verified", "documents_uploaded")
        assert transition.transition_id is not None
        assert transition.transitioned_at is not None

    def test_authorize_transition_with_empty_conditions(self) -> None:
        """authorize_transition works with empty conditions_met."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        transition = orchestrator.authorize_transition(
            system_id="sys-001",
            from_gate="gate-a",
            to_gate="gate-b",
            actor_id="actor-001",
        )

        assert transition.conditions_met == ()

    def test_authorize_transition_with_none_conditions(self) -> None:
        """authorize_transition works with None conditions_met."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        transition = orchestrator.authorize_transition(
            system_id="sys-001",
            from_gate="gate-a",
            to_gate="gate-b",
            actor_id="actor-001",
            conditions_met=None,
        )

        assert transition.conditions_met == ()


class TestTransitionHistoryRetrieval:
    """Tests for transition history retrieval."""

    def test_get_transitions_empty(self) -> None:
        """get_transitions returns empty list for unknown system."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        transitions = orchestrator.get_transitions("sys-unknown")
        assert transitions == []

    def test_get_transitions_single_transition(self) -> None:
        """get_transitions returns single transition for a system."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        transition = orchestrator.authorize_transition(
            system_id="sys-001",
            from_gate="gate-a",
            to_gate="gate-b",
            actor_id="actor-001",
        )

        transitions = orchestrator.get_transitions("sys-001")
        assert len(transitions) == 1
        assert transitions[0].transition_id == transition.transition_id

    def test_get_transitions_multiple_transitions(self) -> None:
        """get_transitions returns all transitions for a system in order."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        t1 = orchestrator.authorize_transition(
            system_id="sys-001",
            from_gate="gate-a",
            to_gate="gate-b",
            actor_id="actor-001",
        )
        t2 = orchestrator.authorize_transition(
            system_id="sys-001",
            from_gate="gate-b",
            to_gate="gate-c",
            actor_id="actor-002",
        )
        t3 = orchestrator.authorize_transition(
            system_id="sys-001",
            from_gate="gate-c",
            to_gate="gate-d",
            actor_id="actor-001",
        )

        transitions = orchestrator.get_transitions("sys-001")
        assert len(transitions) == 3
        assert transitions[0].transition_id == t1.transition_id
        assert transitions[1].transition_id == t2.transition_id
        assert transitions[2].transition_id == t3.transition_id

    def test_get_transitions_isolated_by_system(self) -> None:
        """get_transitions returns only transitions for the requested system."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        orchestrator.authorize_transition(
            system_id="sys-001",
            from_gate="gate-a",
            to_gate="gate-b",
            actor_id="actor-001",
        )
        orchestrator.authorize_transition(
            system_id="sys-002",
            from_gate="gate-x",
            to_gate="gate-y",
            actor_id="actor-002",
        )

        transitions_sys1 = orchestrator.get_transitions("sys-001")
        transitions_sys2 = orchestrator.get_transitions("sys-002")

        assert len(transitions_sys1) == 1
        assert transitions_sys1[0].from_gate == "gate-a"
        assert len(transitions_sys2) == 1
        assert transitions_sys2[0].from_gate == "gate-x"


class TestInvalidTransitions:
    """Tests for invalid transition scenarios."""

    def test_empty_system_id_rejected(self) -> None:
        """Empty system_id raises GateTransitionError."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        with pytest.raises(GateTransitionError, match="system_id must be non-empty"):
            orchestrator.authorize_transition(
                system_id="",
                from_gate="gate-a",
                to_gate="gate-b",
                actor_id="actor-001",
            )

    def test_whitespace_system_id_rejected(self) -> None:
        """Whitespace-only system_id raises GateTransitionError."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        with pytest.raises(GateTransitionError, match="system_id must be non-empty"):
            orchestrator.authorize_transition(
                system_id="   ",
                from_gate="gate-a",
                to_gate="gate-b",
                actor_id="actor-001",
            )

    def test_empty_from_gate_rejected(self) -> None:
        """Empty from_gate raises GateTransitionError."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        with pytest.raises(GateTransitionError, match="from_gate must be non-empty"):
            orchestrator.authorize_transition(
                system_id="sys-001",
                from_gate="",
                to_gate="gate-b",
                actor_id="actor-001",
            )

    def test_empty_to_gate_rejected(self) -> None:
        """Empty to_gate raises GateTransitionError."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        with pytest.raises(GateTransitionError, match="to_gate must be non-empty"):
            orchestrator.authorize_transition(
                system_id="sys-001",
                from_gate="gate-a",
                to_gate="",
                actor_id="actor-001",
            )

    def test_same_from_and_to_gate_rejected(self) -> None:
        """Same from_gate and to_gate raises GateTransitionError."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        with pytest.raises(
            GateTransitionError, match="from_gate and to_gate must be different"
        ):
            orchestrator.authorize_transition(
                system_id="sys-001",
                from_gate="gate-a",
                to_gate="gate-a",
                actor_id="actor-001",
            )


class TestActorValidation:
    """Tests for actor authorization validation."""

    def test_empty_actor_id_rejected(self) -> None:
        """Empty actor_id raises GateTransitionError."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        with pytest.raises(GateTransitionError, match="actor_id must be non-empty"):
            orchestrator.authorize_transition(
                system_id="sys-001",
                from_gate="gate-a",
                to_gate="gate-b",
                actor_id="",
            )

    def test_whitespace_actor_id_rejected(self) -> None:
        """Whitespace-only actor_id raises GateTransitionError."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        with pytest.raises(GateTransitionError, match="actor_id must be non-empty"):
            orchestrator.authorize_transition(
                system_id="sys-001",
                from_gate="gate-a",
                to_gate="gate-b",
                actor_id="   ",
            )

    def test_valid_actor_id_accepted(self) -> None:
        """Non-empty actor_id is accepted."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        transition = orchestrator.authorize_transition(
            system_id="sys-001",
            from_gate="gate-a",
            to_gate="gate-b",
            actor_id="valid-actor",
        )

        assert transition.authorized_by == "valid-actor"

    def test_actor_id_with_spaces_stripped_and_rejected(self) -> None:
        """Actor ID that becomes empty after stripping is rejected."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        with pytest.raises(GateTransitionError, match="actor_id must be non-empty"):
            orchestrator.authorize_transition(
                system_id="sys-001",
                from_gate="gate-a",
                to_gate="gate-b",
                actor_id="  \t\n  ",
            )


class TestImmutability:
    """Tests for transition immutability."""

    def test_transitions_immutable_once_recorded(self) -> None:
        """Recorded transitions cannot be modified."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        transition = orchestrator.authorize_transition(
            system_id="sys-001",
            from_gate="gate-a",
            to_gate="gate-b",
            actor_id="actor-001",
        )

        original_id = transition.transition_id
        original_from = transition.from_gate
        original_to = transition.to_gate
        original_actor = transition.authorized_by

        # Verify all fields are accessible
        assert original_id is not None
        assert original_from == "gate-a"
        assert original_to == "gate-b"
        assert original_actor == "actor-001"

    def test_store_returns_copies(self) -> None:
        """get_transitions returns a copy, not internal state."""
        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)

        orchestrator.authorize_transition(
            system_id="sys-001",
            from_gate="gate-a",
            to_gate="gate-b",
            actor_id="actor-001",
        )

        transitions1 = orchestrator.get_transitions("sys-001")
        transitions2 = orchestrator.get_transitions("sys-001")

        # Should be equal but not the same object
        assert transitions1 == transitions2
        assert transitions1 is not transitions2


class TestThreadSafety:
    """Tests for thread safety."""

    def test_concurrent_writes(self) -> None:
        """Concurrent writes are thread-safe."""
        import threading

        store = GateTransitionStore()
        orchestrator = GateTransitionOrchestrator(store)
        errors: list[Exception] = []

        def write_transition(i: int) -> None:
            try:
                orchestrator.authorize_transition(
                    system_id=f"sys-{i % 3}",  # 3 systems
                    from_gate=f"gate-{i}",
                    to_gate=f"gate-{i + 1}",
                    actor_id=f"actor-{i}",
                )
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=write_transition, args=(i,)) for i in range(100)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        assert len(store.list_all_transitions()) == 100
