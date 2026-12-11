"""
Tests for WQ-UNI-144 — Training & Acknowledgment Capture.

Covers:
  - TrainingModule registration
  - TrainingAcknowledgment recording
  - User acknowledgment retrieval
  - Completion checking
"""

from __future__ import annotations

import pytest
from src.protocols.runtime.onboarding.training_capture import (
    TrainingModule,
    TrainingAcknowledgment,
    TrainingStore,
    TrainingCaptureEngine,
)


class TestTrainingModule:
    """Tests for TrainingModule dataclass."""

    def test_module_creation(self) -> None:
        """Test that a TrainingModule can be created with all fields."""
        module = TrainingModule(
            module_id="mod-001",
            title="HIPAA Privacy Basics",
            version="1.0.0",
            required=True,
        )
        assert module.module_id == "mod-001"
        assert module.title == "HIPAA Privacy Basics"
        assert module.version == "1.0.0"
        assert module.required is True

    def test_module_is_frozen(self) -> None:
        """Test that TrainingModule is immutable (frozen)."""
        module = TrainingModule(
            module_id="mod-002",
            title="Security Awareness",
            version="2.0.0",
            required=False,
        )
        with pytest.raises(Exception):  # FrozenInstanceError or similar
            module.title = "Modified Title"  # type: ignore[misc]

    def test_module_optional_flag(self) -> None:
        """Test that a module can be marked as optional."""
        module = TrainingModule(
            module_id="mod-003",
            title="Optional Workshop",
            version="1.0.0",
            required=False,
        )
        assert module.required is False


class TestTrainingAcknowledgment:
    """Tests for TrainingAcknowledgment dataclass."""

    def test_acknowledgment_creation(self) -> None:
        """Test that a TrainingAcknowledgment can be created with all fields."""
        ack = TrainingAcknowledgment(
            ack_id="ack-001",
            user_id="user-123",
            module_id="mod-001",
            acknowledged_at="2026-04-14T10:30:00Z",
            signature="john.doe",
        )
        assert ack.ack_id == "ack-001"
        assert ack.user_id == "user-123"
        assert ack.module_id == "mod-001"
        assert ack.acknowledged_at == "2026-04-14T10:30:00Z"
        assert ack.signature == "john.doe"

    def test_acknowledgment_is_frozen(self) -> None:
        """Test that TrainingAcknowledgment is immutable (frozen)."""
        ack = TrainingAcknowledgment(
            ack_id="ack-002",
            user_id="user-456",
            module_id="mod-002",
            acknowledged_at="2026-04-14T11:00:00Z",
            signature="jane.doe",
        )
        with pytest.raises(Exception):  # FrozenInstanceError or similar
            ack.signature = "modified.signature"  # type: ignore[misc]

    def test_acknowledgment_to_dict(self) -> None:
        """Test that to_dict() returns correct dictionary representation."""
        ack = TrainingAcknowledgment(
            ack_id="ack-003",
            user_id="user-789",
            module_id="mod-003",
            acknowledged_at="2026-04-14T12:00:00Z",
            signature="hash:abc123",
        )
        result = ack.to_dict()
        assert result == {
            "ack_id": "ack-003",
            "user_id": "user-789",
            "module_id": "mod-003",
            "acknowledged_at": "2026-04-14T12:00:00Z",
            "signature": "hash:abc123",
        }


