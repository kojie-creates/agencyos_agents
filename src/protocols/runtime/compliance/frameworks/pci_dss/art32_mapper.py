# WQ-UNI-351
"""
PCI DSS Art 32 Mapper — WQ-UNI-351 Phase 1.

Provides PCI DSS-specific Art 32 (GDPR Security of processing) mappings.
"""

from __future__ import annotations

from typing import Tuple

from src.protocols.runtime.compliance.frameworks.pci_dss.mapper import PCIDSSMapper
from src.protocols.runtime.compliance.frameworks.schema import FrameworkControlMapping


class PCIDSSArt32Mapper:
    """
    Focused Art 32 mapper for PCI DSS.

    Provides a dedicated interface for querying the Art 32-relevant
    PCI DSS controls. Delegates to PCIDSSMapper internally.
    """

    def __init__(self) -> None:
        self._mapper = PCIDSSMapper()

    def get_art32_mappings(self) -> Tuple[FrameworkControlMapping, ...]:
        """
        Return all PCI DSS controls relevant to GDPR Art 32.

        Returns:
            Tuple of FrameworkControlMapping where art32_relevance is True.
        """
        return self._mapper.get_art32_mappings()

    def get_art32_control_ids(self) -> Tuple[str, ...]:
        """
        Return all internal control_ids that are Art 32-relevant for PCI DSS.

        Returns:
            Tuple of internal control_id strings.
        """
        mappings = self._mapper.get_art32_mappings()
        return tuple(sorted({m.internal_control_id for m in mappings}))
