"""
WQ-UNI-449 — GDPR Art 32 Continuous Security Testing Evaluation Engine.

Art 32(1)(d) requires a process for regularly testing, assessing, and
evaluating the effectiveness of technical and organisational measures for
ensuring the security of the processing.

This engine evaluates whether a system satisfies continuous security testing
obligations: scheduled penetration tests, vulnerability assessments, and
documented evaluation cadence.

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs — no inference.
  2. All outputs deterministic and reproducible under identical conditions.
  3. Empty system_id is always a violation.
  4. No documented security testing cadence is a violation.
  5. Last test exceeding the allowed interval is a violation.
  6. Control ID for violations: GDPR-ART32-SECURITY.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _WRITER_AVAILABLE = True
except ImportError:  # pragma: no cover
    _WRITER_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore


@dataclass
class ComplianceResult:
    """Result of a compliance evaluation."""

    compliant: bool
    reason: str = ""


class SecurityTestingEngine:
    """
    Evaluates continuous security testing obligations under GDPR Art 32(1)(d).

    Art 32(1)(d) requires regularly testing, assessing, and evaluating
    effectiveness of security measures.

    Args:
        control_writer:         Optional ControlViolationWriter for violation events.
        max_interval_days:      Maximum allowed days between security tests.
                                Defaults to 365.
    """

    CONTROL_ID = "GDPR-ART32-SECURITY"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        max_interval_days: int = 365,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._control_writer = control_writer
        self._max_interval_days = max_interval_days
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(self, system_id: str, reason: str) -> None:
        if not self._control_writer or not _WRITER_AVAILABLE:
            return
        import uuid
        from datetime import datetime, timezone

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="gdpr-art32-security-testing",
            actor_id=system_id,
            violation_type="security_testing_absent_or_overdue",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "GDPR Art 32(1)(d): process for regularly testing, assessing, "
                "and evaluating effectiveness of security measures is required."
            ),
        )
        self._control_writer.write(
            violation=record,
            trace_id=f"gdpr-art32-st-{uuid.uuid4().hex[:8]}",
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def evaluate(
        self,
        system_id: str,
        testing_cadence_documented: bool,
        days_since_last_test: Optional[int],
    ) -> ComplianceResult:
        """
        Evaluate continuous security testing compliance.

        Args:
            system_id:                   Unique identifier for the system.
            testing_cadence_documented:  True if a documented security testing
                                         schedule (pen tests, vuln assessments)
                                         exists.
            days_since_last_test:        Number of days since the last completed
                                         security test. None means no test has
                                         ever been conducted.

        Returns:
            ComplianceResult with compliant flag and reason string.

        Violation conditions:
            - Empty or blank system_id.
            - testing_cadence_documented is False.
            - days_since_last_test is None (no test ever run).
            - days_since_last_test > max_interval_days.
        """
        if not system_id or not system_id.strip():
            result = ComplianceResult(
                compliant=False,
                reason="system_id must not be empty",
            )
            self._emit_violation("unknown", result.reason)
            return result

        if not testing_cadence_documented:
            result = ComplianceResult(
                compliant=False,
                reason="security testing cadence is not documented",
            )
            self._emit_violation(system_id, result.reason)
            return result

        if days_since_last_test is None:
            result = ComplianceResult(
                compliant=False,
                reason="no security test has ever been conducted",
            )
            self._emit_violation(system_id, result.reason)
            return result

        if days_since_last_test > self._max_interval_days:
            result = ComplianceResult(
                compliant=False,
                reason=(
                    f"last security test was {days_since_last_test} days ago, "
                    f"exceeds maximum interval of {self._max_interval_days} days"
                ),
            )
            self._emit_violation(system_id, result.reason)
            return result

        return ComplianceResult(compliant=True, reason="")
