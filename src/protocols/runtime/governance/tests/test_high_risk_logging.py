"""
WQ-UNI-077 — AI High-Risk Logging & Oversight Engine: Test Suite

Tests for schema, store, and service layers.

Admissibility criteria validated:
    - All high-risk decisions logged with full traceability
    - Human oversight interactions captured
    - API-level decision trace coverage achieved
    - Deterministic and reproducible logging
    - Missing logs result in failure state
"""

from __future__ import annotations

import pytest
from unittest.mock import Mock
from datetime import datetime, timezone

from src.protocols.runtime.governance.high_risk_log_schema import (
    LogType,
    OversightLevel,
    OversightType,
    ValidationStatus,
    LogRecord,
    OversightRecord,
    LogValidationResult,
    LoggingSummary,
    LOG_TYPES,
    OVERSIGHT_LEVELS,
    OVERSIGHT_TYPES,
    VALIDATION_STATUSES,
)
from src.protocols.runtime.governance.high_risk_log_store import (
    HighRiskLogStore,
    get_high_risk_log_store,
)
from src.protocols.runtime.governance.high_risk_logger import (
    HighRiskLogger,
    get_high_risk_logger,
    _RISK_TIER_TO_OVERSIGHT,
)


# ---------------------------------------------------------------------------
# Schema Tests
# ---------------------------------------------------------------------------

class TestLogType:
    """Test closed taxonomy enum."""

    def test_all_log_types_defined(self):
        """All log types are present in closed taxonomy."""
        expected_types = {
            "decision_log", "oversight_interaction", "api_call",
            "human_review", "autonomous_action", "exception_log",
            "system_state", "data_input", "output_generated", "risk_assessment",
        }
        actual_types = {t.value for t in LOG_TYPES}
        assert expected_types == actual_types

    def test_enum_values_are_strings(self):
        """All enum values are strings for JSON serialization."""
        for log_type in LOG_TYPES:
            assert isinstance(log_type.value, str)

    def test_frozen_set_is_immutable(self):
        """LOG_TYPES is immutable."""
        with pytest.raises(AttributeError):
            LOG_TYPES.add("new_type")  # type: ignore


class TestOversightLevel:
    """Test oversight level enum."""

    def test_all_oversight_levels_defined(self):
        """All oversight levels are present."""
        expected_levels = {"none", "notification", "review", "approval_required", "continuous_supervision"}
        actual_levels = {t.value for t in OVERSIGHT_LEVELS}
        assert expected_levels == actual_levels

    def test_frozen_set_is_immutable(self):
        """OVERSIGHT_LEVELS is immutable."""
        with pytest.raises(AttributeError):
            OVERSIGHT_LEVELS.add("super_review")  # type: ignore


class TestOversightType:
    """Test oversight type enum."""

    def test_all_oversight_types_defined(self):
        """All oversight types are present."""
        expected_types = {"review", "approval", "rejection", "modification", "escalation"}
        actual_types = {t.value for t in OVERSIGHT_TYPES}
        assert expected_types == actual_types

    def test_frozen_set_is_immutable(self):
        """OVERSIGHT_TYPES is immutable."""
        with pytest.raises(AttributeError):
            OVERSIGHT_TYPES.add("ignore")  # type: ignore


class TestValidationStatus:
    """Test validation status enum."""

    def test_all_validation_statuses_defined(self):
        """All validation statuses are present."""
        expected_statuses = {"complete", "incomplete", "critical_gap"}
        actual_statuses = {t.value for t in VALIDATION_STATUSES}
        assert expected_statuses == actual_statuses

    def test_frozen_set_is_immutable(self):
        """VALIDATION_STATUSES is immutable."""
        with pytest.raises(AttributeError):
            VALIDATION_STATUSES.add("partial")  # type: ignore


