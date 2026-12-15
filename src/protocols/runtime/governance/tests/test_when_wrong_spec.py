"""
WQ-UNI-063 — When-Wrong Specification Engine: Test Suite

Tests for schema, store, and service layers.

Admissibility criteria validated:
    - Deterministic: Same failures produce same recovery actions
    - Explicit: All failure states are explicitly handled
    - Failure on missing: Missing data results in explicit failure record
    - Full auditability: All failures and recoveries are traceable
"""

from __future__ import annotations

import pytest
from unittest.mock import Mock
from datetime import datetime, timezone

from src.protocols.runtime.governance.when_wrong_schema import (
    FailureType,
    RecoveryAction,
    SeverityLevel,
    RecoveryStatus,
    FailureRecord,
    RecoveryResult,
    FailureSummary,
    FAILURE_TYPES,
    RECOVERY_ACTIONS,
    SEVERITY_LEVELS,
    RECOVERY_STATUSES,
)
from src.protocols.runtime.governance.failure_log_store import (
    FailureLogStore,
    get_failure_log_store,
)
from src.protocols.runtime.governance.failure_handler import (
    FailureHandler,
    get_failure_handler,
)


# ---------------------------------------------------------------------------
# Schema Tests
# ---------------------------------------------------------------------------

class TestFailureType:
    """Test closed taxonomy enum."""

    def test_all_failure_types_defined(self):
        """All failure types are present in closed taxonomy."""
        expected_types = {
            "routing_miss", "gate_rejection", "missing_owner",
            "invalid_handoff_packet", "verifier_failure",
            "tool_execution_failure", "outcome_boundary_failure",
            "dispatch_choke", "attestation_failure",
            "schema_violation", "determinism_violation",
            "implicit_state_detected", "temporal_validity_missing",
            "cross_system_mismatch", "admissibility_failed",
        }
        actual_types = {t.value for t in FAILURE_TYPES}
        assert expected_types == actual_types

    def test_enum_values_are_strings(self):
        """All enum values are strings for JSON serialization."""
        for failure_type in FAILURE_TYPES:
            assert isinstance(failure_type.value, str)

    def test_frozen_set_is_immutable(self):
        """FAILURE_TYPES is immutable."""
        with pytest.raises(AttributeError):
            FAILURE_TYPES.add("new_type")  # type: ignore


class TestRecoveryAction:
    """Test recovery action enum."""

    def test_all_recovery_actions_defined(self):
        """All recovery actions are present."""
        expected_actions = {"retry", "escalate", "fallback", "halt", "rollback", "compensate"}
        actual_actions = {a.value for a in RECOVERY_ACTIONS}
        assert expected_actions == actual_actions

    def test_frozen_set_is_immutable(self):
        """RECOVERY_ACTIONS is immutable."""
        with pytest.raises(AttributeError):
            RECOVERY_ACTIONS.add("new_action")  # type: ignore


class TestSeverityLevel:
    """Test severity level enum."""

    def test_all_severity_levels_defined(self):
        """All severity levels are present."""
        expected_levels = {"critical", "high", "medium", "low"}
        actual_levels = {t.value for t in SEVERITY_LEVELS}
        assert expected_levels == actual_levels

    def test_frozen_set_is_immutable(self):
        """SEVERITY_LEVELS is immutable."""
        with pytest.raises(AttributeError):
            SEVERITY_LEVELS.add("urgent")  # type: ignore


class TestRecoveryStatus:
    """Test recovery status enum."""

    def test_all_recovery_statuses_defined(self):
        """All recovery statuses are present."""
        expected_statuses = {"pending", "in_progress", "completed", "failed"}
        actual_statuses = {s.value for s in RECOVERY_STATUSES}
        assert expected_statuses == actual_statuses

    def test_frozen_set_is_immutable(self):
        """RECOVERY_STATUSES is immutable."""
        with pytest.raises(AttributeError):
            RECOVERY_STATUSES.add("retrying")  # type: ignore


