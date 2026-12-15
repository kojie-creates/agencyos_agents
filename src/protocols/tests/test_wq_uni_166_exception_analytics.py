"""
Tests for WQ-UNI-166 — OBEXGATE Exception Analytics

Covers:
  1. Empty registry returns clean report (healthy, all zeros)
  2. REPEAT_VIOLATION detected when same (control_id, violation_id) has N+ exceptions
  3. REPEAT_VIOLATION not flagged when below threshold
  4. REPEAT_AUTHORIZER detected when same actor authorized N+ exceptions
  5. APPROACHING_LIMIT detected when escalation state is ELEVATED
  6. EXHAUSTED detected when escalation state is EXHAUSTED
  7. STALE_JUSTIFICATION detected for REMEDIATION_IN_PROGRESS with past expected_resolution_time
  8. STALE_JUSTIFICATION not triggered for REMEDIATION_IN_PROGRESS with future expected_resolution_time
  9. Health status: healthy with no flags
 10. Health status: degraded with REPEAT_VIOLATION flag
 11. Health status: degraded with APPROACHING_LIMIT flag
 12. Health status: critical with EXHAUSTED flag
 13. active/expired counts correct
 14. repeat_authorizers in report matches actors at or above threshold
 15. Multiple flags on one violation
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock

from src.protocols.runtime.compliance.invariant.exception_registry import (
    ExceptionRegistry,
    JustificationType,
    ExceptionEscalationState,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import ResolutionType
from src.protocols.runtime.compliance.invariant.exception_analytics import (
    ExceptionAnalyticsEngine,
    ExceptionAnalyticsReport,
    PatternFlag,
    ViolationPattern,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PAST_TIME   = "2020-01-01T00:00:00+00:00"
FUTURE_TIME = "2099-12-31T23:59:59+00:00"
CURRENT_TIME = "2026-04-15T12:00:00+00:00"

# Exception-eligible control (T2/T3)
CONTROL_ID = "UCL-003"
# A different exception-eligible control
CONTROL_ID_B = "UCL-007"


def _remediation_fields(
    expected_resolution_time: str = FUTURE_TIME,
    target_condition_id: str = "cond-001",
    responsible_actor: str = "actor-resp",
) -> dict:
    return {
        "target_condition_id": target_condition_id,
        "responsible_actor": responsible_actor,
        "expected_resolution_time": expected_resolution_time,
    }


def _migration_fields() -> dict:
    return {
        "migration_wq_id": "WQ-MIG-001",
        "window_start": PAST_TIME,
        "window_end": FUTURE_TIME,
    }


def _consequence_owner() -> str:
    return "engineering"


def _accountable_role() -> str:
    return "engineering"


def _ownership_basis() -> str:
    return "Policy authority over remediation execution"


def _authorize(
    registry: ExceptionRegistry,
    violation_id: str,
    control_id: str = CONTROL_ID,
    authorized_by: str = "actor-default",
    justification_type: JustificationType = JustificationType.APPROVED_MIGRATION_WINDOW,
    justification_fields: dict | None = None,
    expires_at: str = FUTURE_TIME,
):
    """Helper: authorize an exception bypassing the UCL registry lookup."""
    if justification_fields is None:
        justification_fields = _migration_fields()

    with patch(
        "runtime.compliance.invariant.exception_registry.is_exception_eligible",
        return_value=True,
    ), patch(
        "runtime.compliance.invariant.exception_registry.governance_plane_authorization_gate",
        return_value=None,
    ):
        return registry.authorize_exception(
            violation_id=violation_id,
            control_id=control_id,
            resolution_type=ResolutionType.VALIDITY,
            justification_type=justification_type,
            justification_fields=justification_fields,
            authorized_by=authorized_by,
            authority_basis="test-authority",
            expires_at=expires_at,
            scope="test-scope",
            consequence_owner=_consequence_owner(),
            accountable_role=_accountable_role(),
            ownership_basis=_ownership_basis(),
        )


# ---------------------------------------------------------------------------
# Test 1: Empty registry
# ---------------------------------------------------------------------------

def test_empty_registry_returns_clean_report():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)
    report = engine.generate_report(CURRENT_TIME)

    assert isinstance(report, ExceptionAnalyticsReport)
    assert report.total_exceptions == 0
    assert report.active_exceptions == 0
    assert report.expired_exceptions == 0
    assert report.resolved_violations == 0
    assert report.flagged_violations == ()
    assert report.repeat_authorizers == ()
    assert report.health_status == "healthy"
    assert report.generated_at == CURRENT_TIME
    assert report.report_id  # non-empty


# ---------------------------------------------------------------------------
# Test 2: REPEAT_VIOLATION detected at threshold
# ---------------------------------------------------------------------------

def test_repeat_violation_detected():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)
    threshold = ExceptionAnalyticsEngine.REPEAT_VIOLATION_THRESHOLD

    for i in range(threshold):
        _authorize(registry, violation_id="viol-repeat", authorized_by=f"actor-{i}")

    report = engine.generate_report(CURRENT_TIME)
    flagged_ids = [vp.violation_id for vp in report.flagged_violations]
    assert "viol-repeat" in flagged_ids

    vp = next(vp for vp in report.flagged_violations if vp.violation_id == "viol-repeat")
    assert PatternFlag.REPEAT_VIOLATION in vp.flags
    assert vp.exception_count == threshold


# ---------------------------------------------------------------------------
# Test 3: REPEAT_VIOLATION not flagged below threshold
# ---------------------------------------------------------------------------

def test_repeat_violation_not_flagged_below_threshold():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)
    threshold = ExceptionAnalyticsEngine.REPEAT_VIOLATION_THRESHOLD

    for i in range(threshold - 1):
        _authorize(registry, violation_id="viol-few", authorized_by=f"actor-{i}")

    report = engine.generate_report(CURRENT_TIME)
    flagged_ids = [vp.violation_id for vp in report.flagged_violations]
    assert "viol-few" not in flagged_ids


# ---------------------------------------------------------------------------
# Test 4: REPEAT_AUTHORIZER detected
# ---------------------------------------------------------------------------

def test_repeat_authorizer_detected():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)
    threshold = ExceptionAnalyticsEngine.REPEAT_AUTHORIZER_THRESHOLD

    for i in range(threshold):
        _authorize(
            registry,
            violation_id=f"viol-auth-{i}",
            authorized_by="actor-prolific",
        )

    report = engine.generate_report(CURRENT_TIME)
    assert "actor-prolific" in report.repeat_authorizers

    # At least one flagged violation has REPEAT_AUTHORIZER
    flagged_flags = {f for vp in report.flagged_violations for f in vp.flags}
    assert PatternFlag.REPEAT_AUTHORIZER in flagged_flags


# ---------------------------------------------------------------------------
# Test 5: APPROACHING_LIMIT detected when escalation state is ELEVATED
# ---------------------------------------------------------------------------

def test_approaching_limit_detected():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)

    # Force escalation counter to ELEVATED range
    # ESCALATION_THRESHOLD = 3, EXHAUSTION_THRESHOLD = 5
    for i in range(ExceptionRegistry.ESCALATION_THRESHOLD):
        _authorize(registry, violation_id="viol-elevated", authorized_by=f"actor-{i}")

    state = registry.get_escalation_state(CONTROL_ID, "viol-elevated")
    assert state == ExceptionEscalationState.ELEVATED

    report = engine.generate_report(CURRENT_TIME)
    vp = next(
        (vp for vp in report.flagged_violations if vp.violation_id == "viol-elevated"),
        None,
    )
    assert vp is not None
    assert PatternFlag.APPROACHING_LIMIT in vp.flags
    assert vp.escalation_state == ExceptionEscalationState.ELEVATED


# ---------------------------------------------------------------------------
# Test 6: EXHAUSTED detected
# ---------------------------------------------------------------------------

def test_exhausted_detected():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)

    # Fill up to EXHAUSTION_THRESHOLD - 1 (last authorize before EXHAUSTED)
    for i in range(ExceptionRegistry.EXHAUSTION_THRESHOLD - 1):
        _authorize(registry, violation_id="viol-exhausted", authorized_by=f"actor-{i}")

    # Manually set counter to EXHAUSTION_THRESHOLD to simulate exhaustion
    with registry._lock:
        registry._escalation_counters[(CONTROL_ID, "viol-exhausted")] = ExceptionRegistry.EXHAUSTION_THRESHOLD

    state = registry.get_escalation_state(CONTROL_ID, "viol-exhausted")
    assert state == ExceptionEscalationState.EXHAUSTED

    report = engine.generate_report(CURRENT_TIME)
    vp = next(
        (vp for vp in report.flagged_violations if vp.violation_id == "viol-exhausted"),
        None,
    )
    assert vp is not None
    assert PatternFlag.EXHAUSTED in vp.flags
    assert report.health_status == "critical"


# ---------------------------------------------------------------------------
# Test 7: STALE_JUSTIFICATION detected for past expected_resolution_time
# ---------------------------------------------------------------------------

def test_stale_justification_detected():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)

    _authorize(
        registry,
        violation_id="viol-stale",
        justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
        justification_fields=_remediation_fields(expected_resolution_time=PAST_TIME),
    )

    report = engine.generate_report(CURRENT_TIME)
    vp = next(
        (vp for vp in report.flagged_violations if vp.violation_id == "viol-stale"),
        None,
    )
    assert vp is not None
    assert PatternFlag.STALE_JUSTIFICATION in vp.flags


# ---------------------------------------------------------------------------
# Test 8: STALE_JUSTIFICATION not triggered for future expected_resolution_time
# ---------------------------------------------------------------------------

def test_stale_justification_not_triggered_for_future():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)

    _authorize(
        registry,
        violation_id="viol-fresh",
        justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
        justification_fields=_remediation_fields(expected_resolution_time=FUTURE_TIME),
    )

    report = engine.generate_report(CURRENT_TIME)
    vp = next(
        (vp for vp in report.flagged_violations if vp.violation_id == "viol-fresh"),
        None,
    )
    # Either no ViolationPattern or STALE_JUSTIFICATION not in flags
    if vp is not None:
        assert PatternFlag.STALE_JUSTIFICATION not in vp.flags


# ---------------------------------------------------------------------------
# Test 9: Health status healthy with no flags
# ---------------------------------------------------------------------------

def test_health_status_healthy():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)

    # Single exception — no pattern triggers
    _authorize(registry, violation_id="viol-single")

    report = engine.generate_report(CURRENT_TIME)
    assert report.health_status == "healthy"
    assert report.flagged_violations == ()


# ---------------------------------------------------------------------------
# Test 10: Health status degraded with REPEAT_VIOLATION
# ---------------------------------------------------------------------------

def test_health_status_degraded_repeat_violation():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)

    for i in range(ExceptionAnalyticsEngine.REPEAT_VIOLATION_THRESHOLD):
        _authorize(registry, violation_id="viol-deg", authorized_by=f"a{i}")

    report = engine.generate_report(CURRENT_TIME)
    # Must be degraded (no EXHAUSTED flags)
    assert report.health_status in ("degraded", "critical")
    # Specifically, no EXHAUSTED flag means degraded
    all_flags = {f for vp in report.flagged_violations for f in vp.flags}
    if PatternFlag.EXHAUSTED not in all_flags:
        assert report.health_status == "degraded"


# ---------------------------------------------------------------------------
# Test 11: Health status degraded with APPROACHING_LIMIT
# ---------------------------------------------------------------------------

def test_health_status_degraded_approaching_limit():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)

    for i in range(ExceptionRegistry.ESCALATION_THRESHOLD):
        _authorize(registry, violation_id="viol-approach", authorized_by=f"a{i}")

    report = engine.generate_report(CURRENT_TIME)
    vp = next(
        (vp for vp in report.flagged_violations if vp.violation_id == "viol-approach"),
        None,
    )
    assert vp is not None
    assert PatternFlag.APPROACHING_LIMIT in vp.flags
    assert report.health_status == "degraded"


# ---------------------------------------------------------------------------
# Test 12: Health status critical with EXHAUSTED
# ---------------------------------------------------------------------------

def test_health_status_critical():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)

    for i in range(ExceptionRegistry.EXHAUSTION_THRESHOLD - 1):
        _authorize(registry, violation_id="viol-crit", authorized_by=f"a{i}")

    with registry._lock:
        registry._escalation_counters[(CONTROL_ID, "viol-crit")] = ExceptionRegistry.EXHAUSTION_THRESHOLD

    report = engine.generate_report(CURRENT_TIME)
    assert report.health_status == "critical"


# ---------------------------------------------------------------------------
# Test 13: Active and expired counts
# ---------------------------------------------------------------------------

def test_active_expired_counts():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)

    # 2 active (future expiry)
    _authorize(registry, violation_id="viol-act-1", expires_at=FUTURE_TIME)
    _authorize(registry, violation_id="viol-act-2", expires_at=FUTURE_TIME)
    # 1 expired (past expiry)
    _authorize(registry, violation_id="viol-exp-1", expires_at=PAST_TIME)

    report = engine.generate_report(CURRENT_TIME)
    assert report.total_exceptions == 3
    assert report.active_exceptions == 2
    assert report.expired_exceptions == 1


# ---------------------------------------------------------------------------
# Test 14: repeat_authorizers list correct
# ---------------------------------------------------------------------------

def test_repeat_authorizers_list():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)
    threshold = ExceptionAnalyticsEngine.REPEAT_AUTHORIZER_THRESHOLD

    # One actor at threshold
    for i in range(threshold):
        _authorize(registry, violation_id=f"viol-ra-{i}", authorized_by="actor-many")

    # Another actor just below threshold
    for i in range(threshold - 1):
        _authorize(registry, violation_id=f"viol-rb-{i}", authorized_by="actor-few")

    report = engine.generate_report(CURRENT_TIME)
    assert "actor-many" in report.repeat_authorizers
    assert "actor-few" not in report.repeat_authorizers


# ---------------------------------------------------------------------------
# Test 15: Multiple flags on one violation
# ---------------------------------------------------------------------------

def test_multiple_flags_on_one_violation():
    registry = ExceptionRegistry()
    engine = ExceptionAnalyticsEngine(registry)

    # Authorize REPEAT_VIOLATION_THRESHOLD exceptions with REMEDIATION_IN_PROGRESS
    # and past expected_resolution_time -> both REPEAT_VIOLATION and STALE_JUSTIFICATION
    threshold = ExceptionAnalyticsEngine.REPEAT_VIOLATION_THRESHOLD
    for i in range(threshold):
        _authorize(
            registry,
            violation_id="viol-multi",
            authorized_by=f"a{i}",
            justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
            justification_fields=_remediation_fields(expected_resolution_time=PAST_TIME),
        )

    report = engine.generate_report(CURRENT_TIME)
    vp = next(
        (vp for vp in report.flagged_violations if vp.violation_id == "viol-multi"),
        None,
    )
    assert vp is not None
    assert PatternFlag.REPEAT_VIOLATION in vp.flags
    assert PatternFlag.STALE_JUSTIFICATION in vp.flags
    assert len(vp.flags) >= 2
