# WQ-UNI-014
"""
Global Standards Mapping — GlobalStandardsMapper.

Provides a built-in catalogue of control mappings for ISO 27001, SOC 2,
HITRUST CSF, and ISO 42001, with methods to look up individual mappings
and generate full reports.

Admissibility rules:
  1. All outputs strictly derived from the static catalogue — no inference.
  2. map_control() raises KeyError if (control_id, standard) is not in
     the catalogue — never returns a fabricated result.
  3. generate_report() collects only catalogue entries for the requested
     standards — partial coverage is expressed via ControlStatus.partial,
     not omission.
  4. generated_at timestamps are UTC ISO8601.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Tuple

from .schema import (
    ControlStatus,
    GlobalStandard,
    GlobalStandardsReport,
    StandardControlMapping,
)


# ---------------------------------------------------------------------------
# Built-in control catalogue
# ---------------------------------------------------------------------------
#
# Key: (control_id, GlobalStandard)
# Value: StandardControlMapping (frozen)
#
# Minimum 3 entries per standard as specified in WQ-UNI-014.

_CATALOGUE: Dict[Tuple[str, GlobalStandard], StandardControlMapping] = {

    # ------------------------------------------------------------------
    # ISO 27001
    # ------------------------------------------------------------------
    ("change_management", GlobalStandard.ISO_27001): StandardControlMapping(
        control_id="change_management",
        standard=GlobalStandard.ISO_27001,
        clause_ref="A.12.1.1",
        description=(
            "Documented procedures for the management of change to "
            "information processing facilities and systems."
        ),
        status=ControlStatus.compliant,
    ),
    ("secure_development", GlobalStandard.ISO_27001): StandardControlMapping(
        control_id="secure_development",
        standard=GlobalStandard.ISO_27001,
        clause_ref="A.14.2.1",
        description=(
            "Secure development policy establishing rules for software "
            "and system development within the organisation."
        ),
        status=ControlStatus.compliant,
    ),
    ("regulatory_compliance", GlobalStandard.ISO_27001): StandardControlMapping(
        control_id="regulatory_compliance",
        standard=GlobalStandard.ISO_27001,
        clause_ref="A.18.1.1",
        description=(
            "Identification and documentation of all relevant legislative, "
            "regulatory, and contractual requirements."
        ),
        status=ControlStatus.compliant,
    ),

    # ------------------------------------------------------------------
    # SOC 2
    # ------------------------------------------------------------------
    ("logical_access", GlobalStandard.SOC_2): StandardControlMapping(
        control_id="logical_access",
        standard=GlobalStandard.SOC_2,
        clause_ref="CC6.1",
        description=(
            "Logical access security measures to protect against threats "
            "from sources outside the system boundaries."
        ),
        status=ControlStatus.compliant,
    ),
    ("system_monitoring", GlobalStandard.SOC_2): StandardControlMapping(
        control_id="system_monitoring",
        standard=GlobalStandard.SOC_2,
        clause_ref="CC7.2",
        description=(
            "The entity monitors system components and the operation of "
            "those components for anomalies that are indicative of malicious "
            "acts, natural disasters, and errors affecting the entity's "
            "ability to meet its objectives."
        ),
        status=ControlStatus.compliant,
    ),
    ("availability_sla", GlobalStandard.SOC_2): StandardControlMapping(
        control_id="availability_sla",
        standard=GlobalStandard.SOC_2,
        clause_ref="A1.1",
        description=(
            "Current processing capacity and usage are managed to meet "
            "availability commitments and system requirements."
        ),
        status=ControlStatus.partial,
    ),

    # ------------------------------------------------------------------
    # HITRUST CSF
    # ------------------------------------------------------------------
    ("audit_logging", GlobalStandard.HITRUST_CSF): StandardControlMapping(
        control_id="audit_logging",
        standard=GlobalStandard.HITRUST_CSF,
        clause_ref="09.ab",
        description=(
            "Audit logs recording user activities, exceptions, faults, and "
            "information security events shall be produced, kept, and "
            "regularly reviewed."
        ),
        status=ControlStatus.compliant,
    ),
    ("change_control", GlobalStandard.HITRUST_CSF): StandardControlMapping(
        control_id="change_control",
        standard=GlobalStandard.HITRUST_CSF,
        clause_ref="10.b",
        description=(
            "Changes to information systems shall be controlled using formal "
            "change control procedures."
        ),
        status=ControlStatus.compliant,
    ),
    ("information_security_policy", GlobalStandard.HITRUST_CSF): StandardControlMapping(
        control_id="information_security_policy",
        standard=GlobalStandard.HITRUST_CSF,
        clause_ref="07.a",
        description=(
            "An information security policy document shall be approved by "
            "management, published, and communicated to all employees and "
            "relevant external parties."
        ),
        status=ControlStatus.compliant,
    ),

    # ------------------------------------------------------------------
    # ISO 42001
    # ------------------------------------------------------------------
    ("risk_assessment", GlobalStandard.ISO_42001): StandardControlMapping(
        control_id="risk_assessment",
        standard=GlobalStandard.ISO_42001,
        clause_ref="6.1",
        description=(
            "Actions to address risks and opportunities in the AI management "
            "system, including risk assessment processes appropriate to the "
            "context of the organisation."
        ),
        status=ControlStatus.compliant,
    ),
    ("ai_lifecycle", GlobalStandard.ISO_42001): StandardControlMapping(
        control_id="ai_lifecycle",
        standard=GlobalStandard.ISO_42001,
        clause_ref="8.4",
        description=(
            "Processes for the management of the AI system lifecycle, "
            "including design, development, deployment, and decommissioning."
        ),
        status=ControlStatus.compliant,
    ),
    ("performance_evaluation", GlobalStandard.ISO_42001): StandardControlMapping(
        control_id="performance_evaluation",
        standard=GlobalStandard.ISO_42001,
        clause_ref="9.1",
        description=(
            "Monitoring, measurement, analysis, and evaluation of the AI "
            "management system performance and effectiveness."
        ),
        status=ControlStatus.compliant,
    ),
}


# ---------------------------------------------------------------------------
# Mapper
# ---------------------------------------------------------------------------

class GlobalStandardsMapper:
    """
    Maps internal controls to global compliance standards using a static
    built-in catalogue.

    Methods:
        map_control(control_id, standard) -> StandardControlMapping
            Look up a single control mapping. Raises KeyError if not found.

        generate_report(standards) -> GlobalStandardsReport
            Collect all catalogue entries for the given standards and return
            an immutable report with a UTC-timestamped generated_at field.

        list_standards() -> list[GlobalStandard]
            Return the list of standards covered by the catalogue.

        list_controls(standard) -> list[str]
            Return all control_id values registered for a given standard.
    """

    def __init__(self) -> None:
        self._catalogue = _CATALOGUE

    # ------------------------------------------------------------------
    # Core API
    # ------------------------------------------------------------------

    def map_control(
        self,
        control_id: str,
        standard: GlobalStandard,
    ) -> StandardControlMapping:
        """
        Look up the mapping for (control_id, standard).

        Args:
            control_id: Internal control identifier.
            standard:   Target GlobalStandard.

        Returns:
            The matching StandardControlMapping.

        Raises:
            KeyError: If (control_id, standard) is not in the catalogue.
        """
        key = (control_id, standard)
        if key not in self._catalogue:
            raise KeyError(
                f"No mapping found for control_id={control_id!r} "
                f"under standard={standard.value!r}"
            )
        return self._catalogue[key]

    def generate_report(
        self,
        standards: List[GlobalStandard],
    ) -> GlobalStandardsReport:
        """
        Generate a GlobalStandardsReport for the requested standards.

        Collects all catalogue entries whose standard is in `standards`.
        If `standards` is empty, the report contains zero mappings.

        Args:
            standards: List of GlobalStandard values to include.

        Returns:
            A frozen GlobalStandardsReport with a UTC generated_at timestamp.
        """
        standard_set = set(standards)
        mappings = tuple(
            mapping
            for (_, std), mapping in self._catalogue.items()
            if std in standard_set
        )
        generated_at = datetime.now(timezone.utc).isoformat()
        return GlobalStandardsReport(
            mappings=mappings,
            generated_at=generated_at,
        )

    # ------------------------------------------------------------------
    # Introspection helpers
    # ------------------------------------------------------------------

    def list_standards(self) -> List[GlobalStandard]:
        """Return all standards present in the catalogue (deduplicated)."""
        seen = []
        for (_, std) in self._catalogue:
            if std not in seen:
                seen.append(std)
        return seen

    def list_controls(self, standard: GlobalStandard) -> List[str]:
        """Return all control_id values registered for the given standard."""
        return [
            ctrl_id
            for (ctrl_id, std) in self._catalogue
            if std == standard
        ]