class TestFailureRecord:
    """Test immutable failure record."""

    def test_creation_with_required_fields(self):
        """FailureRecord can be created with required fields."""
        record = FailureRecord(
            failure_id="fail_001",
            entity_id="entity_001",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE,
            severity=SeverityLevel.HIGH,
            detected_at="2026-04-14T00:00:00Z",
            detected_by="actor_001",
            input_snapshot={"key": "value"},
            stack_trace="Traceback...",
            recovery_action=None,
            recovery_status=RecoveryStatus.PENDING,
            temporal_context="2026-04-14/2026-12-31",
            trace_id="trace_001",
        )
        assert record.failure_id == "fail_001"
        assert record.failure_type == FailureType.TOOL_EXECUTION_FAILURE
        assert record.severity == SeverityLevel.HIGH
        assert record.recovery_status == RecoveryStatus.PENDING

    def test_immutability(self):
        """FailureRecord is frozen — cannot modify after creation."""
        record = FailureRecord(
            failure_id="fail_001",
            entity_id="entity_001",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE,
            severity=SeverityLevel.HIGH,
            detected_at="2026-04-14T00:00:00Z",
            detected_by="actor_001",
            input_snapshot={"key": "value"},
            stack_trace=None,
            recovery_action=None,
            recovery_status=RecoveryStatus.PENDING,
            temporal_context=None,
            trace_id="trace_001",
        )
        with pytest.raises(Exception):  # dataclass.FrozenInstanceError
            record.entity_id = "entity_002"  # type: ignore

    def test_to_dict_serializes_correctly(self):
        """to_dict() returns JSON-safe dict."""
        record = FailureRecord(
            failure_id="fail_001",
            entity_id="entity_001",
            failure_type=FailureType.SCHEMA_VIOLATION,
            severity=SeverityLevel.CRITICAL,
            detected_at="2026-04-14T00:00:00Z",
            detected_by="actor_001",
            input_snapshot={"data": "test"},
            stack_trace="Traceback...",
            recovery_action=RecoveryAction.HALT,
            recovery_status=RecoveryStatus.PENDING,
            temporal_context=None,
            trace_id="trace_001",
        )
        d = record.to_dict()
        assert d["failure_id"] == "fail_001"
        assert d["failure_type"] == "schema_violation"  # Enum value serialized
        assert d["severity"] == "critical"
        assert d["recovery_action"] == "halt"
        assert d["recovery_status"] == "pending"
        assert d["input_snapshot"] == {"data": "test"}

    def test_from_dict_deserializes_correctly(self):
        """from_dict() creates FailureRecord from dict."""
        data = {
            "failure_id": "fail_001",
            "entity_id": "entity_001",
            "failure_type": "routing_miss",
            "severity": "medium",
            "detected_at": "2026-04-14T00:00:00Z",
            "detected_by": "actor_001",
            "input_snapshot": {"key": "value"},
            "stack_trace": None,
            "recovery_action": "escalate",
            "recovery_status": "pending",
            "temporal_context": None,
            "trace_id": "trace_001",
        }
        record = FailureRecord.from_dict(data)
        assert record.failure_id == "fail_001"
        assert record.failure_type == FailureType.ROUTING_MISS
        assert record.severity == SeverityLevel.MEDIUM
        assert record.recovery_action == RecoveryAction.ESCALATE

    def test_optional_fields_default(self):
        """Optional fields have correct defaults."""
        record = FailureRecord(
            failure_id="fail_001",
            entity_id="entity_001",
            failure_type=FailureType.MISSING_OWNER,
            severity=SeverityLevel.LOW,
            detected_at="2026-04-14T00:00:00Z",
            detected_by="actor_001",
            input_snapshot={},
            stack_trace=None,
            recovery_action=None,
            recovery_status=RecoveryStatus.PENDING,
            temporal_context=None,
            trace_id="trace_001",
        )
        assert record.stack_trace is None
        assert record.recovery_action is None
        assert record.temporal_context is None


