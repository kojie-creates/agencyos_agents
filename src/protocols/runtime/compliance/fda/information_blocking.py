"""
WQ-UNI-446 — FDA Information Blocking (21 CFR 171).

Implements an access-request evaluation engine satisfying the information
blocking provisions of 21 CFR Part 171. Covered actors must not engage in
practices that are likely to interfere with access, exchange, or use of
electronic health information (EHI), except where a recognised exception applies.

Valid exceptions (21 CFR 171 Subpart B):
  privacy           — Privacy Exception (§171.202)
  security          — Security Exception (§171.203)
  infeasibility     — Infeasibility Exception (§171.204)
  health_safety     — Health or Safety Exception (§171.205)
  content_and_manner — Content and Manner Exception (§171.301)
  fees              — Fees Exception (§171.302)
  licensing         — Licensing Exception (§171.303)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional, TYPE_CHECKING
import uuid

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine


# ---------------------------------------------------------------------------
# Valid exceptions under 21 CFR 171 Subpart B
# ---------------------------------------------------------------------------

VALID_EXCEPTIONS: frozenset[str] = frozenset({
    "privacy",
    "security",
    "infeasibility",
    "health_safety",
    "content_and_manner",
    "fees",
    "licensing",
})


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ComplianceResult:
    """
    Result of an information blocking evaluation.

    Fields:
        compliant: True if the access decision does not constitute information
                   blocking under 21 CFR 171.
        reason:    Human-readable explanation of the determination.
    """

    compliant: bool
    reason: str = ""


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class InformationBlockingEngine:
    """
    Evaluates access requests against 21 CFR 171 information blocking rules.

    A granted request is always compliant. A denied request is compliant only
    when a valid 21 CFR 171 Subpart B exception is claimed. Any other denial
    constitutes a potential information blocking violation and is recorded via
    ControlViolationWriter if one is supplied.

    Args:
        control_writer: Optional ControlViolationWriter for emitting violation
                        events. When None, violations are determined but not
                        written to any event log.
    """

    def __init__(self, control_writer: Optional["ControlViolationWriter"] = None, incident_engine: Optional["IncidentResponseEngine"] = None) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def evaluate_access_request(
        self,
        request_id: str,
        granted: bool,
        exception_claimed: Optional[str] = None,
    ) -> ComplianceResult:
        """
        Evaluate a single EHI access request for information blocking compliance.

        Args:
            request_id:        Unique identifier for the access request.
            granted:           True if access was granted; False if denied.
            exception_claimed: If access was denied, the 21 CFR 171 exception
                               being claimed to justify the denial. None if no
                               exception is claimed.

        Returns:
            ComplianceResult indicating whether the decision is compliant.
        """
        if granted:
            return ComplianceResult(
                compliant=True,
                reason="Access granted; no information blocking.",
            )

        # Access denied — check for a valid exception
        if exception_claimed and exception_claimed in VALID_EXCEPTIONS:
            return ComplianceResult(
                compliant=True,
                reason=(
                    f"Access denied under valid 21 CFR 171 exception: '{exception_claimed}'."
                ),
            )

        # Violation — denied without a recognised exception
        if exception_claimed:
            reason = (
                f"Access denied with unrecognised exception '{exception_claimed}'; "
                "constitutes potential information blocking under 21 CFR 171."
            )
        else:
            reason = (
                "Access denied without a valid 21 CFR 171 exception; "
                "constitutes potential information blocking."
            )

        self._emit_violation(request_id=request_id, reason=reason)

        return ComplianceResult(compliant=False, reason=reason)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _emit_violation(self, request_id: str, reason: str) -> None:
        """Emit a ControlViolationRecord for an information blocking violation."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        detected_at = datetime.now(timezone.utc).isoformat()
        record = ControlViolationRecord(
            control_id="FDA-171",
            rule_id="fda-information-blocking",
            actor_id=request_id,
            violation_type="information_blocking",
            detected_at=detected_at,
            blocked=True,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns FDA information blocking "
                "compliance implementation; FDA-171 fires when EHI access is denied "
                "without a valid 21 CFR 171 Subpart B exception."
            ),
        )
        trace_id = f"fda-information-blocking-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        # WQ-UNI-3154: promote to canonical IncidentRecord
        canonical_incident_emit(record, engine=self._incident_engine)
