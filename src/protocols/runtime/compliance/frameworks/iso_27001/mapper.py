# WQ-UNI-351
"""
ISO 27001 Control Mapper — WQ-UNI-351 Phase 1.

Maps ISO 27001 Annex A controls to the internal control vocabulary.
Uses a static built-in catalogue following the same pattern as
GlobalStandardsMapper.

Admissibility rules:
  1. All outputs strictly derived from the static catalogue — no inference.
  2. map_control() raises KeyError if clause_ref is not in the catalogue.
  3. generate_report() returns all catalogue entries with UTC-timestamped generated_at.
  4. get_art32_mappings() returns only controls where art32_relevance is True.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Tuple

from src.protocols.runtime.compliance.frameworks.iso_27001.controls import ISO_27001_CONTROLS
from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    ComplianceStatus,
    FrameworkControlMapping,
    FrameworkControlReport,
)


# ---------------------------------------------------------------------------
# Built-in ISO 27001 control catalogue
# ---------------------------------------------------------------------------

_CATALOGUE: Dict[str, FrameworkControlMapping] = {
    clause_ref: FrameworkControlMapping(
        framework=ComplianceFramework.ISO_27001,
        clause_ref=clause_ref,
        internal_control_id=ctrl_id,
        description=description,
        art32_relevance=art32,
        status=ComplianceStatus.compliant,
    )
    for clause_ref, (ctrl_id, description, art32) in ISO_27001_CONTROLS.items()
}


# ---------------------------------------------------------------------------
# ISO27001Mapper
# ---------------------------------------------------------------------------

class ISO27001Mapper:
    """
    Maps ISO 27001 Annex A controls to the internal control vocabulary.

    Methods:
        map_control(clause_ref) -> FrameworkControlMapping
            Look up a single ISO 27001 control mapping.
            Raises KeyError if clause_ref is not in the catalogue.

        generate_report() -> FrameworkControlReport
            Collect all ISO 27001 catalogue entries and return an immutable report.

        get_art32_mappings() -> tuple[FrameworkControlMapping, ...]
            Return all ISO 27001 controls where art32_relevance is True.
    """

    def __init__(self) -> None:
        self._catalogue = _CATALOGUE

    def map_control(self, clause_ref: str) -> FrameworkControlMapping:
        """
        Look up the mapping for a single ISO 27001 clause reference.

        Args:
            clause_ref: ISO 27001 Annex A clause reference (e.g. "A.9.1.1").

        Returns:
            The matching FrameworkControlMapping.

        Raises:
            KeyError: If clause_ref is not in the catalogue.
        """
        if clause_ref not in self._catalogue:
            raise KeyError(
                f"No ISO 27001 mapping found for clause_ref={clause_ref!r}"
            )
        return self._catalogue[clause_ref]

    def generate_report(self) -> FrameworkControlReport:
        """
        Generate a FrameworkControlReport for all ISO 27001 catalogue entries.

        Returns:
            A frozen FrameworkControlReport with a UTC generated_at timestamp.
        """
        generated_at = datetime.now(timezone.utc).isoformat()
        return FrameworkControlReport(
            framework=ComplianceFramework.ISO_27001,
            mappings=tuple(self._catalogue.values()),
            generated_at=generated_at,
        )

    def get_art32_mappings(self) -> Tuple[FrameworkControlMapping, ...]:
        """
        Return all ISO 27001 controls relevant to GDPR Art 32 (Security of processing).

        Returns:
            A tuple of FrameworkControlMapping where art32_relevance is True.
        """
        return tuple(
            mapping
            for mapping in self._catalogue.values()
            if mapping.art32_relevance
        )