class TestRecoveryResult:
    """Test recovery result record."""

    def test_creation_with_required_fields(self):
        """RecoveryResult can be created with required fields."""
        result = RecoveryResult(
            result_id="recovery_001",
            failure_id="fail_001",
            recovery_action=RecoveryAction.RETRY,
            success=True,
            executed_at="2026-04-14T00:00:00Z",
            executed_by="actor_001",
            outcome_details={"retry_count": 1},
            next_action=None,
        )
        assert result.result_id == "recovery_001"
        assert result.success is True
        assert result.recovery_action == RecoveryAction.RETRY

    def test_immutability(self):
        """RecoveryResult is frozen."""
        result = RecoveryResult(
            result_id="recovery_001",
            failure_id="fail_001",
            recovery_action=RecoveryAction.RETRY,
            success=True,
            executed_at="2026-04-14T00:00:00Z",
            executed_by="actor_001",
            outcome_details={},
            next_action=None,
        )
        with pytest.raises(Exception):
            result.success = False  # type: ignore

    def test_to_dict_serializes_correctly(self):
        """to_dict() returns JSON-safe dict."""
        result = RecoveryResult(
            result_id="recovery_001",
            failure_id="fail_001",
            recovery_action=RecoveryAction.FALLBACK,
            success=True,
            executed_at="2026-04-14T00:00:00Z",
            executed_by="actor_001",
            outcome_details={"fallback_path": "degraded_mode"},
            next_action=None,
        )
        d = result.to_dict()
        assert d["recovery_action"] == "fallback"
        assert d["success"] is True
        assert d["outcome_details"] == {"fallback_path": "degraded_mode"}

    def test_from_dict_with_next_action(self):
        """from_dict() handles chained next_action."""
        data = {
            "result_id": "recovery_001",
            "failure_id": "fail_001",
            "recovery_action": "retry",
            "success": False,
            "executed_at": "2026-04-14T00:00:00Z",
            "executed_by": "actor_001",
            "outcome_details": {"error": "still failing"},
            "next_action": "escalate",
        }
        result = RecoveryResult.from_dict(data)
        assert result.recovery_action == RecoveryAction.RETRY
        assert result.next_action == RecoveryAction.ESCALATE
        assert result.success is False


class TestFailureSummary:
    """Test failure summary record."""

    def test_summary_creation(self):
        """FailureSummary can be created."""
        summary = FailureSummary(
            summary_id="summary_001",
            generated_at="2026-04-14T00:00:00Z",
            total_failures=10,
            by_type={"tool_execution_failure": 5, "routing_miss": 5},
            by_severity={"critical": 1, "high": 3, "medium": 4, "low": 2},
            by_recovery_status={"pending": 2, "completed": 6, "failed": 2},
            recovery_success_rate=0.75,
            critical_failures=["fail_001", "fail_002"],
        )
        assert summary.total_failures == 10
        assert summary.recovery_success_rate == 0.75
        assert len(summary.critical_failures) == 2

    def test_to_dict_serializes_correctly(self):
        """to_dict() returns JSON-safe dict."""
        summary = FailureSummary(
            summary_id="summary_001",
            generated_at="2026-04-14T00:00:00Z",
            total_failures=5,
            by_type={"schema_violation": 5},
            by_severity={"critical": 5},
            by_recovery_status={"pending": 5},
            recovery_success_rate=0.0,
            critical_failures=["fail_001"],
        )
        d = summary.to_dict()
        assert d["total_failures"] == 5
        assert d["by_type"]["schema_violation"] == 5
        assert d["critical_failures"] == ["fail_001"]


# ---------------------------------------------------------------------------
# Store Tests
# ---------------------------------------------------------------------------

