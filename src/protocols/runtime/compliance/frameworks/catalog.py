# WQ-UNI-351
"""
Framework Catalog — Unified facade for all compliance frameworks.
WQ-UNI-351 Phase 1.

Provides a single entry point for framework control queries,
regardless of which framework (Phase 1 or Phase 2) is being queried.

Phase 1 (implemented):
  ISO 27001, PCI DSS, EU GDPR

Phase 2 (deferred — NotImplementedError):
  HIPAA, FedRAMP, NIST CSF, CMMC, SOC 3, CSA STAR, NERC-CIP, NYDFS
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

from src.protocols.runtime.compliance.frameworks.gdpr.mapper import GDPRMapper
from src.protocols.runtime.compliance.frameworks.iso_27001.mapper import ISO27001Mapper
from src.protocols.runtime.compliance.frameworks.pci_dss.mapper import PCIDSSMapper
from src.protocols.runtime.compliance.frameworks.ccpa import CCPAMapper
from src.protocols.runtime.compliance.frameworks.soc2.mapper import SOC2Mapper
from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    FrameworkControlMapping,
    FrameworkControlReport,
)


class FrameworkCatalog:
    """
    Unified facade for all compliance frameworks.

    Methods:
        map_control(framework, clause_ref) -> FrameworkControlMapping
            Look up a control mapping for the specified framework and clause.
            Phase 2 frameworks raise NotImplementedError.

        generate_report(framework) -> FrameworkControlReport
            Generate a full control report for the specified framework.
            Phase 2 frameworks raise NotImplementedError.

        get_art32_mappings(framework) -> tuple[FrameworkControlMapping, ...]
            Return all Art 32-relevant controls for the specified framework.
            Phase 2 frameworks raise NotImplementedError.

        get_phase1_frameworks() -> tuple[ComplianceFramework, ...]
            Return the Phase 1 frameworks (ISO_27001, PCI_DSS, EU_GDPR).

        get_phase2_frameworks() -> tuple[ComplianceFramework, ...]
            Return the Phase 2 frameworks (deferred — not implemented).

        list_implemented_controls(framework) -> list[str]
            Return all clause_ref values for which a mapping exists.
    """

    def __init__(self) -> None:
        self._mappers: Dict[ComplianceFramework, Any] = {
            ComplianceFramework.ISO_27001: ISO27001Mapper(),
            ComplianceFramework.PCI_DSS:   PCIDSSMapper(),
            ComplianceFramework.EU_GDPR:  GDPRMapper(),
            ComplianceFramework.CCPA:     CCPAMapper(),
            ComplianceFramework.SOC_2:    SOC2Mapper(),
            # Phase 2: not loaded until implemented
        }

    def map_control(
        self,
        framework: ComplianceFramework,
        clause_ref: str,
    ) -> FrameworkControlMapping:
        """
        Look up a control mapping for the specified framework and clause.

        Args:
            framework:  The ComplianceFramework to query.
            clause_ref: Framework-specific clause reference.

        Returns:
            FrameworkControlMapping for the given (framework, clause_ref).

        Raises:
            NotImplementedError: If framework is Phase 2 (not yet implemented).
            KeyError: If clause_ref is not found in the framework's catalogue.
        """
        if framework not in self._mappers:
            raise NotImplementedError(
                f"{framework.value} implementation deferred to Phase 2"
            )
        return self._mappers[framework].map_control(clause_ref)

    def generate_report(
        self,
        framework: ComplianceFramework,
    ) -> FrameworkControlReport:
        """
        Generate a full control report for the specified framework.

        Args:
            framework: The ComplianceFramework to generate a report for.

        Returns:
            FrameworkControlReport for the given framework.

        Raises:
            NotImplementedError: If framework is Phase 2 (not yet implemented).
        """
        if framework not in self._mappers:
            raise NotImplementedError(
                f"{framework.value} implementation deferred to Phase 2"
            )
        return self._mappers[framework].generate_report()

    def get_art32_mappings(
        self,
        framework: ComplianceFramework,
    ) -> Tuple[FrameworkControlMapping, ...]:
        """
        Return all Art 32-relevant controls for the specified framework.

        Args:
            framework: The ComplianceFramework to query.

        Returns:
            Tuple of FrameworkControlMapping where art32_relevance is True.

        Raises:
            NotImplementedError: If framework is Phase 2 (not yet implemented).
        """
        if framework not in self._mappers:
            raise NotImplementedError(
                f"{framework.value} implementation deferred to Phase 2"
            )
        return self._mappers[framework].get_art32_mappings()

    def get_phase1_frameworks(self) -> Tuple[ComplianceFramework, ...]:
        """
        Return the Phase 1 frameworks (ISO_27001, PCI_DSS, EU_GDPR).

        Returns:
            Tuple of three ComplianceFramework values.
        """
        return (
            ComplianceFramework.ISO_27001,
            ComplianceFramework.PCI_DSS,
            ComplianceFramework.EU_GDPR,
            ComplianceFramework.CCPA,
            ComplianceFramework.SOC_2,
        )

    def get_phase2_frameworks(self) -> Tuple[ComplianceFramework, ...]:
        """
        Return the Phase 2 frameworks (deferred — not implemented).

        Returns:
            Tuple of deferred ComplianceFramework values.
        """
        return (
            ComplianceFramework.HIPAA,
            ComplianceFramework.FEDRAMP,
            ComplianceFramework.NIST_CSF,
            ComplianceFramework.CMMC,
            ComplianceFramework.SOC_3,
            ComplianceFramework.CSA_STAR,
            ComplianceFramework.NERC_CIP,
            ComplianceFramework.NYDFS,
        )

    def list_implemented_controls(
        self,
        framework: ComplianceFramework,
    ) -> list[str]:
        """
        Return all clause_ref values for which a mapping exists.

        Args:
            framework: The ComplianceFramework to query.

        Returns:
            List of clause reference strings.

        Raises:
            NotImplementedError: If framework is Phase 2 (not yet implemented).
        """
        if framework not in self._mappers:
            raise NotImplementedError(
                f"{framework.value} implementation deferred to Phase 2"
            )
        report = self._mappers[framework].generate_report()
        return [m.clause_ref for m in report.mappings]