class TestTrainingStore:
    """Tests for TrainingStore."""

    def test_register_module(self) -> None:
        """Test that modules can be registered and retrieved."""
        store = TrainingStore()
        module = TrainingModule(
            module_id="mod-store-001",
            title="Test Module",
            version="1.0.0",
            required=True,
        )
        store.register_module(module)
        retrieved = store.get_module("mod-store-001")
        assert retrieved is not None
        assert retrieved.module_id == "mod-store-001"
        assert retrieved.title == "Test Module"

    def test_get_nonexistent_module(self) -> None:
        """Test that get_module returns None for nonexistent module_id."""
        store = TrainingStore()
        result = store.get_module("nonexistent")
        assert result is None

    def test_list_all_modules(self) -> None:
        """Test that all registered modules can be listed."""
        store = TrainingStore()
        store.register_module(
            TrainingModule("mod-1", "Module 1", "1.0.0", True)
        )
        store.register_module(
            TrainingModule("mod-2", "Module 2", "1.0.0", False)
        )
        modules = store.list_all_modules()
        assert len(modules) == 2
        module_ids = {m.module_id for m in modules}
        assert module_ids == {"mod-1", "mod-2"}

    def test_record_acknowledgment(self) -> None:
        """Test that acknowledgments can be recorded and retrieved."""
        store = TrainingStore()
        ack = TrainingAcknowledgment(
            ack_id="ack-store-001",
            user_id="user-001",
            module_id="mod-001",
            acknowledged_at="2026-04-14T10:00:00Z",
            signature="sig-001",
        )
        store.record_acknowledgment(ack)
        acks = store.get_acknowledgments_by_user("user-001")
        assert len(acks) == 1
        assert acks[0].ack_id == "ack-store-001"

    def test_get_acknowledgments_by_user(self) -> None:
        """Test retrieving acknowledgments for a specific user."""
        store = TrainingStore()
        store.record_acknowledgment(
            TrainingAcknowledgment("ack-1", "user-a", "mod-1", "2026-04-14T10:00:00Z", "sig-1")
        )
        store.record_acknowledgment(
            TrainingAcknowledgment("ack-2", "user-a", "mod-2", "2026-04-14T11:00:00Z", "sig-2")
        )
        store.record_acknowledgment(
            TrainingAcknowledgment("ack-3", "user-b", "mod-1", "2026-04-14T12:00:00Z", "sig-3")
        )
        user_a_acks = store.get_acknowledgments_by_user("user-a")
        assert len(user_a_acks) == 2
        user_b_acks = store.get_acknowledgments_by_user("user-b")
        assert len(user_b_acks) == 1

    def test_get_acknowledgments_by_module(self) -> None:
        """Test retrieving acknowledgments for a specific module."""
        store = TrainingStore()
        store.record_acknowledgment(
            TrainingAcknowledgment("ack-1", "user-a", "mod-x", "2026-04-14T10:00:00Z", "sig-1")
        )
        store.record_acknowledgment(
            TrainingAcknowledgment("ack-2", "user-b", "mod-x", "2026-04-14T11:00:00Z", "sig-2")
        )
        store.record_acknowledgment(
            TrainingAcknowledgment("ack-3", "user-a", "mod-y", "2026-04-14T12:00:00Z", "sig-3")
        )
        mod_x_acks = store.get_acknowledgments_by_module("mod-x")
        assert len(mod_x_acks) == 2

    def test_has_acknowledged(self) -> None:
        """Test checking if a user has acknowledged a module."""
        store = TrainingStore()
        store.record_acknowledgment(
            TrainingAcknowledgment("ack-1", "user-001", "mod-001", "2026-04-14T10:00:00Z", "sig-1")
        )
        assert store.has_acknowledged("user-001", "mod-001") is True
        assert store.has_acknowledged("user-001", "mod-002") is False
        assert store.has_acknowledged("user-002", "mod-001") is False

    def test_list_all_acknowledgments(self) -> None:
        """Test listing all acknowledgments."""
        store = TrainingStore()
        store.record_acknowledgment(
            TrainingAcknowledgment("ack-1", "user-a", "mod-1", "2026-04-14T10:00:00Z", "sig-1")
        )
        store.record_acknowledgment(
            TrainingAcknowledgment("ack-2", "user-b", "mod-2", "2026-04-14T11:00:00Z", "sig-2")
        )
        all_acks = store.list_all_acknowledgments()
        assert len(all_acks) == 2