class TestFailureLogStore:
    """Test append-only failure log store."""

    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create store with temp path."""
        store_path = tmp_path / "failure_log.jsonl"
        store = FailureLogStore(storage_path=store_path)
        return store, store_path

    def test_append(self, temp_store):
        """FailureRecord can be appended."""
        store, path = temp_store
        record = FailureRecord(
            failure_id="fail_001",
            entity_id="entity_001",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE,
            severity=SeverityLevel.MEDIUM,
            detected_at="2026-04-14T00:00:00Z",
            detected_by="actor_001",
            input_snapshot={},
            stack_trace=None,
            recovery_action=None,
            recovery_status=RecoveryStatus.PENDING,
            temporal_context=None,
            trace_id="trace_001",
        )
        store.append(record)
        assert len(store.get_all()) == 1

    def test_get_by_entity_id(self, temp_store):
        """Lookup by entity_id works."""
        store, path = temp_store
        r1 = FailureRecord(
            failure_id="fail_001", entity_id="entity_001",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE, severity=SeverityLevel.MEDIUM,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_001",
        )
        r2 = FailureRecord(
            failure_id="fail_002", entity_id="entity_001",
            failure_type=FailureType.ROUTING_MISS, severity=SeverityLevel.HIGH,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_002",
        )
        store.append(r1)
        store.append(r2)

        results = store.get_by_entity_id("entity_001")
        assert len(results) == 2

    def test_get_by_failure_type(self, temp_store):
        """Lookup by failure_type works."""
        store, path = temp_store
        r1 = FailureRecord(
            failure_id="fail_001", entity_id="entity_001",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE, severity=SeverityLevel.MEDIUM,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_001",
        )
        r2 = FailureRecord(
            failure_id="fail_002", entity_id="entity_002",
            failure_type=FailureType.ROUTING_MISS, severity=SeverityLevel.HIGH,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_002",
        )
        store.append(r1)
        store.append(r2)

        tool_failures = store.get_by_failure_type(FailureType.TOOL_EXECUTION_FAILURE)
        assert len(tool_failures) == 1
        assert tool_failures[0].failure_type == FailureType.TOOL_EXECUTION_FAILURE

    def test_get_by_recovery_status(self, temp_store):
        """Lookup by recovery_status works."""
        store, path = temp_store
        r1 = FailureRecord(
            failure_id="fail_001", entity_id="entity_001",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE, severity=SeverityLevel.MEDIUM,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_001",
        )
        r2 = FailureRecord(
            failure_id="fail_002", entity_id="entity_002",
            failure_type=FailureType.ROUTING_MISS, severity=SeverityLevel.HIGH,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.COMPLETED, temporal_context=None, trace_id="trace_002",
        )
        store.append(r1)
        store.append(r2)

        pending = store.get_by_recovery_status(RecoveryStatus.PENDING)
        assert len(pending) == 1
        assert pending[0].recovery_status == RecoveryStatus.PENDING

    def test_get_by_trace_id(self, temp_store):
        """Lookup by trace_id works."""
        store, path = temp_store
        r1 = FailureRecord(
            failure_id="fail_001", entity_id="entity_001",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE, severity=SeverityLevel.MEDIUM,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_001",
        )
        r2 = FailureRecord(
            failure_id="fail_002", entity_id="entity_002",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE, severity=SeverityLevel.HIGH,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_001",
        )
        store.append(r1)
        store.append(r2)

        results = store.get_by_trace_id("trace_001")
        assert len(results) == 2

    def test_get_pending_recoveries(self, temp_store):
        """Returns all pending recoveries."""
        store, path = temp_store
        r1 = FailureRecord(
            failure_id="fail_001", entity_id="entity_001",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE, severity=SeverityLevel.MEDIUM,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_001",
        )
        r2 = FailureRecord(
            failure_id="fail_002", entity_id="entity_002",
            failure_type=FailureType.ROUTING_MISS, severity=SeverityLevel.HIGH,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.COMPLETED, temporal_context=None, trace_id="trace_002",
        )
        store.append(r1)
        store.append(r2)

        pending = store.get_pending_recoveries()
        assert len(pending) == 1
        assert pending[0].failure_id == "fail_001"

    def test_get_critical_failures(self, temp_store):
        """Returns all critical failures."""
        store, path = temp_store
        r1 = FailureRecord(
            failure_id="fail_001", entity_id="entity_001",
            failure_type=FailureType.SCHEMA_VIOLATION, severity=SeverityLevel.CRITICAL,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_001",
        )
        r2 = FailureRecord(
            failure_id="fail_002", entity_id="entity_002",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE, severity=SeverityLevel.MEDIUM,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_002",
        )
        store.append(r1)
        store.append(r2)

        critical = store.get_critical_failures()
        assert len(critical) == 1
        assert critical[0].severity == SeverityLevel.CRITICAL

    def test_append_none_raises(self, temp_store):
        """Appending None raises ValueError."""
        store, path = temp_store
        with pytest.raises(ValueError, match="cannot be None"):
            store.append(None)  # type: ignore

    def test_generate_summary(self, temp_store):
        """Summary generation returns correct statistics."""
        store, path = temp_store
        r1 = FailureRecord(
            failure_id="fail_001", entity_id="entity_001",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE, severity=SeverityLevel.MEDIUM,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.COMPLETED, temporal_context=None, trace_id="trace_001",
        )
        r2 = FailureRecord(
            failure_id="fail_002", entity_id="entity_002",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE, severity=SeverityLevel.HIGH,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.FAILED, temporal_context=None, trace_id="trace_002",
        )
        r3 = FailureRecord(
            failure_id="fail_003", entity_id="entity_003",
            failure_type=FailureType.SCHEMA_VIOLATION, severity=SeverityLevel.CRITICAL,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_003",
        )
        store.append(r1)
        store.append(r2)
        store.append(r3)

        summary = store.generate_summary()
        assert summary.total_failures == 3
        assert summary.by_type["tool_execution_failure"] == 2
        assert summary.by_severity["critical"] == 1
        assert summary.by_recovery_status["completed"] == 1
        assert len(summary.critical_failures) == 1


# ---------------------------------------------------------------------------
# Service Tests
# ---------------------------------------------------------------------------

class TestFailureHandler:
    """Test failure handler service."""

    @pytest.fixture
    def handler(self, tmp_path):
        """Create handler with temp store and mock trace emitter."""
        store_path = tmp_path / "failure_log.jsonl"
        store = FailureLogStore(storage_path=store_path)
        mock_trace = Mock()
        return FailureHandler(store=store, trace_emitter=mock_trace), mock_trace, store

    def test_detect_and_classify_creates_record(self, handler):
        """detect_and_classify creates FailureRecord."""
        h, mock_trace, store = handler
        error = RuntimeError("Tool execution failed")
        context = {"deployment": {"clinical": True}}

        record = h.detect_and_classify(
            entity_id="entity_001",
            error=error,
            context=context,
            detected_by="actor_001",
        )

        assert record.failure_id is not None
        assert record.entity_id == "entity_001"
        assert record.severity in SEVERITY_LEVELS
        assert record.recovery_status == RecoveryStatus.PENDING

    def test_select_recovery_action_returns_action(self, handler):
        """select_recovery_action returns appropriate action."""
        h, mock_trace, store = handler
        record = FailureRecord(
            failure_id="fail_001", entity_id="entity_001",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE, severity=SeverityLevel.LOW,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_001",
        )

        action = h.select_recovery_action(record)
        assert action == RecoveryAction.RETRY

    def test_select_recovery_action_escalates_unknown(self, handler):
        """Unknown failure type/severity defaults to ESCALATE."""
        h, mock_trace, store = handler
        # Create a record with a combination not in the matrix
        record = FailureRecord(
            failure_id="fail_001", entity_id="entity_001",
            failure_type=FailureType.ADMISSIBILITY_FAILED, severity=SeverityLevel.LOW,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_001",
        )

        action = h.select_recovery_action(record)
        assert action == RecoveryAction.ESCALATE

    def test_execute_recovery_retry(self, handler):
        """RETRY action executes successfully."""
        h, mock_trace, store = handler
        record = FailureRecord(
            failure_id="fail_001", entity_id="entity_001",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE, severity=SeverityLevel.LOW,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=RecoveryAction.RETRY,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_001",
        )

        result = h.execute_recovery(record, RecoveryAction.RETRY, "actor_001")
        assert result.success is True
        assert result.recovery_action == RecoveryAction.RETRY
        assert "retry_count" in result.outcome_details

    def test_execute_recovery_halt(self, handler):
        """HALT action returns failure."""
        h, mock_trace, store = handler
        record = FailureRecord(
            failure_id="fail_001", entity_id="entity_001",
            failure_type=FailureType.SCHEMA_VIOLATION, severity=SeverityLevel.CRITICAL,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_001",
        )

        result = h.execute_recovery(record, RecoveryAction.HALT, "actor_001")
        assert result.success is False
        assert "halted" in result.outcome_details.get("message", "").lower()

    def test_execute_recovery_escalate(self, handler):
        """ESCALATE action executes successfully."""
        h, mock_trace, store = handler
        record = FailureRecord(
            failure_id="fail_001", entity_id="entity_001",
            failure_type=FailureType.ROUTING_MISS, severity=SeverityLevel.HIGH,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_001",
        )

        result = h.execute_recovery(record, RecoveryAction.ESCALATE, "actor_001")
        assert result.success is True
        assert result.outcome_details.get("escalation_target") == "human_operator"

    def test_handle_failure_full_workflow(self, handler):
        """handle_failure runs full detect → select → execute workflow."""
        h, mock_trace, store = handler
        error = RuntimeError("Tool execution failed")
        context = {"deployment": {"clinical": True}}

        failure, result = h.handle_failure(
            entity_id="entity_001",
            error=error,
            context=context,
            detected_by="actor_001",
            executed_by="actor_001",
        )

        assert failure is not None
        assert result is not None
        assert failure.entity_id == "entity_001"
        assert result.failure_id == failure.failure_id

    def test_trace_emitted_on_handle_failure(self, handler):
        """handle_failure emits trace events."""
        h, mock_trace, store = handler
        error = RuntimeError("Tool execution failed")
        context = {}

        h.handle_failure(
            entity_id="entity_001",
            error=error,
            context=context,
            detected_by="actor_001",
            executed_by="actor_001",
        )

        assert mock_trace.emit.called
        # Should emit at least 2 events: failure_recorded and recovery_executed
        assert mock_trace.emit.call_count >= 2

    def test_classify_failure_type_from_error_message(self, handler):
        """_classify_failure_type extracts type from error message."""
        h, mock_trace, store = handler

        # Test various error message patterns
        routing_err = RuntimeError("Failed to route request")
        assert h._classify_failure_type(routing_err, {}) == FailureType.ROUTING_MISS

        gate_err = RuntimeError("Gate admissibility check failed")
        assert h._classify_failure_type(gate_err, {}) == FailureType.GATE_REJECTION

        # Use "schema mismatch" to avoid matching "verif" in "validation" first
        schema_err = RuntimeError("Schema mismatch detected")
        assert h._classify_failure_type(schema_err, {}) == FailureType.SCHEMA_VIOLATION

        determinism_err = RuntimeError("Non-deterministic output detected")
        assert h._classify_failure_type(determinism_err, {}) == FailureType.DETERMINISM_VIOLATION

    def test_classify_failure_type_from_context(self, handler):
        """_classify_failure_type uses context hint if provided."""
        h, mock_trace, store = handler
        error = RuntimeError("Generic error")
        context = {"failure_type": "schema_violation"}

        failure_type = h._classify_failure_type(error, context)
        assert failure_type == FailureType.SCHEMA_VIOLATION

    def test_determine_severity_from_context(self, handler):
        """_determine_severity uses context hint if provided."""
        h, mock_trace, store = handler
        error = RuntimeError("Error")
        context = {"severity": "critical"}

        severity = h._determine_severity(error, context)
        assert severity == SeverityLevel.CRITICAL

    def test_determine_severity_from_error_keywords(self, handler):
        """_determine_severity extracts severity from error keywords."""
        h, mock_trace, store = handler

        critical_err = RuntimeError("Critical system failure")
        assert h._determine_severity(critical_err, {}) == SeverityLevel.CRITICAL

        high_err = RuntimeError("High severity error")
        assert h._determine_severity(high_err, {}) == SeverityLevel.HIGH

    def test_deterministic_recovery_selection(self, handler):
        """Same failure produces same recovery action (determinism)."""
        h, mock_trace, store = handler
        record = FailureRecord(
            failure_id="fail_001", entity_id="entity_001",
            failure_type=FailureType.TOOL_EXECUTION_FAILURE, severity=SeverityLevel.MEDIUM,
            detected_at="2026-04-14T00:00:00Z", detected_by="actor_001",
            input_snapshot={}, stack_trace=None, recovery_action=None,
            recovery_status=RecoveryStatus.PENDING, temporal_context=None, trace_id="trace_001",
        )

        action1 = h.select_recovery_action(record)
        action2 = h.select_recovery_action(record)
        assert action1 == action2


# ---------------------------------------------------------------------------
# Integration Tests
# ---------------------------------------------------------------------------

class TestFailureWorkflow:
    """Full workflow integration tests."""

    @pytest.fixture
    def handler(self, tmp_path):
        """Create handler with temp store."""
        store_path = tmp_path / "failure_log.jsonl"
        store = FailureLogStore(storage_path=store_path)
        return FailureHandler(store=store, trace_emitter=None)

    def test_full_failure_recovery_workflow(self, handler):
        """Full workflow: detect → classify → select → execute."""
        # Simulate tool execution failure
        error = RuntimeError("Tool execution failed")
        context = {"deployment": {"clinical": True}}

        failure, result = handler.handle_failure(
            entity_id="entity_workflow",
            error=error,
            context=context,
            detected_by="test_actor",
            executed_by="test_actor",
        )

        # Verify failure was recorded
        assert failure.entity_id == "entity_workflow"
        assert failure.recovery_status == RecoveryStatus.PENDING

        # Verify recovery was executed
        assert result is not None
        assert result.failure_id == failure.failure_id

        # Verify stored in store
        stored = handler._store.get_by_entity_id("entity_workflow")
        assert len(stored) == 1

    def test_multiple_failures_summary(self, handler):
        """Multiple failures produce correct summary."""
        # Create multiple failures
        for i in range(5):
            error = RuntimeError(f"Error {i}")
            handler.handle_failure(
                entity_id=f"entity_{i}",
                error=error,
                context={},
                detected_by="test_actor",
                executed_by="test_actor",
            )

        # Get summary
        summary = handler._store.generate_summary()
        assert summary.total_failures == 5

    def test_recovery_decision_matrix_coverage(self, handler):
        """Test various failure type + severity combinations."""
        test_cases = [
            # (failure_type, severity, expected_action)
            (FailureType.TOOL_EXECUTION_FAILURE, SeverityLevel.LOW, RecoveryAction.RETRY),
            (FailureType.TOOL_EXECUTION_FAILURE, SeverityLevel.HIGH, RecoveryAction.FALLBACK),
            (FailureType.ROUTING_MISS, SeverityLevel.MEDIUM, RecoveryAction.ESCALATE),
            (FailureType.SCHEMA_VIOLATION, SeverityLevel.CRITICAL, RecoveryAction.HALT),
            (FailureType.DETERMINISM_VIOLATION, SeverityLevel.HIGH, RecoveryAction.ROLLBACK),
            (FailureType.IMPLICIT_STATE_DETECTED, SeverityLevel.MEDIUM, RecoveryAction.COMPENSATE),
        ]

        for failure_type, severity, expected_action in test_cases:
            record = FailureRecord(
                failure_id=f"fail_{failure_type.value}_{severity.value}",
                entity_id="entity_test",
                failure_type=failure_type,
                severity=severity,
                detected_at="2026-04-14T00:00:00Z",
                detected_by="test_actor",
                input_snapshot={},
                stack_trace=None,
                recovery_action=None,
                recovery_status=RecoveryStatus.PENDING,
                temporal_context=None,
                trace_id="trace_test",
            )
            action = handler.select_recovery_action(record)
            assert action == expected_action, f"Failed for {failure_type.value} + {severity.value}"

    def test_failure_record_persistence(self, handler, tmp_path):
        """Failure records persist to JSONL file."""
        store_path = tmp_path / "failure_log.jsonl"

        # Create failure
        error = RuntimeError("Persistent error")
        handler.handle_failure(
            entity_id="entity_persist",
            error=error,
            context={},
            detected_by="test_actor",
            executed_by="test_actor",
        )

        # Verify file exists and has content
        assert store_path.exists()
        with open(store_path, "r") as f:
            lines = f.readlines()
        assert len(lines) >= 1

    def test_trace_id_correlation(self, handler):
        """Failures can be queried by trace_id."""
        trace_id = "trace_correlation_test"

        # Create multiple failures with same trace_id
        for i in range(3):
            error = RuntimeError(f"Error {i}")
            handler.handle_failure(
                entity_id=f"entity_{i}",
                error=error,
                context={},
                detected_by="test_actor",
                executed_by="test_actor",
                trace_id=trace_id,
            )

        # Query by trace_id
        results = handler._store.get_by_trace_id(trace_id)
        assert len(results) == 3
