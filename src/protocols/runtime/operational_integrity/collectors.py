"""
Operational Integrity collectors - WQ-329.

Pure sampling functions used by IntegrityMonitor. No network or
external service calls. Each collector accepts already-gathered
observations and returns a sub-score in [0.0, 1.0] (higher is better).
"""

from __future__ import annotations

from typing import Iterable

from src.protocols.runtime.deployment.contract import DeploymentContract
from src.protocols.runtime.deployment.metadata import EnvironmentMetadata
from src.protocols.runtime.deployment.validator import validate_deployment
from src.protocols.runtime.operational_integrity.score import clamp01


def sample_failure_rate(failures: int, total: int) -> float:
    """
    Return 1 - (failures / total), clamped to [0, 1].

    When total <= 0 there is no evidence of failure; returns 1.0.
    Negative inputs are treated as 0.
    """
    f = max(0, int(failures))
    n = max(0, int(total))
    if n <= 0:
        return 1.0
    if f >= n:
        return 0.0
    return clamp01(1.0 - (f / n))


def sample_missing_log_rate(missing: int, expected: int) -> float:
    """
    Return 1 - (missing / expected), clamped to [0, 1].

    When expected <= 0 there is no expectation of logs; returns 1.0.
    Negative inputs are treated as 0.
    """
    m = max(0, int(missing))
    e = max(0, int(expected))
    if e <= 0:
        return 1.0
    if m >= e:
        return 0.0
    return clamp01(1.0 - (m / e))


def sample_config_validity(
    contract: DeploymentContract,
    metadata: EnvironmentMetadata,
) -> float:
    """
    Run deployment validation and return the fraction of checks passed.

    Returns 1.0 when every check passes, 0.0 when there are no checks
    (defensive), otherwise passed/total in [0, 1].
    """
    result = validate_deployment(contract, metadata)
    checks = result.checks or []
    if not checks:
        return 0.0
    passed = sum(1 for c in checks if c.passed)
    return clamp01(passed / len(checks))


def sample_events(events: Iterable[dict], window: int) -> tuple[int, int, int, int]:
    """
    Inspect the most recent `window` events and return a tuple
    (failures, total, missing_logs, expected_logs).

    - An event is considered a "failure" when its event_type ends with
      "_failed" or its payload has truthy "failed" / "error".
    - An event is considered "missing log" when payload.get("log_missing")
      is truthy. Every event contributes to expected_logs.
    """
    w = max(0, int(window))
    lst = list(events)
    if w > 0:
        lst = lst[-w:]
    total = len(lst)
    failures = 0
    missing = 0
    for ev in lst:
        etype = str(ev.get("event_type", "")).lower()
        payload = ev.get("payload") or {}
        if etype.endswith("_failed") or payload.get("failed") or payload.get("error"):
            failures += 1
        if payload.get("log_missing"):
            missing += 1
    return failures, total, missing, total
