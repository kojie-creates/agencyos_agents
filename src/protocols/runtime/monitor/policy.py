"""Assurance adjudication policy.

WQ-UNI-3376 AC: "No dashboard or receipt can imply full assurance from a
stale, failed, saturated, or unknown monitor." This module owns the
adjudication decision — registry only records observations.

A downstream consumer that intends to display "verified" / "assured" /
"green" status MUST gate through :func:`assured_verdict_allowed` first.
On rejection, surface the actual status instead of inferring assurance.
"""
from __future__ import annotations

from src.protocols.runtime.monitor.verification import AssuranceStatus


class AssuranceClaimRejected(RuntimeError):
    """Raised when ``raise_on_block=True`` and assurance is not permitted."""

    def __init__(self, status: AssuranceStatus, monitor_id: str | None = None):
        msg = (
            f"assured verdict rejected: monitor "
            f"{monitor_id!r} status={status.value!r} (only 'current' permits assurance)"
        )
        super().__init__(msg)
        self.status = status
        self.monitor_id = monitor_id


def assured_verdict_allowed(status: AssuranceStatus) -> bool:
    """Return True only when ``status is AssuranceStatus.current``.

    All other statuses (stale, failed, saturated, unknown) MUST surface
    the actual status to the consumer; no inferred "assured" claim is
    permitted from them.
    """
    return status is AssuranceStatus.current


def require_assured(
    status: AssuranceStatus, *, monitor_id: str | None = None
) -> None:
    """Raise :class:`AssuranceClaimRejected` when assurance is not permitted."""
    if not assured_verdict_allowed(status):
        raise AssuranceClaimRejected(status, monitor_id=monitor_id)
