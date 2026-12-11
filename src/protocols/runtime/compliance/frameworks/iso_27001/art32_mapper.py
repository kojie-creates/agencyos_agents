# WQ-UNI-351
"""
ISO 27001 Art 32 Mapper — WQ-UNI-351 Phase 1.

Provides ISO 27001-specific Art 32 (GDPR Security of processing) mappings.
This module is a focused view on the intersection of ISO 27001 Annex A
controls and GDPR Art 32 requirements.
"""

from __future__ import annotations

from typing import Tuple

from src.protocols.runtime.compliance.frameworks.iso_27001.mapper import ISO27001Mapper
from src.protocols.runtime.compliance.frameworks.schema import FrameworkControlMapping


class ISO27001Art32Mapper:
    """
    Focused Art 32 mapper for ISO 27001.

    Provides a dedicated interface for querying the Art 32-relevant
    ISO 27001 controls. Delegates to ISO27001Mapper internally.

    Art 32 (Security of processing) requires:
      (a) pseudonymisation and encryption of personal data
      (b) ability to ensure confidentiality, integrity, availability
      (c) resilience of processing
      (d) regular testing of security measures
      (d) process for timely notification of breaches
    """

    def __init__(self) -> None:
        self._mapper = ISO27001Mapper()

    def get_art32_mappings(self) -> Tuple[FrameworkControlMapping, ...]:
        """
        Return all ISO 27001 controls relevant to GDPR Art 32.

        Returns:
            Tuple of FrameworkControlMapping where art32_relevance is True.
        """
        return self._mapper.get_art32_mappings()

    def get_art32_control_ids(self) -> Tuple[str, ...]:
        """
        Return all internal control_ids that are Art 32-relevant for ISO 27001.

        Returns:
            Tuple of internal control_id strings.
        """
        mappings = self._mapper.get_art32_mappings()
        return tuple(sorted({m.internal_control_id for m in mappings}))
