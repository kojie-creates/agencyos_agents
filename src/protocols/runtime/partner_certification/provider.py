"""
WQ-UNI-493 — OBEXGATE Referral Partner Certification Programme: Provider Interface.

NitiLogicStandardProvider is the read-only interface through which Niti Logic
provides certification standards to OBEXGATE.

Authority boundary (REQ-WQ-UNI-493-006, REQ-WQ-UNI-493-016):
    - Niti Logic holds certification standard authority. OBEXGATE MUST NOT
      define standards.
    - This ABC enforces the boundary: OBEXGATE can only READ through this
      interface. There are no write methods.
    - Implementations may read from a file, API, database, or other source
      controlled by Niti Logic.

Liability boundary (REQ-WQ-UNI-493-014):
    - Niti Logic is liable for competency standard accuracy and assessment
      correctness.
    - OBEXGATE is liable for credential integrity and verification accuracy.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.protocols.runtime.partner_certification.schema import (
    CertificationTierDefinition,
    CompetencyDomain,
)


class NitiLogicStandardProvider(ABC):
    """Interface through which Niti Logic provides certification standards.

    OBEXGATE calls this interface to read standards. Niti Logic implements
    it. This is the enforcement mechanism for the authority boundary:
    OBEXGATE cannot define standards because it can only READ through this
    interface (REQ-WQ-UNI-493-006, REQ-WQ-UNI-493-016).

    There are no write methods on this interface. Niti Logic controls the
    implementation and delivery mechanism.
    """

    @abstractmethod
    def get_active_tier_definitions(self) -> list[CertificationTierDefinition]:
        """Return all currently active tier definitions.

        Active = the latest version of each tier_code that has not been
        deprecated. Niti Logic controls what is active.
        """
        ...

    @abstractmethod
    def get_tier_definition(
        self, tier_code: str, version: str | None = None
    ) -> CertificationTierDefinition | None:
        """Return a specific tier definition by code and optional version.

        If version is None, return the latest active version.
        Returns None if the tier code or version does not exist.
        """
        ...

    @abstractmethod
    def get_competency_domains(self) -> list[CompetencyDomain]:
        """Return all competency domains defined by Niti Logic."""
        ...

    @abstractmethod
    def get_competency_domain(self, domain_code: str) -> CompetencyDomain | None:
        """Return a specific competency domain by code."""
        ...
