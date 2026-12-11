"""
WQ-UNI-2969 — SOC 2/3 Processing Integrity (PI1) Engine.

Implements evaluation gates for all five PI1 processing integrity criteria:
  PI1.1 — System inputs are complete, accurate, and timely
  PI1.2 — System processing is complete, accurate, timely, and authorized
  PI1.3 — System outputs are complete, accurate, timely, and distributed
           to authorized parties
  PI1.4 — Errors in processing are identified and corrected
  PI1.5 — Unauthorized changes to data in processing are prevented/detected

Design constraints:
  - Constructor injection only. No module-level singletons.
  - All timestamps are ISO8601 UTC.
  - ProcessingIntegrityReport is frozen.
  - ControlViolationWriter is optional; absence does not affect evaluation logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional
import uuid

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CVW_AVAILABLE = True
except ImportError:
    _CVW_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore


@dataclass
class ComplianceResult:
    """Result of a single PI1 criterion evaluation."""

    compliant: bool
    reason: str = ""


@dataclass(frozen=True)
class ProcessingIntegrityReport:
    """
    Aggregate report across all PI1 criteria.

    Attributes:
        criteria_results:   Mapping of criterion label to ComplianceResult.
        overall_compliant:  True only when all individual criteria pass.
        violations:         List of criterion labels that produced violations.
        evaluated_at:       ISO8601 UTC timestamp of report generation.
        system_id:          Identifier of the system under evaluation.
    """

    criteria_results: Dict[str, ComplianceResult]
    overall_compliant: bool
    violations: List[str]
    evaluated_at: str
    system_id: str


class SOC2ProcessingIntegrityEngine:
    """
    Evaluates a system against SOC 2/3 Processing Integrity (PI1) criteria.

    Each evaluate_pi1_N method returns a ComplianceResult and, when a
    ControlViolationWriter is supplied, emits a ControlViolationRecord to
    the ImmutableEventLog on failure.

    Args:
        control_writer: Optional ControlViolationWriter for violation emission.
    """

    CONTROL_ID = "SOC2-PI1"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _emit(self, rule_id: str, actor_id: str, violation_type: str, reason: str) -> None:
        """Emit a ControlViolationRecord when a violation is detected."""
        if not self._control_writer or not _CVW_AVAILABLE:
            return

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id=rule_id,
            actor_id=actor_id,
            violation_type=violation_type,
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns SOC 2 Processing Integrity "
                f"gate implementation; {self.CONTROL_ID}/{rule_id} fires on {reason}"
            ),
        )
        trace_id = f"soc2-pi1-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    # ------------------------------------------------------------------
    # Criterion evaluators
    # ------------------------------------------------------------------

    def evaluate_pi1_1(
        self,
        input_complete: bool,
        input_accurate: bool,
        input_timely: bool,
        system_id: str,
    ) -> ComplianceResult:
        """
        PI1.1 — Inputs are complete, accurate, and timely.

        All three flags must be True for compliance.
        """
        if not input_complete:
            result = ComplianceResult(compliant=False, reason="PI1.1: inputs are not complete")
            self._emit("pi1.1-input-complete", system_id, "incomplete_input", result.reason)
            return result
        if not input_accurate:
            result = ComplianceResult(compliant=False, reason="PI1.1: inputs are not accurate")
            self._emit("pi1.1-input-accurate", system_id, "inaccurate_input", result.reason)
            return result
        if not input_timely:
            result = ComplianceResult(compliant=False, reason="PI1.1: inputs are not timely")
            self._emit("pi1.1-input-timely", system_id, "untimely_input", result.reason)
            return result
        return ComplianceResult(compliant=True, reason="")

    def evaluate_pi1_2(
        self,
        processing_complete: bool,
        processing_accurate: bool,
        authorized: bool,
        system_id: str,
    ) -> ComplianceResult:
        """
        PI1.2 — Processing is complete, accurate, timely, and authorized.

        All three flags must be True for compliance.
        """
        if not processing_complete:
            result = ComplianceResult(compliant=False, reason="PI1.2: processing is not complete")
            self._emit("pi1.2-processing-complete", system_id, "incomplete_processing", result.reason)
            return result
        if not processing_accurate:
            result = ComplianceResult(compliant=False, reason="PI1.2: processing is not accurate")
            self._emit("pi1.2-processing-accurate", system_id, "inaccurate_processing", result.reason)
            return result
        if not authorized:
            result = ComplianceResult(compliant=False, reason="PI1.2: processing is not authorized")
            self._emit("pi1.2-authorized", system_id, "unauthorized_processing", result.reason)
            return result
        return ComplianceResult(compliant=True, reason="")

    def evaluate_pi1_3(
        self,
        output_complete: bool,
        output_accurate: bool,
        authorized_recipients: bool,
        system_id: str,
    ) -> ComplianceResult:
        """
        PI1.3 — Outputs are complete, accurate, and distributed to authorized parties.

        All three flags must be True for compliance.
        """
        if not output_complete:
            result = ComplianceResult(compliant=False, reason="PI1.3: outputs are not complete")
            self._emit("pi1.3-output-complete", system_id, "incomplete_output", result.reason)
            return result
        if not output_accurate:
            result = ComplianceResult(compliant=False, reason="PI1.3: outputs are not accurate")
            self._emit("pi1.3-output-accurate", system_id, "inaccurate_output", result.reason)
            return result
        if not authorized_recipients:
            result = ComplianceResult(compliant=False, reason="PI1.3: output recipients are not authorized")
            self._emit("pi1.3-authorized-recipients", system_id, "unauthorized_output_distribution", result.reason)
            return result
        return ComplianceResult(compliant=True, reason="")

    def evaluate_pi1_4(
        self,
        errors_identified: bool,
        errors_corrected: bool,
        system_id: str,
    ) -> ComplianceResult:
        """
        PI1.4 — Errors in processing are identified and corrected.

        Both flags must be True for compliance.
        """
        if not errors_identified:
            result = ComplianceResult(compliant=False, reason="PI1.4: processing errors are not identified")
            self._emit("pi1.4-errors-identified", system_id, "unidentified_errors", result.reason)
            return result
        if not errors_corrected:
            result = ComplianceResult(compliant=False, reason="PI1.4: processing errors are not corrected")
            self._emit("pi1.4-errors-corrected", system_id, "uncorrected_errors", result.reason)
            return result
        return ComplianceResult(compliant=True, reason="")

    def evaluate_pi1_5(
        self,
        unauthorized_changes_prevented: bool,
        unauthorized_changes_detected: bool,
        system_id: str,
    ) -> ComplianceResult:
        """
        PI1.5 — Unauthorized changes to data in processing are prevented/detected.

        At least one of the two controls must be True for compliance.
        Both False is a violation.
        """
        if not unauthorized_changes_prevented and not unauthorized_changes_detected:
            result = ComplianceResult(
                compliant=False,
                reason="PI1.5: unauthorized data changes are neither prevented nor detected",
            )
            self._emit("pi1.5-unauthorized-changes", system_id, "unauthorized_data_change", result.reason)
            return result
        return ComplianceResult(compliant=True, reason="")

    # ------------------------------------------------------------------
    # Aggregate evaluator
    # ------------------------------------------------------------------

    def evaluate_all(
        self,
        system_id: str,
        *,
        input_complete: bool = True,
        input_accurate: bool = True,
        input_timely: bool = True,
        processing_complete: bool = True,
        processing_accurate: bool = True,
        authorized: bool = True,
        output_complete: bool = True,
        output_accurate: bool = True,
        authorized_recipients: bool = True,
        errors_identified: bool = True,
        errors_corrected: bool = True,
        unauthorized_changes_prevented: bool = True,
        unauthorized_changes_detected: bool = True,
    ) -> ProcessingIntegrityReport:
        """
        Evaluate all five PI1 criteria and return an aggregate report.

        Args:
            system_id:                      Identifier of the system under evaluation.
            input_complete:                 PI1.1 — inputs complete.
            input_accurate:                 PI1.1 — inputs accurate.
            input_timely:                   PI1.1 — inputs timely.
            processing_complete:            PI1.2 — processing complete.
            processing_accurate:            PI1.2 — processing accurate.
            authorized:                     PI1.2 — processing authorized.
            output_complete:                PI1.3 — outputs complete.
            output_accurate:                PI1.3 — outputs accurate.
            authorized_recipients:          PI1.3 — recipients authorized.
            errors_identified:              PI1.4 — errors identified.
            errors_corrected:               PI1.4 — errors corrected.
            unauthorized_changes_prevented: PI1.5 — changes prevented.
            unauthorized_changes_detected:  PI1.5 — changes detected.

        Returns:
            ProcessingIntegrityReport (frozen) with per-criterion results,
            overall compliance flag, violation list, and UTC timestamp.
        """
        r11 = self.evaluate_pi1_1(input_complete, input_accurate, input_timely, system_id)
        r12 = self.evaluate_pi1_2(processing_complete, processing_accurate, authorized, system_id)
        r13 = self.evaluate_pi1_3(output_complete, output_accurate, authorized_recipients, system_id)
        r14 = self.evaluate_pi1_4(errors_identified, errors_corrected, system_id)
        r15 = self.evaluate_pi1_5(unauthorized_changes_prevented, unauthorized_changes_detected, system_id)

        criteria_results: Dict[str, ComplianceResult] = {
            "PI1.1": r11,
            "PI1.2": r12,
            "PI1.3": r13,
            "PI1.4": r14,
            "PI1.5": r15,
        }

        violations = [k for k, v in criteria_results.items() if not v.compliant]
        overall_compliant = len(violations) == 0

        return ProcessingIntegrityReport(
            criteria_results=criteria_results,
            overall_compliant=overall_compliant,
            violations=violations,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
            system_id=system_id,
        )