class TestLogRecord:
    """Test immutable log record."""

    def test_creation_with_required_fields(self):
        """LogRecord can be created with required fields."""
        record = LogRecord(
            log_id="log_001",
            system_id="sys_001",
            log_type=LogType.DECISION_LOG,
            oversight_level=OversightLevel.APPROVAL_REQUIRED,
            decision_data={"input": "test", "output": "result"},
            logged_at="2026-04-14T00:00:00Z",
            logged_by="actor_001",
        )
        assert record.log_id == "log_001"
        assert record.system_id == "sys_001"
        assert record.log_type == LogType.DECISION_LOG
        assert record.oversight_level == OversightLevel.APPROVAL_REQUIRED

    def test_immutability(self):
        """LogRecord is frozen — cannot modify after creation."""
        record = LogRecord(
            log_id="log_001",
            system_id="sys_001",
            log_type=LogType.DECISION_LOG,
            oversight_level=OversightLevel.REVIEW,
            decision_data={},
            logged_at="2026-04-14T00:00:00Z",
            logged_by="actor_001",
        )
        with pytest.raises(Exception):  # dataclass.FrozenInstanceError
            record.system_id = "sys_002"  # type: ignore

    def test_to_dict_serializes_correctly(self):
        """to_dict() returns JSON-safe dict."""
        record = LogRecord(
            log_id="log_001",
            system_id="sys_001",
            log_type=LogType.DECISION_LOG,
            oversight_level=OversightLevel.APPROVAL_REQUIRED,
            decision_data={"key": "value"},
            logged_at="2026-04-14T00:00:00Z",
            logged_by="actor_001",
            human_actor="human_001",
            oversight_action="approved",
            temporal_validity="2026-04-14/2026-12-31",
            deterministic_hash="abc123",
            trace_id="trace_001",
        )
        d = record.to_dict()
        assert d["log_id"] == "log_001"
        assert d["log_type"] == "decision_log"
        assert d["oversight_level"] == "approval_required"
        assert d["human_actor"] == "human_001"
        assert d["deterministic_hash"] == "abc123"

    def test_from_dict_deserializes_correctly(self):
        """from_dict() creates LogRecord from dict."""
        data = {
            "log_id": "log_001",
            "system_id": "sys_001",
            "log_type": "decision_log",
            "oversight_level": "review",
            "decision_data": {"input": "test"},
            "logged_at": "2026-04-14T00:00:00Z",
            "logged_by": "actor_001",
            "human_actor": None,
            "oversight_action": None,
            "temporal_validity": None,
            "deterministic_hash": "",
            "trace_id": "trace_001",
        }
        record = LogRecord.from_dict(data)
        assert record.log_id == "log_001"
        assert record.log_type == LogType.DECISION_LOG
        assert record.oversight_level == OversightLevel.REVIEW

    def test_optional_fields_default(self):
        """Optional fields have correct defaults."""
        record = LogRecord(
            log_id="log_001",
            system_id="sys_001",
            log_type=LogType.API_CALL,
            oversight_level=OversightLevel.NOTIFICATION,
            decision_data={},
            logged_at="2026-04-14T00:00:00Z",
            logged_by="actor_001",
        )
        assert record.human_actor is None
        assert record.oversight_action is None
        assert record.temporal_validity is None
        assert record.deterministic_hash == ""
        assert record.trace_id == ""


