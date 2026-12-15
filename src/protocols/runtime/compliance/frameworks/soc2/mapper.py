# WQ-UNI-3208
"""
SOC 2 Control Mapper — WQ-UNI-3208 Phase 1.

Maps SOC 2 Trust Services Criteria (Common Criteria CC1–CC9) to the
internal control vocabulary. Mirrors the ISO27001Mapper structure exactly.

Internal control_id reuse: every internal_control_id emitted by this mapper
is drawn from the existing vocabulary defined across iso_27001 / pci_dss /
gdpr / ccpa controls (access_control, cryptographic_controls,
incident_management, incident_response, logging_monitoring,
vulnerability_management, network_security, change_management, resilience,
supply_chain, secure_development, security_testing, breach_notification,
encryption_in_transit, regulatory_compliance, pseudonymisation). No new
internal_control_id values introduced by SOC 2 v1.

Admissibility rules:
  1. All outputs strictly derived from the static catalogue — no inference.
  2. map_control() raises KeyError if clause_ref is not in the catalogue.
  3. generate_report() returns all catalogue entries with UTC-timestamped generated_at.
  4. get_art32_mappings() returns only controls where art32_relevance is True.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Tuple

from src.protocols.runtime.compliance.frameworks.soc2.controls import SOC_2_CONTROLS
from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    ComplianceStatus,
    FrameworkControlMapping,
    FrameworkControlReport,
)


# ---------------------------------------------------------------------------
# Built-in SOC 2 control catalogue
# ---------------------------------------------------------------------------

_CATALOGUE: Dict[str, FrameworkControlMapping] = {
    clause_ref: FrameworkControlMapping(
        framework=ComplianceFramework.SOC_2,
        clause_ref=clause_ref,
        internal_control_id=ctrl_id,
        description=description,
        art32_relevance=art32,
        status=ComplianceStatus.compliant,
    )
    for clause_ref, (ctrl_id, description, art32) in SOC_2_CONTROLS.items()
}


# ---------------------------------------------------------------------------
# SOC2Mapper
# ---------------------------------------------------------------------------

class SOC2Mapper:
    """
    Maps SOC 2 Common Criteria controls to the internal control vocabulary.

    Methods mirror ISO27001Mapper:
        map_control(clause_ref) -> FrameworkControlMapping
        generate_report() -> FrameworkControlReport
        get_art32_mappings() -> tuple[FrameworkControlMapping, ...]
    """

    def __init__(self) -> None:
        self._catalogue = _CATALOGUE

    def map_control(self, clause_ref: str) -> FrameworkControlMapping:
        """
        Look up the mapping for a single SOC 2 TSC clause reference.

        Args:
            clause_ref: SOC 2 Common Criteria clause reference (e.g. "CC6.1").

        Returns:
            The matching FrameworkControlMapping.

        Raises:
            KeyError: If clause_ref is not in the catalogue.
        """
        if clause_ref not in self._catalogue:
            raise KeyError(
                f"No SOC 2 mapping found for clause_ref={clause_ref!r}"
            )
        return self._catalogue[clause_ref]

    def generate_report(self) -> FrameworkControlReport:
        """
        Generate a FrameworkControlReport for all SOC 2 catalogue entries.

        Returns:
            A frozen FrameworkControlReport with a UTC generated_at timestamp.
        """
        generated_at = datetime.now(timezone.utc).isoformat()
        return FrameworkControlReport(
            framework=ComplianceFramework.SOC_2,
            mappings=tuple(self._catalogue.values()),
            generated_at=generated_at,
        )

    def get_art32_mappings(self) -> Tuple[FrameworkControlMapping, ...]:
        """
        Return all SOC 2 controls relevant to GDPR Art 32 (Security of processing).

        Returns:
            A tuple of FrameworkControlMapping where art32_relevance is True.
        """
        return tuple(
            mapping
            for mapping in self._catalogue.values()
            if mapping.art32_relevance
        )