class TestTrainingCaptureEngine:
    """Tests for TrainingCaptureEngine."""

    def test_register_module_via_engine(self) -> None:
        """Test registering a module through the engine."""
        store = TrainingStore()
        engine = TrainingCaptureEngine(store)
        module = engine.register_module(
            module_id="mod-eng-001",
            title="Engine Test Module",
            version="1.0.0",
            required=True,
        )
        assert module.module_id == "mod-eng-001"
        assert module.title == "Engine Test Module"
        assert module.version == "1.0.0"
        assert module.required is True
        # Verify it's stored
        retrieved = store.get_module("mod-eng-001")
        assert retrieved is not None
        assert retrieved.module_id == "mod-eng-001"

    def test_record_acknowledgment_via_engine(self) -> None:
        """Test recording an acknowledgment through the engine."""
        store = TrainingStore()
        engine = TrainingCaptureEngine(store)
        ack = engine.record_acknowledgment(
            user_id="user-eng-001",
            module_id="mod-eng-001",
            signature="engine.signature",
        )
        assert ack.user_id == "user-eng-001"
        assert ack.module_id == "mod-eng-001"
        assert ack.signature == "engine.signature"
        assert ack.ack_id is not None
        assert ack.acknowledged_at is not None
        # Verify ISO8601 format
        assert "T" in ack.acknowledged_at
        assert "Z" in ack.acknowledged_at or "+" in ack.acknowledged_at

    def test_get_user_acknowledgments_via_engine(self) -> None:
        """Test retrieving user acknowledgments through the engine."""
        store = TrainingStore()
        engine = TrainingCaptureEngine(store)
        engine.record_acknowledgment("user-e1", "mod-e1", "sig-1")
        engine.record_acknowledgment("user-e1", "mod-e2", "sig-2")
        engine.record_acknowledgment("user-e2", "mod-e1", "sig-3")
        user_e1_acks = engine.get_user_acknowledgments("user-e1")
        assert len(user_e1_acks) == 2
        user_e2_acks = engine.get_user_acknowledgments("user-e2")
        assert len(user_e2_acks) == 1

    def test_check_completion_all_complete(self) -> None:
        """Test check_completion returns True when all modules are acknowledged."""
        store = TrainingStore()
        engine = TrainingCaptureEngine(store)
        engine.record_acknowledgment("user-complete", "req-mod-1", "sig-1")
        engine.record_acknowledgment("user-complete", "req-mod-2", "sig-2")
        engine.record_acknowledgment("user-complete", "req-mod-3", "sig-3")
        result = engine.check_completion(
            user_id="user-complete",
            required_modules=["req-mod-1", "req-mod-2", "req-mod-3"],
        )
        assert result is True

    def test_check_completion_partial(self) -> None:
        """Test check_completion returns False when some modules are missing."""
        store = TrainingStore()
        engine = TrainingCaptureEngine(store)
        engine.record_acknowledgment("user-partial", "req-mod-1", "sig-1")
        engine.record_acknowledgment("user-partial", "req-mod-3", "sig-3")
        result = engine.check_completion(
            user_id="user-partial",
            required_modules=["req-mod-1", "req-mod-2", "req-mod-3"],
        )
        assert result is False  # Missing req-mod-2

    def test_check_completion_empty_required(self) -> None:
        """Test check_completion returns True when no modules are required."""
        store = TrainingStore()
        engine = TrainingCaptureEngine(store)
        result = engine.check_completion(
            user_id="user-empty",
            required_modules=[],
        )
        assert result is True

    def test_check_completion_no_acknowledgments(self) -> None:
        """Test check_completion returns False for user with no acknowledgments."""
        store = TrainingStore()
        engine = TrainingCaptureEngine(store)
        result = engine.check_completion(
            user_id="user-new",
            required_modules=["req-mod-1"],
        )
        assert result is False

    def test_engine_thread_safety(self) -> None:
        """Test that the engine handles concurrent operations safely."""
        import threading

        store = TrainingStore()
        engine = TrainingCaptureEngine(store)

        def record_ack(user_id: str) -> None:
            engine.record_acknowledgment(user_id, "mod-concurrent", "sig-concurrent")

        threads = []
        for i in range(10):
            t = threading.Thread(target=record_ack, args=(f"user-{i}",))
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        # All acknowledgments should be recorded
        all_acks = store.list_all_acknowledgments()
        assert len(all_acks) == 10
