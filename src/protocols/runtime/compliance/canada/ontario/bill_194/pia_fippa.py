"""
Ontario Bill 194 — FIPPA Privacy Impact Assessment.

WQ-UNI-2968

Delegates to runtime.compliance.gdpr.art35 engine.
Control ID: BILL194-PIA-FIPPA
PENDING_PROCLAMATION: False
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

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

CONTROL_ID = "BILL194-PIA-FIPPA"


@dataclass(frozen=True)
class ComplianceResult:
    """Result of a Bill 194 PIA FIPPA evaluation."""

    compliant: bool
    reason: str = ""


class FIPPAPrivacyImpactAssessment:
    """
    Bill 194 Privacy Impact Assessment (PIA) surface wrapping GDPR Art 35 DPIA engine.

    Institutions subject to FIPPA must conduct a Privacy Impact Assessment before
    implementing AI systems involving personal information.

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
        self._started: dict[str, str] = {}  # processing_activity_id -> workflow_id

        # Lazy-import engine to avoid circular imports at module load time
        from src.protocols.runtime.compliance.gdpr.art35.engine import DPIAWorkflowEngine
        self._engine = DPIAWorkflowEngine(control_writer=control_writer)

    def start_assessment(
        self,
        processing_activity_id: str,
        context: OntarioApplicabilityContext,
    ) -> str:
        """
        Start a PIA workflow for the given processing activity.

        Returns the workflow_id for subsequent advance() calls.
        """
        from src.protocols.runtime.compliance.gdpr.art35.triggers import (
            DPIARequirementResult,
            DPIARequirementStatus,
            TriggerCriterion,
        )

        # Construct a synthetic trigger result indicating DPIA is required
        trigger_result = DPIARequirementResult(
            processing_activity_id=processing_activity_id,
            status=DPIARequirementStatus.REQUIRED,
            trigger_criteria=(TriggerCriterion.VULNERABLE_SUBJECTS,),
        )

        workflow_id = self._engine.start_from_trigger(
            processing_activity_id=processing_activity_id,
            trigger_result=trigger_result,
        )
        self._started[processing_activity_id] = workflow_id
        return workflow_id

    def advance(self, workflow_id: str, stage_input: Any) -> Any:
        """
        Advance the PIA workflow to the next stage.

        Delegates to DPIAWorkflowEngine.advance().
        """
        return self._engine.advance(workflow_id, stage_input)

    def evaluate(
        self,
        processing_activity_id: str,
        context: OntarioApplicabilityContext,
    ) -> ComplianceResult:
        """
        Evaluate whether a PIA has been started for the given processing activity.

        Returns ComplianceResult(compliant=False) if PIA is required but not started.
        """
        if PENDING_PROCLAMATION:
            return ComplianceResult(
                compliant=True,
                reason="pending_proclamation: evaluation deferred — FIPPA PIA regulations not yet proclaimed.",
            )

        if processing_activity_id not in self._started:
            reason = (
                f"BILL194-PIA-FIPPA: PIA required for processing activity "
                f"'{processing_activity_id}' but not started."
            )
            self._emit_violation(processing_activity_id, reason)
            return ComplianceResult(compliant=False, reason=reason)

        return ComplianceResult(compliant=True, reason="")

    def _emit_violation(self, processing_activity_id: str, reason: str) -> None:
        """Emit a ControlViolationRecord when a violation is detected."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        import uuid
        from datetime import datetime, timezone

        record = ControlViolationRecord(
            control_id=CONTROL_ID,
            rule_id="bill194-pia-fippa-not-started",
            actor_id=processing_activity_id,
            violation_type="bill194_pia_fippa_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "Ontario Bill 194: FIPPA institutions must conduct PIA before "
                "implementing AI systems involving personal information."
            ),
        )
        trace_id = f"bill194-pia-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(record, engine=self._incident_engine)
