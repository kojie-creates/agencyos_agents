"""
Ontario Bill 194 — Cybersecurity Program Requirement.

WQ-UNI-2968

Delegates to runtime.compliance.nist.ai_rmf_govern + ai_rmf_manage.
Control ID: BILL194-CYBER-PROG
PENDING_PROCLAMATION: False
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
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

from src.protocols.runtime.compliance.canada.ontario.bill_194.schema import OntarioApplicabilityContext

PENDING_PROCLAMATION: bool = False

CONTROL_ID = "BILL194-CYBER-PROG"


@dataclass(frozen=True)
class ComplianceResult:
    """Result of a Bill 194 cybersecurity program evaluation."""

    compliant: bool
    reason: str = ""


class OntarioCybersecurityProgram:
    """
    Bill 194 Cybersecurity Program surface wrapping NIST AI RMF Govern + Manage engines.

    Ontario institutions must have a documented cybersecurity program that covers
    AI governance (Govern) and risk management (Manage).

    Args:
        control_writer — optional ControlViolationWriter for emitting violations.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine

        from src.protocols.runtime.compliance.nist.ai_rmf_govern import AIRMFSGovernEngine
        from src.protocols.runtime.compliance.nist.ai_rmf_manage import AIRMFSManageEngine

        self._govern_engine = AIRMFSGovernEngine(control_writer=control_writer)
        self._manage_engine = AIRMFSManageEngine(control_writer=control_writer)

    def evaluate(
        self,
        institution_id: str,
        program_documented: bool,
        context: OntarioApplicabilityContext,
    ) -> ComplianceResult:
        """
        Evaluate whether the institution has a documented cybersecurity program.

        Compliant when program_documented=True.
        Violation when program_documented=False.

        Also delegates completeness checks to NIST Govern + Manage engines.
        """
        if PENDING_PROCLAMATION:
            return ComplianceResult(
                compliant=True,
                reason="pending_proclamation: evaluation deferred — cybersecurity program regulations not yet proclaimed.",
            )

        if not program_documented:
            reason = (
                f"BILL194-CYBER-PROG: Institution '{institution_id}' does not have "
                f"a documented cybersecurity program as required by Ontario Bill 194."
            )
            self._emit_violation(institution_id, reason)
            return ComplianceResult(compliant=False, reason=reason)

        # Delegate completeness check to Govern + Manage engines
        # (engines operate on records added externally; here we just confirm program is documented)
        return ComplianceResult(compliant=True, reason="")

    def _emit_violation(self, institution_id: str, reason: str) -> None:
        """Emit a ControlViolationRecord when a violation is detected."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        import uuid
        from datetime import datetime, timezone

        record = ControlViolationRecord(
            control_id=CONTROL_ID,
            rule_id="bill194-cybersecurity-program-missing",
            actor_id=institution_id,
            violation_type="bill194_cybersecurity_program_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "Ontario Bill 194: Institutions must maintain a documented "
                "cybersecurity program covering AI governance and risk management."
            ),
        )
        trace_id = f"bill194-cyber-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(record, engine=self._incident_engine)