class TestOversightRecord:
    """Test immutable oversight record."""

    def test_creation_with_required_fields(self):
        """OversightRecord can be created with required fields."""
        record = OversightRecord(
            oversight_id="oversight_001",
            log_id="log_001",
            oversight_type=OversightType.APPROVAL,
            oversight_outcome="approved",
            overseer_id="human_001",
            overseer_reason="Decision aligns with guidelines",
            oversight_timestamp="2026-04-14T00:00:00Z",
            original_decision={"output": "test"},
        )
        assert record.oversight_id == "oversight_001"
        assert record.oversight_type == OversightType.APPROVAL
        assert record.overseer_id == "human_001"

    def test_immutability(self):
        """OversightRecord is frozen."""
        record = OversightRecord(
            oversight_id="oversight_001",
            log_id="log_001",
            oversight_type=OversightType.APPROVAL,
            oversight_outcome="approved",
            overseer_id="human_001",
            overseer_reason="reason",
            oversight_timestamp="2026-04-14T00:00:00Z",
            original_decision={},
        )
        with pytest.raises(Exception):
            record.oversight_outcome = "rejected"  # type: ignore

    def test_to_dict_serializes_correctly(self):
        """to_dict() returns JSON-safe dict."""
        record = OversightRecord(
            oversight_id="oversight_001",
            log_id="log_001",
            oversight_type=OversightType.MODIFICATION,
            oversight_outcome="modified",
            overseer_id="human_001",
            overseer_reason="Adjusted threshold",
            oversight_timestamp="2026-04-14T00:00:00Z",
            original_decision={"threshold": 0.5},
            modified_decision={"threshold": 0.7},
        )
        d = record.to_dict()
        assert d["oversight_type"] == "modification"
        assert d["oversight_outcome"] == "modified"
        assert d["modified_decision"] == {"threshold": 0.7}

    def test_from_dict_with_modified_decision(self):
        """from_dict() handles modified_decision."""
        data = {
            "oversight_id": "oversight_001",
            "log_id": "log_001",
            "oversight_type": "modification",
            "oversight_outcome": "modified",
            "overseer_id": "human_001",
            "overseer_reason": "Adjusted",
            "oversight_timestamp": "2026-04-14T00:00:00Z",
            "original_decision": {"threshold": 0.5},
            "modified_decision": {"threshold": 0.7},
        }
        record = OversightRecord.from_dict(data)
        assert record.oversight_type == OversightType.MODIFICATION
        assert record.modified_decision == {"threshold": 0.7}


class TestLogValidationResult:
    """Test log validation result."""

    def test_validation_result_creation(self):
        """LogValidationResult can be created."""
        result = LogValidationResult(
            validation_id="validation_001",
            system_id="sys_001",
            logs_validated=10,
            logs_missing=0,
            oversight_gaps=2,
            validation_status=ValidationStatus.INCOMPLETE,
            missing_log_types=[],
            validated_at="2026-04-14T00:00:00Z",
            validated_by="validator_001",
        )
        assert result.logs_validated == 10
        assert result.oversight_gaps == 2
        assert result.validation_status == ValidationStatus.INCOMPLETE

    def test_to_dict_serializes_correctly(self):
        """to_dict() returns JSON-safe dict."""
        result = LogValidationResult(
            validation_id="validation_001",
            system_id="sys_001",
            logs_validated=5,
            logs_missing=1,
            oversight_gaps=1,
            validation_status=ValidationStatus.CRITICAL_GAP,
            missing_log_types=["decision_log"],
            validated_at="2026-04-14T00:00:00Z",
            validated_by="validator_001",
        )
        d = result.to_dict()
        assert d["validation_status"] == "critical_gap"
        assert d["missing_log_types"] == ["decision_log"]


class TestLoggingSummary:
    """Test logging summary."""

    def test_summary_creation(self):
        """LoggingSummary can be created."""
        summary = LoggingSummary(
            summary_id="summary_001",
            system_id="sys_001",
            generated_at="2026-04-14T00:00:00Z",
            total_logs=20,
            by_type={"decision_log": 10, "api_call": 10},
            by_oversight_level={"approval_required": 10, "review": 10},
            oversight_completed=15,
            oversight_pending=5,
            deterministic_hash="abc123",
        )
        assert summary.total_logs == 20
        assert summary.oversight_completed == 15
        assert summary.oversight_pending == 5


# ---------------------------------------------------------------------------
# Store Tests
# ---------------------------------------------------------------------------

