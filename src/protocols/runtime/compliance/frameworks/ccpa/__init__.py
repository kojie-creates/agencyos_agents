"""
WQ-UNI-3084 -- CCPA Framework Mapper.

Provides CCPAMapper that reads control definitions from controls.py
and wraps the CCPA compliance engine via the FrameworkCatalog facade.

This replaces the Phase 2 stub (WQ-UNI-351) while maintaining backward
compatibility for anyone importing from src.protocols.runtime.compliance.frameworks.ccpa.
"""

from __future__ import annotations

from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    ComplianceStatus,
    FrameworkControlMapping,
    FrameworkControlReport,
)
from src.protocols.runtime.compliance.frameworks.ccpa.controls import CCPA_CONTROLS


class CCPAMapper:
    """
    CCPA control mapper.

    Maps CCPA sections to internal control vocabulary using the
    CCPA_CONTROLS dictionary from controls.py.

    Methods:
        map_control(clause_ref) -> FrameworkControlMapping
        generate_report() -> FrameworkControlReport
        get_art32_mappings() -> tuple
    """

    def map_control(self, clause_ref: str) -> FrameworkControlMapping:
        """
        Map a CCPA clause reference to an internal control.

        Args:
            clause_ref: CCPA section reference (e.g., "1798.100").

        Returns:
            FrameworkControlMapping for the given clause.

        Raises:
            KeyError: If clause_ref is not found.
        """
        if clause_ref not in CCPA_CONTROLS:
            raise KeyError(f"CCPA clause not found: {clause_ref}")

        control = CCPA_CONTROLS[clause_ref]
        return FrameworkControlMapping(
            framework=ComplianceFramework.CCPA,
            clause_ref=clause_ref,
            internal_control_id=control["internal_control_id"],
            description=control["description"],
            art32_relevance=control.get("art32_relevance", False),
            status=ComplianceStatus(control.get("status", "compliant")),
        )

    def generate_report(self) -> FrameworkControlReport:
        """
        Generate a full control report for CCPA.

        Returns:
            FrameworkControlReport with all mapped controls.
        """
        from datetime import datetime, timezone

        mappings = tuple(
            self.map_control(clause_ref) for clause_ref in sorted(CCPA_CONTROLS.keys())
        )
        return FrameworkControlReport(
            framework=ComplianceFramework.CCPA,
            mappings=mappings,
            generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )

    def get_art32_mappings(self) -> tuple:
        """
        Return all Art 32-relevant controls for CCPA.

        Returns:
            Tuple of FrameworkControlMapping where art32_relevance is True.
        """
        result = []
        for clause_ref in sorted(CCPA_CONTROLS.keys()):
            control = CCPA_CONTROLS[clause_ref]
            if control.get("art32_relevance", False):
                result.append(self.map_control(clause_ref))
        return tuple(result)
