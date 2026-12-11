"""
OBEXGATE Exception Analytics — WQ-UNI-166
==========================================
Governed artifact — do not modify without architectural review.

Implements a governance health surface over stored exception records.
Detects systematic bypass patterns: repeat violations, repeat authorizers,
violations approaching escalation threshold, exhausted violations, and
stale REMEDIATION_IN_PROGRESS justifications.

Architecture:
  - PatternFlag            — closed enum of detectable pattern types
  - ViolationPattern       — frozen per-violation summary with flags
  - ExceptionAnalyticsReport — frozen governance health snapshot
  - ExceptionAnalyticsEngine — computes patterns from ExceptionRegistry

Design constraints:
  - No module-level singletons — ExceptionRegistry is injected
  - current_time always caller-provided for determinism
  - All dataclasses frozen=True
  - Depends only on: exception_registry (no circular imports)
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from src.protocols.runtime.compliance.invariant.exception_registry import (
    AttestationRecord,
    ExceptionEscalationState,
    ExceptionRegistry,
    JustificationType,
)
from src.protocols.runtime.compliance.invariant.criticality_review_queue import (
    REVIEW_QUEUE,
    ReviewRequestError,
)


# ---------------------------------------------------------------------------
# PatternFlag
# ---------------------------------------------------------------------------

class PatternFlag(str, Enum):
    REPEAT_VIOLATION    = "repeat_violation"      # same violation excepted N+ times without resolution
    REPEAT_AUTHORIZER   = "repeat_authorizer"     # same actor authorized N+ exceptions
    APPROACHING_LIMIT   = "approaching_limit"     # escalation state is ELEVATED
    EXHAUSTED           = "exhausted"             # escalation state is EXHAUSTED
    STALE_JUSTIFICATION = "stale_justification"   # REMEDIATION_IN_PROGRESS with expected_resolution_time in the past


# ---------------------------------------------------------------------------
# ViolationPattern
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ViolationPattern:
    violation_id: str
    control_id: str
    exception_count: int
    flags: tuple
    authorizers: tuple          # unique actor_ids who authorized exceptions
    escalation_state: ExceptionEscalationState
    latest_exception_at: str    # ISO8601 of most recent exception
    temporal_context: str


# ---------------------------------------------------------------------------
# ExceptionAnalyticsReport
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ExceptionAnalyticsReport:
    report_id: str
    generated_at: str
    total_exceptions: int
    active_exceptions: int
    expired_exceptions: int
    resolved_violations: int
    flagged_violations: tuple
    repeat_authorizers: tuple       # actor_ids with N+ authorizations
    health_status: str              # "healthy" | "degraded" | "critical"
    temporal_context: str


# ---------------------------------------------------------------------------
# ExceptionAnalyticsEngine
# ---------------------------------------------------------------------------

class ExceptionAnalyticsEngine:
    """
    Computes governance health patterns over an ExceptionRegistry.

    Pattern detection:
      - REPEAT_VIOLATION:    a (control_id, violation_id) pair has N+ exceptions
      - REPEAT_AUTHORIZER:   a single actor_id authorized N+ exceptions (across all violations)
      - APPROACHING_LIMIT:   escalation state for the pair is ELEVATED
      - EXHAUSTED:           escalation state for the pair is EXHAUSTED
      - STALE_JUSTIFICATION: exception has REMEDIATION_IN_PROGRESS justification and
                             expected_resolution_time is in the past (< current_time)

    Health status:
      - "healthy"  — no flags detected
      - "degraded" — any REPEAT_VIOLATION or APPROACHING_LIMIT flags (but no EXHAUSTED)
      - "critical" — any EXHAUSTED flag
    """

    REPEAT_VIOLATION_THRESHOLD: int = 3    # N+ exceptions = REPEAT_VIOLATION flag
    REPEAT_AUTHORIZER_THRESHOLD: int = 3   # N+ authorizations by same actor = flagged

    def __init__(self, exception_registry: ExceptionRegistry) -> None:
        self._registry = exception_registry

    def generate_report(self, current_time: str) -> ExceptionAnalyticsReport:
        """
        Compute and return a deterministic governance health snapshot.

        Parameters
        ----------
        current_time:
            ISO8601 timestamp (caller-provided for determinism). Used for
            active/expired classification and stale justification detection.

        Returns
        -------
        ExceptionAnalyticsReport
            Frozen snapshot of governance health at the given point in time.
        """
        current_dt = datetime.fromisoformat(current_time)
        if current_dt.tzinfo is None:
            current_dt = current_dt.replace(tzinfo=timezone.utc)

        all_records: list[AttestationRecord] = self._registry.get_all_records()

        # ── Counts ────────────────────────────────────────────────────────────
        total_exceptions = len(all_records)
        active_count = 0
        expired_count = 0
        for record in all_records:
            expires_dt = datetime.fromisoformat(record.expires_at)
            if expires_dt.tzinfo is None:
                expires_dt = expires_dt.replace(tzinfo=timezone.utc)
            if expires_dt > current_dt:
                active_count += 1
            else:
                expired_count += 1

        # ── Per-violation grouping ────────────────────────────────────────────
        # Group by (control_id, violation_id)
        from collections import defaultdict
        violation_records: dict[tuple, list[AttestationRecord]] = defaultdict(list)
        for record in all_records:
            key = (record.control_id, record.violation_id)
            violation_records[key].append(record)

        # ── Authorizer frequency (global) ─────────────────────────────────────
        authorizer_counts: dict[str, int] = defaultdict(int)
        for record in all_records:
            authorizer_counts[record.authorized_by] += 1

        global_repeat_authorizers = tuple(
            actor_id
            for actor_id, count in sorted(authorizer_counts.items())
            if count >= self.REPEAT_AUTHORIZER_THRESHOLD
        )

        # ── Resolved violation_ids (escalation counter reset to 0) ─────────────
        # A violation is "resolved" if record_resolution() was called — this
        # resets the escalation counter. We detect this by checking counter == 0
        # for pairs that have at least one record.
        # Access via public get_escalation_state() to avoid private field access.
        resolved_violation_ids: set[str] = set()
        for (control_id, violation_id) in violation_records:
            state = self._registry.get_escalation_state(control_id, violation_id)
            record_count = len(violation_records[(control_id, violation_id)])
            # If counter is NOMINAL (< ESCALATION_THRESHOLD=3) but records exist
            # in quantity that would normally be ELEVATED/EXHAUSTED, the counter
            # was reset — indicating resolution occurred.
            if state == ExceptionEscalationState.NOMINAL and record_count >= self.REPEAT_VIOLATION_THRESHOLD:
                resolved_violation_ids.add(violation_id)

        resolved_violations = len(resolved_violation_ids)

        # ── ViolationPattern construction ─────────────────────────────────────
        flagged: list[ViolationPattern] = []

        for (control_id, violation_id), records in sorted(violation_records.items()):
            exception_count = len(records)

            # Authorizers (unique, preserving first-seen order)
            seen_authorizers: list[str] = []
            seen_set: set[str] = set()
            for r in records:
                if r.authorized_by not in seen_set:
                    seen_authorizers.append(r.authorized_by)
                    seen_set.add(r.authorized_by)

            # Latest exception timestamp
            latest_exception_at = max(r.granted_at for r in records)

            # Escalation state
            escalation_state = self._registry.get_escalation_state(control_id, violation_id)

            # Flags
            flags: list[PatternFlag] = []

            if exception_count >= self.REPEAT_VIOLATION_THRESHOLD:
                # Only flag if not resolved (counter reset resets to 0)
                if violation_id not in resolved_violation_ids:
                    flags.append(PatternFlag.REPEAT_VIOLATION)

            if escalation_state == ExceptionEscalationState.ELEVATED:
                flags.append(PatternFlag.APPROACHING_LIMIT)

            if escalation_state == ExceptionEscalationState.EXHAUSTED:
                flags.append(PatternFlag.EXHAUSTED)

            # Check any record's authorizer is a global repeat authorizer
            for actor_id in seen_authorizers:
                if actor_id in global_repeat_authorizers:
                    if PatternFlag.REPEAT_AUTHORIZER not in flags:
                        flags.append(PatternFlag.REPEAT_AUTHORIZER)
                    break

            # STALE_JUSTIFICATION: REMEDIATION_IN_PROGRESS with expired expected_resolution_time
            for r in records:
                if r.justification_type == JustificationType.REMEDIATION_IN_PROGRESS:
                    resolution_time_str = r.justification_fields.get("expected_resolution_time")
                    if resolution_time_str:
                        try:
                            resolution_dt = datetime.fromisoformat(resolution_time_str)
                            if resolution_dt.tzinfo is None:
                                resolution_dt = resolution_dt.replace(tzinfo=timezone.utc)
                            if resolution_dt < current_dt:
                                if PatternFlag.STALE_JUSTIFICATION not in flags:
                                    flags.append(PatternFlag.STALE_JUSTIFICATION)
                        except (ValueError, TypeError):
                            pass

            if flags:
                pattern = ViolationPattern(
                    violation_id=violation_id,
                    control_id=control_id,
                    exception_count=exception_count,
                    flags=tuple(flags),
                    authorizers=tuple(seen_authorizers),
                    escalation_state=escalation_state,
                    latest_exception_at=latest_exception_at,
                    temporal_context=current_time,
                )
                flagged.append(pattern)

                # WQ-UNI-186: Emit review request for REPEAT_VIOLATION or EXHAUSTED
                # Only for Tier-2/3 controls (Tier-1 exceptions are not possible)
                if PatternFlag.REPEAT_VIOLATION in flags or PatternFlag.EXHAUSTED in flags:
                    try:
                        REVIEW_QUEUE.add_request(
                            control_id=control_id,
                            trigger_pattern=PatternFlag.REPEAT_VIOLATION.value if PatternFlag.REPEAT_VIOLATION in flags else PatternFlag.EXHAUSTED.value,
                            exception_count=exception_count,
                            escalation_state=escalation_state,
                        )
                    except ReviewRequestError:
                        # Duplicate pending request already exists — silently ignore
                        pass

        # ── Health status ──────────────────────────────────────────────────────
        all_flags: set[PatternFlag] = set()
        for vp in flagged:
            all_flags.update(vp.flags)

        if PatternFlag.EXHAUSTED in all_flags:
            health_status = "critical"
        elif (PatternFlag.REPEAT_VIOLATION in all_flags
              or PatternFlag.APPROACHING_LIMIT in all_flags):
            health_status = "degraded"
        else:
            health_status = "healthy"

        report_id = os.urandom(16).hex()

        return ExceptionAnalyticsReport(
            report_id=report_id,
            generated_at=current_time,
            total_exceptions=total_exceptions,
            active_exceptions=active_count,
            expired_exceptions=expired_count,
            resolved_violations=resolved_violations,
            flagged_violations=tuple(flagged),
            repeat_authorizers=global_repeat_authorizers,
            health_status=health_status,
            temporal_context=current_time,
        )
