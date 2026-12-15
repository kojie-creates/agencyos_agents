# WQ-UNI-172
"""
Tests for ControlViolationWriter integration in LogRetentionEngine.

Verifies:
  1. enforce_policy() on a non-compliant policy emits a ControlViolationRecord.
  2. enforce_policy() on a compliant policy does NOT emit a ControlViolationRecord.
  3. Emitted record has correct fields (control_id, rule_id, violation_type, blocked).
  4. Engine without control_writer does not raise on non-compliant policy.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.log_retention.engine import LogRetentionEngine
from src.protocols.runtime.compliance.log_retention.schema import (
    ComplianceFramework,
    LogRetentionPolicy,
    LogType,
    RetentionPeriod,
    RetentionTier,
)
from src.protocols.runtime.compliance.control_violation_writer import (
    ControlViolationRecord,
    ControlViolationWriter,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_mock_writer() -> MagicMock:
    writer = MagicMock(spec=ControlViolationWriter)
    writer.write.return_value = "evt-test-log-001"
    return writer


def _non_compliant_policy(log_type: LogType = LogType.ADMINISTRATOR_ACCESS) -> LogRetentionPolicy:
    """Policy with online retention below HITRUST minimum (1 year)."""
    return LogRetentionPolicy(
        policy_id="test-non-compliant",
        log_type=log_type,
        online_retention=RetentionPeriod(
            duration_years=0,  # below minimum
            tier=RetentionTier.ONLINE,
            description="Below minimum",
        ),
        archived_retention=RetentionPeriod(
            duration_years=0,  # below minimum
            tier=RetentionTier.ARCHIVED,
            description="Below minimum",
        ),
        compliance_framework=ComplianceFramework.HITRUST_CSF_09AD,
        ucl_014_reference="runtime.state.immutable_event_log (UCL-014)",
        notes="Non-compliant test policy",
    )


def _compliant_policy(log_type: LogType = LogType.ADMINISTRATOR_ACCESS) -> LogRetentionPolicy:
    """Policy meeting HITRUST minimum requirements."""
    return LogRetentionPolicy(
        policy_id="test-compliant",
        log_type=log_type,
        online_retention=RetentionPeriod(
            duration_years=1,
            tier=RetentionTier.ONLINE,
            description="HITRUST minimum",
        ),
        archived_retention=RetentionPeriod(
            duration_years=3,
            tier=RetentionTier.ARCHIVED,
            description="HITRUST minimum",
        ),
        compliance_framework=ComplianceFramework.HITRUST_CSF_09AD,
        ucl_014_reference="runtime.state.immutable_event_log (UCL-014)",
        notes="Compliant test policy",
    )


# ---------------------------------------------------------------------------
# Tests: violation path (non-compliant policy)
# ---------------------------------------------------------------------------

class TestLogRetentionViolationPath:
    """enforce_policy() on a non-compliant policy must emit a ControlViolationRecord."""

    def test_non_compliant_policy_emits_violation(self) -> None:
        writer = _make_mock_writer()
        engine = LogRetentionEngine(
            custom_policies=[_non_compliant_policy()],
            control_writer=writer,
        )

        result = engine.enforce_policy(LogType.ADMINISTRATOR_ACCESS)

        assert result["compliant"] is False
        writer.write.assert_called_once()
        _args, kwargs = writer.write.call_args
        violation: ControlViolationRecord = kwargs["violation"]

        assert violation.control_id == "UCL-014"
        assert violation.rule_id == "log-retention-policy-breach"
        assert violation.violation_type == "log_retention_violation"
        assert violation.actor_id == LogType.ADMINISTRATOR_ACCESS.value
        assert violation.blocked is False

    def test_violation_write_call_has_correct_trace_fields(self) -> None:
        writer = _make_mock_writer()
        engine = LogRetentionEngine(
            custom_policies=[_non_compliant_policy()],
            control_writer=writer,
        )

        engine.enforce_policy(LogType.ADMINISTRATOR_ACCESS)

        _args, kwargs = writer.write.call_args
        assert kwargs["trace_id"].startswith("log-retention-")
        assert kwargs["turn_number"] == 1
        assert kwargs["sequence"] == 1


# ---------------------------------------------------------------------------
# Tests: non-violation path (compliant policy)
# ---------------------------------------------------------------------------

class TestLogRetentionNonViolationPath:
    """enforce_policy() on a compliant policy must NOT emit a ControlViolationRecord."""

    def test_compliant_policy_does_not_emit(self) -> None:
        writer = _make_mock_writer()
        engine = LogRetentionEngine(
            custom_policies=[_compliant_policy()],
            control_writer=writer,
        )

        result = engine.enforce_policy(LogType.ADMINISTRATOR_ACCESS)

        assert result["compliant"] is True
        writer.write.assert_not_called()


# ---------------------------------------------------------------------------
# Tests: no control_writer — no exception
# ---------------------------------------------------------------------------

class TestLogRetentionNoWriter:
    """Engine without control_writer must not raise on non-compliant policy."""

    def test_no_writer_non_compliant_no_exception(self) -> None:
        engine = LogRetentionEngine(custom_policies=[_non_compliant_policy()])

        result = engine.enforce_policy(LogType.ADMINISTRATOR_ACCESS)

        assert result["compliant"] is False  # just returns the result, no crash


# ---------------------------------------------------------------------------
# Tests: mapper integration
# ---------------------------------------------------------------------------

class TestLogRetentionMapperEntry:
    """The violation_type must be resolvable via get_compliance_mapping."""

    def test_mapper_resolves_log_retention_violation(self) -> None:
        from src.protocols.runtime.compliance.invariant.compliance_violation_mapper import (
            get_compliance_mapping,
        )
        from src.protocols.runtime.compliance.invariant.enforcement_gate import ResolutionType

        entry = get_compliance_mapping("log_retention_violation")
        assert entry.control_id == "UCL-014"
        assert entry.resolution_type == ResolutionType.VALIDITY