class TestHighRiskLogStore:
    """Test append-only high-risk log store."""

    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create store with temp paths."""
        logs_path = tmp_path / "high_risk_logs.jsonl"
        oversight_path = tmp_path / "oversight_logs.jsonl"
        store = HighRiskLogStore(logs_path=logs_path, oversight_path=oversight_path)
        return store, logs_path, oversight_path

    def test_append_log(self, temp_store):
        """LogRecord can be appended."""
        store, logs_path, _ = temp_store
        record = LogRecord(
            log_id="log_001",
            system_id="sys_001",
            log_type=LogType.DECISION_LOG,
            oversight_level=OversightLevel.REVIEW,
            decision_data={},
            logged_at="2026-04-14T00:00:00Z",
            logged_by="actor_001",
        )
        store.append(record)
        assert len(store.get_all()) == 1

    def test_append_oversight(self, temp_store):
        """OversightRecord can be appended."""
        store, _, oversight_path = temp_store
        oversight = OversightRecord(
            oversight_id="oversight_001",
            log_id="log_001",
            oversight_type=OversightType.APPROVAL,
            oversight_outcome="approved",
            overseer_id="human_001",
            overseer_reason="reason",
            oversight_timestamp="2026-04-14T00:00:00Z",
            original_decision={},
        )
        store.append_oversight(oversight)
        assert len(store.get_all_oversight()) == 1

    def test_get_by_system_id(self, temp_store):
        """Lookup by system_id works."""
        store, _, _ = temp_store
        r1 = LogRecord(
            log_id="log_001", system_id="sys_001",
            log_type=LogType.DECISION_LOG, oversight_level=OversightLevel.REVIEW,
            decision_data={}, logged_at="2026-04-14T00:00:00Z", logged_by="actor_001",
        )
        r2 = LogRecord(
            log_id="log_002", system_id="sys_001",
            log_type=LogType.API_CALL, oversight_level=OversightLevel.NOTIFICATION,
            decision_data={}, logged_at="2026-04-14T00:00:00Z", logged_by="actor_001",
        )
        store.append(r1)
        store.append(r2)

        results = store.get_by_system_id("sys_001")
        assert len(results) == 2

    def test_get_by_log_type(self, temp_store):
        """Lookup by log_type works."""
        store, _, _ = temp_store
        r1 = LogRecord(
            log_id="log_001", system_id="sys_001",
            log_type=LogType.DECISION_LOG, oversight_level=OversightLevel.REVIEW,
            decision_data={}, logged_at="2026-04-14T00:00:00Z", logged_by="actor_001",
        )
        r2 = LogRecord(
            log_id="log_002", system_id="sys_002",
            log_type=LogType.API_CALL, oversight_level=OversightLevel.NOTIFICATION,
            decision_data={}, logged_at="2026-04-14T00:00:00Z", logged_by="actor_001",
        )
        store.append(r1)
        store.append(r2)

        decision_logs = store.get_by_log_type(LogType.DECISION_LOG)
        assert len(decision_logs) == 1

    def test_get_by_oversight_level(self, temp_store):
        """Lookup by oversight_level works."""
        store, _, _ = temp_store
        r1 = LogRecord(
            log_id="log_001", system_id="sys_001",
            log_type=LogType.DECISION_LOG, oversight_level=OversightLevel.APPROVAL_REQUIRED,
            decision_data={}, logged_at="2026-04-14T00:00:00Z", logged_by="actor_001",
        )
        r2 = LogRecord(
            log_id="log_002", system_id="sys_002",
            log_type=LogType.API_CALL, oversight_level=OversightLevel.NOTIFICATION,
            decision_data={}, logged_at="2026-04-14T00:00:00Z", logged_by="actor_001",
        )
        store.append(r1)
        store.append(r2)

        approval_required = store.get_by_oversight_level(OversightLevel.APPROVAL_REQUIRED)
        assert len(approval_required) == 1

    def test_get_oversight_for_log(self, temp_store):
        """Oversight lookup by log_id works."""
        store, _, _ = temp_store
        oversight = OversightRecord(
            oversight_id="oversight_001",
            log_id="log_001",
            oversight_type=OversightType.APPROVAL,
            oversight_outcome="approved",
            overseer_id="human_001",
            overseer_reason="reason",
            oversight_timestamp="2026-04-14T00:00:00Z",
            original_decision={},
        )
        store.append_oversight(oversight)

        result = store.get_oversight_for_log("log_001")
        assert result is not None
        assert result.oversight_id == "oversight_001"

    def test_get_logs_missing_oversight(self, temp_store):
        """Returns logs requiring oversight without it."""
        store, _, _ = temp_store
        r1 = LogRecord(
            log_id="log_001", system_id="sys_001",
            log_type=LogType.DECISION_LOG, oversight_level=OversightLevel.REVIEW,
            decision_data={}, logged_at="2026-04-14T00:00:00Z", logged_by="actor_001",
        )
        r2 = LogRecord(
            log_id="log_002", system_id="sys_002",
            log_type=LogType.DECISION_LOG, oversight_level=OversightLevel.NONE,
            decision_data={}, logged_at="2026-04-14T00:00:00Z", logged_by="actor_001",
        )
        store.append(r1)
        store.append(r2)

        missing = store.get_logs_missing_oversight()
        assert len(missing) == 1
        assert missing[0].log_id == "log_001"

    def test_append_none_raises(self, temp_store):
        """Appending None raises ValueError."""
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="cannot be None"):
            store.append(None)  # type: ignore

    def test_append_oversight_none_raises(self, temp_store):
        """Appending None oversight raises ValueError."""
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="cannot be None"):
            store.append_oversight(None)  # type: ignore

    def test_generate_validation_result_complete(self, temp_store):
        """Validation result shows complete when no gaps."""
        store, _, _ = temp_store
        r1 = LogRecord(
            log_id="log_001", system_id="sys_001",
            log_type=LogType.DECISION_LOG, oversight_level=OversightLevel.NONE,
            decision_data={}, logged_at="2026-04-14T00:00:00Z", logged_by="actor_001",
        )
        store.append(r1)

        result = store.generate_validation_result("sys_001", "validator")
        assert result.validation_status == ValidationStatus.COMPLETE

    def test_generate_validation_result_critical_gap(self, temp_store):
        """Validation result shows critical_gap for high-risk oversight gaps."""
        store, _, _ = temp_store
        r1 = LogRecord(
            log_id="log_001", system_id="sys_001",
            log_type=LogType.DECISION_LOG, oversight_level=OversightLevel.APPROVAL_REQUIRED,
            decision_data={}, logged_at="2026-04-14T00:00:00Z", logged_by="actor_001",
        )
        store.append(r1)

        result = store.generate_validation_result("sys_001", "validator")
        assert result.validation_status == ValidationStatus.CRITICAL_GAP

    def test_generate_summary(self, temp_store):
        """Summary generation returns correct statistics."""
        store, _, _ = temp_store
        r1 = LogRecord(
            log_id="log_001", system_id="sys_001",
            log_type=LogType.DECISION_LOG, oversight_level=OversightLevel.REVIEW,
            decision_data={}, logged_at="2026-04-14T00:00:00Z", logged_by="actor_001",
        )
        r2 = LogRecord(
            log_id="log_002", system_id="sys_001",
            log_type=LogType.API_CALL, oversight_level=OversightLevel.NOTIFICATION,
            decision_data={}, logged_at="2026-04-14T00:00:00Z", logged_by="actor_001",
        )
        store.append(r1)
        store.append(r2)

        summary = store.generate_summary("sys_001")
        assert summary.total_logs == 2
        assert summary.by_type["decision_log"] == 1
        assert summary.by_type["api_call"] == 1


# ---------------------------------------------------------------------------
# Service Tests
# ---------------------------------------------------------------------------

class TestHighRiskLogger:
    """Test high-risk logger service."""

    @pytest.fixture
    def logger(self, tmp_path):
        """Create logger with temp store and mock trace emitter."""
        logs_path = tmp_path / "high_risk_logs.jsonl"
        oversight_path = tmp_path / "oversight_logs.jsonl"
        store = HighRiskLogStore(logs_path=logs_path, oversight_path=oversight_path)
        mock_trace = Mock()
        return HighRiskLogger(store=store, trace_emitter=mock_trace), mock_trace, store

    def test_log_decision_creates_record(self, logger):
        """log_decision creates LogRecord."""
        log, mock_trace, store = logger
        record = log.log_decision(
            system_id="sys_001",
            decision_inputs={"input": "test"},
            decision_outputs={"output": "result"},
            risk_tier="high",
            logged_by="actor_001",
        )
        assert record.log_id is not None
        assert record.system_id == "sys_001"
        assert record.log_type == LogType.DECISION_LOG
        assert record.oversight_level == OversightLevel.APPROVAL_REQUIRED

    def test_log_decision_derives_oversight_from_risk(self, logger):
        """Oversight level derived from risk tier."""
        log, mock_trace, store = logger

        # High risk -> APPROVAL_REQUIRED
        r1 = log.log_decision(
            system_id="sys_001",
            decision_inputs={},
            decision_outputs={},
            risk_tier="high",
            logged_by="actor_001",
        )
        assert r1.oversight_level == OversightLevel.APPROVAL_REQUIRED

        # Medium risk -> REVIEW
        r2 = log.log_decision(
            system_id="sys_002",
            decision_inputs={},
            decision_outputs={},
            risk_tier="medium",
            logged_by="actor_001",
        )
        assert r2.oversight_level == OversightLevel.REVIEW

        # Low risk -> NOTIFICATION
        r3 = log.log_decision(
            system_id="sys_003",
            decision_inputs={},
            decision_outputs={},
            risk_tier="low",
            logged_by="actor_001",
        )
        assert r3.oversight_level == OversightLevel.NOTIFICATION

    def test_log_decision_custom_oversight_level(self, logger):
        """Custom oversight level overrides risk tier derivation."""
        log, mock_trace, store = logger
        record = log.log_decision(
            system_id="sys_001",
            decision_inputs={},
            decision_outputs={},
            risk_tier="low",
            oversight_level=OversightLevel.CONTINUOUS_SUPERVISION,
            logged_by="actor_001",
        )
        assert record.oversight_level == OversightLevel.CONTINUOUS_SUPERVISION

    def test_record_oversight_creates_record(self, logger):
        """record_oversight creates OversightRecord."""
        log, mock_trace, store = logger
        oversight = log.record_oversight(
            log_id="log_001",
            oversight_type=OversightType.APPROVAL,
            oversight_outcome="approved",
            overseer_id="human_001",
            overseer_reason="Decision aligns with guidelines",
            original_decision={"output": "test"},
        )
        assert oversight.oversight_id is not None
        assert oversight.log_id == "log_001"
        assert oversight.oversight_type == OversightType.APPROVAL
        assert oversight.overseer_id == "human_001"

    def test_validate_logging_compliance(self, logger):
        """validate_logging_compliance returns validation result."""
        log, mock_trace, store = logger
        log.log_decision(
            system_id="sys_001",
            decision_inputs={},
            decision_outputs={},
            risk_tier="high",
            logged_by="actor_001",
        )

        result = log.validate_logging_compliance("sys_001", "validator")
        assert result is not None
        assert result.validation_status == ValidationStatus.CRITICAL_GAP
        assert result.oversight_gaps == 1

    def test_get_logs_requiring_oversight(self, logger):
        """Returns logs needing oversight without it."""
        log, mock_trace, store = logger
        log.log_decision(
            system_id="sys_001",
            decision_inputs={},
            decision_outputs={},
            risk_tier="high",
            logged_by="actor_001",
        )

        requiring = log.get_logs_requiring_oversight("sys_001")
        assert len(requiring) == 1

    def test_trace_emitted_on_log_decision(self, logger):
        """log_decision emits trace event."""
        log, mock_trace, store = logger
        log.log_decision(
            system_id="sys_001",
            decision_inputs={},
            decision_outputs={},
            risk_tier="high",
            logged_by="actor_001",
        )
        assert mock_trace.emit.called
        call_args = mock_trace.emit.call_args
        assert call_args[1]["event_type"] == "high_risk_decision_logged"

    def test_trace_emitted_on_record_oversight(self, logger):
        """record_oversight emits trace event."""
        log, mock_trace, store = logger
        log.record_oversight(
            log_id="log_001",
            oversight_type=OversightType.APPROVAL,
            oversight_outcome="approved",
            overseer_id="human_001",
            overseer_reason="reason",
            original_decision={},
        )
        assert mock_trace.emit.called
        call_args = mock_trace.emit.call_args
        assert call_args[1]["event_type"] == "oversight_interaction_logged"

    def test_deterministic_hash_computed(self, logger):
        """Log records have deterministic hash."""
        log, mock_trace, store = logger
        r1 = log.log_decision(
            system_id="sys_001",
            decision_inputs={"input": "test"},
            decision_outputs={"output": "result"},
            risk_tier="high",
            logged_by="actor_001",
        )
        r2 = log.log_decision(
            system_id="sys_001",
            decision_inputs={"input": "test"},
            decision_outputs={"output": "result"},
            risk_tier="high",
            logged_by="actor_001",
        )
        # Same inputs produce same hash
        assert r1.deterministic_hash == r2.deterministic_hash

    def test_generate_summary(self, logger):
        """generate_summary returns logging summary."""
        log, mock_trace, store = logger
        log.log_decision(
            system_id="sys_001",
            decision_inputs={},
            decision_outputs={},
            risk_tier="high",
            logged_by="actor_001",
        )

        summary = log.generate_summary("sys_001")
        assert summary.total_logs == 1
        assert summary.system_id == "sys_001"


# ---------------------------------------------------------------------------
# Integration Tests
# ---------------------------------------------------------------------------

class TestHighRiskLoggingWorkflow:
    """Full workflow integration tests."""

    @pytest.fixture
    def logger(self, tmp_path):
        """Create logger with temp store."""
        logs_path = tmp_path / "high_risk_logs.jsonl"
        oversight_path = tmp_path / "oversight_logs.jsonl"
        store = HighRiskLogStore(logs_path=logs_path, oversight_path=oversight_path)
        return HighRiskLogger(store=store, trace_emitter=None)

    def test_full_logging_oversight_workflow(self, logger):
        """Full workflow: log decision → record oversight → validate."""
        # Log decision
        log_record = logger.log_decision(
            system_id="sys_workflow",
            decision_inputs={"patient_data": "test"},
            decision_outputs={"diagnosis": "condition_a"},
            risk_tier="high",
            logged_by="ai_system",
        )

        # Record oversight
        oversight_record = logger.record_oversight(
            log_id=log_record.log_id,
            oversight_type=OversightType.APPROVAL,
            oversight_outcome="approved",
            overseer_id="dr_smith",
            overseer_reason="Diagnosis consistent with symptoms",
            original_decision={"diagnosis": "condition_a"},
        )

        # Validate compliance
        result = logger.validate_logging_compliance("sys_workflow", "auditor")

        assert result.validation_status == ValidationStatus.COMPLETE
        assert result.oversight_gaps == 0

    def test_multiple_systems_summary(self, logger):
        """Multiple systems produce correct summaries."""
        for i in range(3):
            logger.log_decision(
                system_id=f"sys_{i}",
                decision_inputs={},
                decision_outputs={},
                risk_tier="high",
                logged_by="actor",
            )

        for i in range(3):
            summary = logger.generate_summary(f"sys_{i}")
            assert summary.total_logs == 1

    def test_risk_tier_oversight_matrix(self, logger):
        """Risk tier to oversight level matrix coverage."""
        matrix = {
            "high": OversightLevel.APPROVAL_REQUIRED,
            "medium": OversightLevel.REVIEW,
            "low": OversightLevel.NOTIFICATION,
        }

        for risk_tier, expected_oversight in matrix.items():
            record = logger.log_decision(
                system_id=f"sys_{risk_tier}",
                decision_inputs={},
                decision_outputs={},
                risk_tier=risk_tier,
                logged_by="actor",
            )
            assert record.oversight_level == expected_oversight

    def test_oversight_gap_detection(self, logger):
        """Oversight gaps correctly detected."""
        # Create multiple logs without oversight
        for i in range(5):
            logger.log_decision(
                system_id="sys_gaps",
                decision_inputs={},
                decision_outputs={},
                risk_tier="high",
                logged_by="actor",
            )

        # Add oversight for only some
        logs = logger._store.get_by_system_id("sys_gaps")
        for log in logs[:2]:
            logger.record_oversight(
                log_id=log.log_id,
                oversight_type=OversightType.APPROVAL,
                oversight_outcome="approved",
                overseer_id="human",
                overseer_reason="reason",
                original_decision={},
            )

        # Validate - should show gaps
        result = logger.validate_logging_compliance("sys_gaps", "auditor")
        assert result.oversight_gaps == 3  # 5 - 2 = 3

    def test_log_persistence(self, logger, tmp_path):
        """Logs persist to JSONL files."""
        logs_path = tmp_path / "high_risk_logs.jsonl"

        logger.log_decision(
            system_id="sys_persist",
            decision_inputs={},
            decision_outputs={},
            risk_tier="high",
            logged_by="actor",
        )

        assert logs_path.exists()
        with open(logs_path, "r") as f:
            lines = f.readlines()
        assert len(lines) >= 1
