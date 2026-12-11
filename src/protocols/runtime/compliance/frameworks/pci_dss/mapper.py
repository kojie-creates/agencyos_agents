# WQ-UNI-351
"""
PCI DSS Control Mapper — WQ-UNI-351 Phase 1.

Maps PCI DSS v4.0 requirements to the internal control vocabulary.
Uses a static built-in catalogue following the same pattern as
GlobalStandardsMapper.

Admissibility rules:
  1. All outputs strictly derived from the static catalogue — no inference.
  2. map_control() raises KeyError if requirement is not in the catalogue.
  3. generate_report() returns all catalogue entries with UTC-timestamped generated_at.
  4. get_art32_mappings() returns only controls where art32_relevance is True.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Tuple

from src.protocols.runtime.compliance.frameworks.pci_dss.controls import PCI_DSS_CONTROLS
from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    ComplianceStatus,
    FrameworkControlMapping,
    FrameworkControlReport,
)


# ---------------------------------------------------------------------------
# Built-in PCI DSS control catalogue
# ---------------------------------------------------------------------------

_CATALOGUE: Dict[str, FrameworkControlMapping] = {
    clause_ref: FrameworkControlMapping(
        framework=ComplianceFramework.PCI_DSS,
        clause_ref=clause_ref,
        internal_control_id=ctrl_id,
        description=description,
        art32_relevance=art32,
        status=ComplianceStatus.compliant,
    )
    for clause_ref, (ctrl_id, description, art32) in PCI_DSS_CONTROLS.items()
}


# ---------------------------------------------------------------------------
# PCIDSSMapper
# ---------------------------------------------------------------------------

class PCIDSSMapper:
    """
    Maps PCI DSS requirements to the internal control vocabulary.

    Methods:
        map_control(requirement_id) -> FrameworkControlMapping
            Look up a single PCI DSS control mapping.
            Raises KeyError if requirement_id is not in the catalogue.

        generate_report() -> FrameworkControlReport
            Collect all PCI DSS catalogue entries and return an immutable report.

        get_art32_mappings() -> tuple[FrameworkControlMapping, ...]
            Return all PCI DSS controls where art32_relevance is True.
    """

    def __init__(self) -> None:
        self._catalogue = _CATALOGUE

    def map_control(self, requirement_id: str) -> FrameworkControlMapping:
        """
        Look up the mapping for a single PCI DSS requirement.

        Args:
            requirement_id: PCI DSS requirement reference (e.g. "Req 3", "Req 12.10").

        Returns:
            The matching FrameworkControlMapping.

        Raises:
            KeyError: If requirement_id is not in the catalogue.
        """
        if requirement_id not in self._catalogue:
            raise KeyError(
                f"No PCI DSS mapping found for requirement_id={requirement_id!r}"
            )
        return self._catalogue[requirement_id]

    def generate_report(self) -> FrameworkControlReport:
        """
        Generate a FrameworkControlReport for all PCI DSS catalogue entries.

        Returns:
            A frozen FrameworkControlReport with a UTC generated_at timestamp.
        """
        generated_at = datetime.now(timezone.utc).isoformat()
        return FrameworkControlReport(
            framework=ComplianceFramework.PCI_DSS,
            mappings=tuple(self._catalogue.values()),
            generated_at=generated_at,
        )

    def get_art32_mappings(self) -> Tuple[FrameworkControlMapping, ...]:
        """
        Return all PCI DSS controls relevant to GDPR Art 32 (Security of processing).

        Returns:
            A tuple of FrameworkControlMapping where art32_relevance is True.
        """
        return tuple(
            mapping
            for mapping in self._catalogue.values()
            if mapping.art32_relevance
        )
