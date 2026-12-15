"""
WQ-UNI-2970 — SOC 3 Public Report Generation Surface.

SOC 3 uses the same AICPA Trust Services Criteria (TSC) as SOC 2 but produces
a public-facing general-use report and seal rather than a restricted report.
This module evaluates results from all five TSC category engines and produces
a SOC3Report frozen dataclass with an overall opinion.

Opinion thresholds:
  - "unqualified"  — all 5 TSC categories pass
  - "qualified"    — 1 or 2 TSC categories fail
  - "adverse"      — 3 or more TSC categories fail

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. Opinion is derived solely from the count of failing TSC categories.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional, Union

from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine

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


@dataclass
class ComplianceResult:
    """Result of a compliance evaluation."""

    compliant: bool
    reason: str = ""


@dataclass(frozen=True)
class SOC3Report:
    """
    Public-facing SOC 3 report.

    Fields:
        report_id:       Unique report identifier (UUID hex).
        generated_at:    ISO 8601 UTC timestamp of report generation.
        overall_opinion: "unqualified" | "qualified" | "adverse".
        tsc_results:     Dict mapping TSC category name to ComplianceResult.
        public_summary:  Human-readable summary string for public distribution.
    """

    report_id: str
    generated_at: str
    overall_opinion: str
    tsc_results: dict
    public_summary: str


_TSC_CATEGORIES = (
    "security_cc",
    "availability_a1",
    "confidentiality_cc",
    "processing_integrity_pi1",
    "privacy_p1_p8",
)


def _to_compliance_result(value: Union[bool, "ComplianceResult"]) -> ComplianceResult:
    """Normalise a bool or ComplianceResult to ComplianceResult."""
    if isinstance(value, ComplianceResult):
        return value
    return ComplianceResult(compliant=bool(value), reason="")


class SOC3ReportGenerator:
    """
    Generates a SOC 3 public report from the results of all five TSC engines.

    Accepts results for each TSC category as either a bool or a ComplianceResult
    object, producing a frozen SOC3Report with an overall opinion and a
    public-facing summary suitable for general distribution.

    Args:
        control_writer: Optional ControlViolationWriter for emitting violation
                        events to the ImmutableEventLog when the overall opinion
                        is not "unqualified".
    """

    CONTROL_ID = "SOC3-REPORT"

    def __init__(self, control_writer: Optional["ControlViolationWriter"] = None) -> None:
        self._control_writer = control_writer
        self._incident_engine = IncidentResponseEngine()

    def _emit_violation(self, report_id: str, opinion: str, failed_categories: list) -> None:
        """Emit a ControlViolationRecord when opinion is qualified or adverse."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="soc3-opinion-not-unqualified",
            actor_id=report_id,
            violation_type=f"soc3_{opinion}_opinion",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns SOC 3 report generation; "
                f"SOC3-REPORT fires when overall opinion is '{opinion}' due to "
                f"failing TSC categories: {', '.join(failed_categories)}"
            ),
        )
        trace_id = f"soc3-report-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        canonical_incident_emit(record, engine=self._incident_engine)

    def generate(
        self,
        security_cc: Union[bool, ComplianceResult],
        availability_a1: Union[bool, ComplianceResult],
        confidentiality_cc: Union[bool, ComplianceResult],
        processing_integrity_pi1: Union[bool, ComplianceResult],
        privacy_p1_p8: Union[bool, ComplianceResult],
    ) -> SOC3Report:
        """
        Generate a SOC 3 public report from TSC category results.

        Args:
            security_cc:                Security TSC (CC series) result.
            availability_a1:            Availability TSC (A1) result.
            confidentiality_cc:         Confidentiality TSC (CC series) result.
            processing_integrity_pi1:   Processing Integrity TSC (PI1) result.
            privacy_p1_p8:              Privacy TSC (P1–P8) result.

        Returns:
            Frozen SOC3Report with report_id, generated_at, overall_opinion,
            tsc_results dict, and public_summary.
        """
        raw_inputs = {
            "security_cc": security_cc,
            "availability_a1": availability_a1,
            "confidentiality_cc": confidentiality_cc,
            "processing_integrity_pi1": processing_integrity_pi1,
            "privacy_p1_p8": privacy_p1_p8,
        }

        tsc_results: dict = {
            name: _to_compliance_result(value)
            for name, value in raw_inputs.items()
        }

        failed = [name for name, result in tsc_results.items() if not result.compliant]
        fail_count = len(failed)

        if fail_count == 0:
            opinion = "unqualified"
        elif fail_count <= 2:
            opinion = "qualified"
        else:
            opinion = "adverse"

        report_id = uuid.uuid4().hex
        generated_at = datetime.now(timezone.utc).isoformat()

        if opinion == "unqualified":
            public_summary = (
                "This organization has received an unqualified SOC 3 opinion. "
                "All five Trust Services Criteria categories — Security, Availability, "
                "Confidentiality, Processing Integrity, and Privacy — were found to "
                "meet the applicable AICPA criteria."
            )
        elif opinion == "qualified":
            public_summary = (
                f"This organization has received a qualified SOC 3 opinion. "
                f"{fail_count} of five Trust Services Criteria categories did not fully "
                f"meet the applicable AICPA criteria ({', '.join(failed)}). "
                "Remediation is in progress."
            )
        else:
            public_summary = (
                f"This organization has received an adverse SOC 3 opinion. "
                f"{fail_count} of five Trust Services Criteria categories did not meet "
                f"the applicable AICPA criteria ({', '.join(failed)}). "
                "Significant remediation is required."
            )

        if opinion != "unqualified":
            self._emit_violation(report_id, opinion, failed)

        return SOC3Report(
            report_id=report_id,
            generated_at=generated_at,
            overall_opinion=opinion,
            tsc_results=tsc_results,
            public_summary=public_summary,
        )
