"""
Execution Path Validator — WQ-UNI-008
======================================
Validates that compliance evidence originates from the ImmutableEventLog
(real execution), not from test fixtures or synthetic data.

Design constraints:
- Evidence is valid only if it exists in the ImmutableEventLog with a
  non-test trace_id (not starting with "test_" or "fixture_").
- Stale evidence (evaluated_at > MAX_EVENT_AGE_SECONDS old) → UNVERIFIABLE.
- All outputs deterministic — no inferred states.
- ImmutableEventLog is constructor-injected; this module does not create log files.

Evidence sources are classified:
  REAL_EXECUTION:    Evidence trace_id found in ImmutableEventLog, non-test path.
  TEST_FIXTURE:      Evidence trace_id contains test path markers.
  STALE:             Evidence timestamp is too old (> MAX_EVENT_AGE_SECONDS).
  NOT_FOUND:         Evidence trace_id not found in ImmutableEventLog.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

# Maximum age (seconds) before an event log entry is considered stale.
MAX_EVENT_AGE_SECONDS: int = 3600  # 1 hour

# Prefixes that identify test/fixture trace IDs.
TEST_TRACE_PREFIXES = ("test_", "fixture_", "mock_", "stub_")


class EvidenceSource(str, Enum):
    """
    Classification of evidence origin.

    REAL_EXECUTION: Evidence comes from real ImmutableEventLog execution.
    TEST_FIXTURE:   Evidence trace_id has test/fixture prefix markers.
    STALE:          Evidence is too old to be considered valid.
    NOT_FOUND:      Evidence trace_id not found in the ImmutableEventLog.
    """
    REAL_EXECUTION = "real_execution"
    TEST_FIXTURE = "test_fixture"
    STALE = "stale"
    NOT_FOUND = "not_found"


@dataclass(frozen=True)
class ValidationResult:
    """
    Result of an execution path validation.

    Fields:
        is_valid:   True only if source is REAL_EXECUTION and not stale.
        source:     EvidenceSource classification.
        trace_id:   The trace_id that was validated.
        reason:     Human-readable explanation.
        event_id:   The matching event_id from the log (if found).
    """
    is_valid: bool
    source: EvidenceSource
    trace_id: str
    reason: str
    event_id: Optional[str]


class ExecutionPathValidator:
    """
    Validates compliance evidence against the ImmutableEventLog.

    Rejects evidence that:
      - Has test/fixture trace_id prefixes (test_, fixture_, mock_, stub_).
      - Is not found in the ImmutableEventLog.
      - Is stale (timestamp age > MAX_EVENT_AGE_SECONDS).

    Only evidence from real execution paths (non-test trace_ids present
    in the live ImmutableEventLog with a fresh timestamp) is accepted.

    Usage::

        validator = ExecutionPathValidator(event_log=log)
        result = validator.validate(trace_id="trace_abc123", event_type="rtk_cross_framework_violation")
    """

    def __init__(self, event_log: "ImmutableEventLog") -> None:
        """
        Initialize the validator.

        Parameters
        ----------
        event_log:
            A fully constructed ImmutableEventLog instance.
            The validator holds a reference but does not own the log lifecycle.
        """
        self._log = event_log

    def validate(
        self,
        trace_id: str,
        event_type: Optional[str] = None,
        max_age_seconds: int = MAX_EVENT_AGE_SECONDS,
    ) -> ValidationResult:
        """
        Validate that a trace_id corresponds to real execution evidence.

        Parameters
        ----------
        trace_id:
            The causal trace identifier to validate.
        event_type:
            Optional filter for event_type in the log (e.g. "rtk_cross_framework_violation").
        max_age_seconds:
            Maximum acceptable event age in seconds (default: MAX_EVENT_AGE_SECONDS).

        Returns
        -------
        ValidationResult
            Deterministic classification of the evidence origin.
        """
        # Reject test/fixture trace_ids immediately.
        lower_id = trace_id.lower()
        for prefix in TEST_TRACE_PREFIXES:
            if lower_id.startswith(prefix):
                return ValidationResult(
                    is_valid=False,
                    source=EvidenceSource.TEST_FIXTURE,
                    trace_id=trace_id,
                    reason=(
                        f"trace_id '{trace_id}' has a test/fixture prefix "
                        f"('{prefix}'). Evidence must originate from real execution."
                    ),
                    event_id=None,
                )

        # Query the ImmutableEventLog for events matching this trace_id.
        try:
            events = self._log.get_events(trace_id=trace_id)
        except Exception as exc:
            return ValidationResult(
                is_valid=False,
                source=EvidenceSource.NOT_FOUND,
                trace_id=trace_id,
                reason=f"ImmutableEventLog query failed for trace_id '{trace_id}': {exc}",
                event_id=None,
            )

        # Filter by event_type if requested.
        if event_type is not None:
            events = [e for e in events if e.event_type == event_type]

        if not events:
            return ValidationResult(
                is_valid=False,
                source=EvidenceSource.NOT_FOUND,
                trace_id=trace_id,
                reason=(
                    f"No events found in ImmutableEventLog for trace_id '{trace_id}'"
                    + (f" with event_type '{event_type}'" if event_type else "")
                    + "."
                ),
                event_id=None,
            )

        # Use the most recent event for staleness check.
        most_recent = max(events, key=lambda e: e.timestamp)
        now = datetime.now(timezone.utc)

        try:
            event_ts = datetime.fromisoformat(most_recent.timestamp)
            # Ensure timezone-aware for comparison.
            if event_ts.tzinfo is None:
                event_ts = event_ts.replace(tzinfo=timezone.utc)
            age_seconds = (now - event_ts).total_seconds()
        except (ValueError, TypeError):
            return ValidationResult(
                is_valid=False,
                source=EvidenceSource.STALE,
                trace_id=trace_id,
                reason=(
                    f"Event timestamp '{most_recent.timestamp}' for trace_id "
                    f"'{trace_id}' could not be parsed — classified as unverifiable."
                ),
                event_id=most_recent.event_id,
            )

        if age_seconds > max_age_seconds:
            return ValidationResult(
                is_valid=False,
                source=EvidenceSource.STALE,
                trace_id=trace_id,
                reason=(
                    f"Most recent event for trace_id '{trace_id}' is {age_seconds:.0f}s old "
                    f"(max allowed: {max_age_seconds}s). Evidence is stale — unverifiable."
                ),
                event_id=most_recent.event_id,
            )

        return ValidationResult(
            is_valid=True,
            source=EvidenceSource.REAL_EXECUTION,
            trace_id=trace_id,
            reason=f"Evidence validated against ImmutableEventLog for trace_id '{trace_id}'.",
            event_id=most_recent.event_id,
        )
