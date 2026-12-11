# WQ-UNI-351 Phase 2 stub — now delegates to runtime/compliance/fedramp/ (WQ-UNI-3083)
"""
FedRAMP (Federal Risk and Authorization Management Program).

Delegates to runtime.compliance.fedramp engine (WQ-UNI-3083).
Maintains backward compatibility with existing FrameworkControlMapping API.
"""

from __future__ import annotations

from datetime import datetime, timezone

from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    ComplianceStatus,
    FrameworkControlMapping,
    FrameworkControlReport,
)


class FedRAMPMapper:
    """Delegates to runtime/compliance/fedramp/ engine (WQ-UNI-3083)."""

    def __init__(self) -> None:
        from src.protocols.runtime.compliance.fedramp.engine import FedRAMPAssessmentEngine

        self._engine = FedRAMPAssessmentEngine()

    def map_control(self, clause_ref: str) -> FrameworkControlMapping:
        """
        Map a FedRAMP/NIST control ID to a FrameworkControlMapping.

        Args:
            clause_ref: NIST SP 800-53 control identifier (e.g. "AC-1").

        Returns:
            A FrameworkControlMapping with the control details.

        Raises:
            KeyError: If the control_id is not recognised.
        """
        control = self._engine._controls[clause_ref]
        return FrameworkControlMapping(
            framework=ComplianceFramework.FEDRAMP,
            clause_ref=clause_ref,
            internal_control_id=f"fedramp-{clause_ref.lower()}",
            description=control.description,
            art32_relevance=clause_ref
            in ("AC-1", "AC-2", "AU-1", "AU-2", "CM-1", "CM-2",
                "CP-1", "IA-1", "IA-2", "SC-1", "SC-8", "SI-1", "SI-2"),
            status=ComplianceStatus.deferred,
        )

    def generate_report(self) -> FrameworkControlReport:
        """
        Generate a summary FrameworkControlReport.

        Returns:
            A FrameworkControlReport with all control mappings.
        """
        mappings = []
        for control_id in sorted(self._engine._controls.keys()):
            mapping = self.map_control(control_id)
            mappings.append(mapping)

        return FrameworkControlReport(
            framework=ComplianceFramework.FEDRAMP,
            mappings=tuple(mappings),
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

    def get_art32_mappings(self) -> tuple:
        """
        Return FedRAMP controls relevant to GDPR Art 32 security of processing.

        Returns:
            Tuple of control_ids that map to Art 32 security domains.
        """
        art32_relevant = ("AC-1", "AC-2", "AU-1", "AU-2", "CM-1", "CM-2",
                          "CP-1", "IA-1", "IA-2", "SC-1", "SC-8", "SI-1", "SI-2")
        return tuple(
            ctrl for ctrl in art32_relevant
            if ctrl in self._engine._controls
        )
