# WQ-UNI-351
"""
EU GDPR Art 32 Control Mapper — WQ-UNI-351 Phase 1.

Maps EU GDPR Art 32 (Security of processing) controls to the internal control vocabulary.
Uses a static built-in catalogue following the same pattern as GlobalStandardsMapper.

IMPORTANT: This is standalone EU GDPR, distinct from UK GDPR (WQ-UNI-225).

Admissibility rules:
  1. All outputs strictly derived from the static catalogue — no inference.
  2. map_control() raises KeyError if article_ref is not in the catalogue.
  3. generate_report() returns all catalogue entries with UTC-timestamped generated_at.
  4. get_art32_mappings() returns all controls (all are Art 32 controls).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Tuple

from src.protocols.runtime.compliance.frameworks.gdpr.article_32 import GDPR_ART32_CONTROLS
from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    ComplianceStatus,
    FrameworkControlMapping,
    FrameworkControlReport,
)


# ---------------------------------------------------------------------------
# Built-in EU GDPR Art 32 control catalogue
# ---------------------------------------------------------------------------

_CATALOGUE: Dict[str, FrameworkControlMapping] = {
    clause_ref: FrameworkControlMapping(
        framework=ComplianceFramework.EU_GDPR,
        clause_ref=clause_ref,
        internal_control_id=ctrl_id,
        description=description,
        art32_relevance=art32,
        status=ComplianceStatus.compliant,
    )
    for clause_ref, (ctrl_id, description, art32) in GDPR_ART32_CONTROLS.items()
}


# ---------------------------------------------------------------------------
# GDPRMapper
# ---------------------------------------------------------------------------

class GDPRMapper:
    """
    Maps EU GDPR Art 32 controls to the internal control vocabulary.

    IMPORTANT: This module covers standalone EU GDPR Art 32.
    UK GDPR (WQ-UNI-225) is a separate module and must not be modified.

    Methods:
        map_control(article_ref) -> FrameworkControlMapping
            Look up a single GDPR Art 32 control mapping.
            Raises KeyError if article_ref is not in the catalogue.

        generate_report() -> FrameworkControlReport
            Collect all GDPR Art 32 catalogue entries and return an immutable report.

        get_art32_mappings() -> tuple[FrameworkControlMapping, ...]
            Return all GDPR Art 32 control mappings.
    """

    def __init__(self) -> None:
        self._catalogue = _CATALOGUE

    def map_control(self, article_ref: str) -> FrameworkControlMapping:
        """
        Look up the mapping for a single GDPR article reference.

        Args:
            article_ref: GDPR article reference (e.g. "Art 32(1)(a)").

        Returns:
            The matching FrameworkControlMapping.

        Raises:
            KeyError: If article_ref is not in the catalogue.
        """
        if article_ref not in self._catalogue:
            raise KeyError(
                f"No GDPR mapping found for article_ref={article_ref!r}"
            )
        return self._catalogue[article_ref]

    def generate_report(self) -> FrameworkControlReport:
        """
        Generate a FrameworkControlReport for all GDPR Art 32 catalogue entries.

        Returns:
            A frozen FrameworkControlReport with a UTC generated_at timestamp.
        """
        generated_at = datetime.now(timezone.utc).isoformat()
        return FrameworkControlReport(
            framework=ComplianceFramework.EU_GDPR,
            mappings=tuple(self._catalogue.values()),
            generated_at=generated_at,
        )

    def get_art32_mappings(self) -> Tuple[FrameworkControlMapping, ...]:
        """
        Return all GDPR Art 32 control mappings.

        Returns:
            A tuple of all FrameworkControlMapping records (all are Art 32 relevant).
        """
        return tuple(self._catalogue.values())
