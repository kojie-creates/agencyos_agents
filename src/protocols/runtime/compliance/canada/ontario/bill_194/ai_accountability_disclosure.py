"""
Ontario Bill 194 — AI Accountability Disclosure.

WQ-UNI-2968

Delegates to runtime.compliance.eu_ai_act.art52_transparency.
Control ID: BILL194-AI-DISCLOSE
PENDING_PROCLAMATION: True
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

PENDING_PROCLAMATION: bool = True

CONTROL_ID = "BILL194-AI-DISCLOSE"


@dataclass(frozen=True)
class ComplianceResult:
    """Result of a Bill 194 AI accountability disclosure evaluation."""

    compliant: bool
    reason: str = ""


class OntarioAIAccountabilityDisclosure:
    """
    Bill 194 AI Accountability Disclosure surface wrapping EU AI Act Art 52 engine.

    Ontario institutions must publish accountability disclosures for AI systems.
    This provision is pending proclamation.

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

        from src.protocols.runtime.compliance.eu_ai_act.art52_transparency import Art52TransparencyEngine
        self._art52_engine = Art52TransparencyEngine(control_writer=control_writer)

    def evaluate(
        self,
        system_id: str,
        disclosure_published: bool,
        context: OntarioApplicabilityContext,
    ) -> ComplianceResult:
        """
        Evaluate whether an AI accountability disclosure has been published.

        Returns pending_proclamation sentinel when PENDING_PROCLAMATION=True.
        Delegates to Art52TransparencyEngine when flag is False.
        """
        if PENDING_PROCLAMATION:
            return ComplianceResult(
                compliant=True,
                reason="pending_proclamation: evaluation deferred — AI accountability disclosure regulations not yet proclaimed.",
            )

        if disclosure_published:
            return ComplianceResult(compliant=True, reason="")

        reason = (
            f"BILL194-AI-DISCLOSE: AI accountability disclosure not published "
            f"for system '{system_id}' as required by Ontario Bill 194."
        )
        self._emit_violation(system_id, reason)
        return ComplianceResult(compliant=False, reason=reason)

    def _emit_violation(self, system_id: str, reason: str) -> None:
        """Emit a ControlViolationRecord when a violation is detected."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        import uuid
        from datetime import datetime, timezone

        record = ControlViolationRecord(
            control_id=CONTROL_ID,
            rule_id="bill194-ai-disclosure-not-published",
            actor_id=system_id,
            violation_type="bill194_ai_accountability_disclosure_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "Ontario Bill 194: Institutions must publish AI accountability disclosures "
                "for AI systems used in public-facing decisions."
            ),
        )
        trace_id = f"bill194-ai-disclose-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(record, engine=self._incident_engine)
