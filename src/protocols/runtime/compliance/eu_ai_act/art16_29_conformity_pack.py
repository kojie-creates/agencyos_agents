# WQ-UNI-245
"""
runtime/compliance/eu_ai_act/art16_29_conformity_pack.py -- WQ-UNI-245

EU AI Act Article 16-29 Conformity Pack Assembly Engine — Entry Point.

Public re-exports and factory function for the Art 16-29 conformity pack
assembly engine.

Usage::

    from src.protocols.runtime.compliance.eu_ai_act import (
        get_conformity_pack_generator,
        Art1629ConformityPackGenerator,
        Art1629ConformityPack,
        ConformityPackSection,
        ConformitySection,
        TechnicalDocRef,
        RiskMgmtRef,
        DataGovRef,
        TransparencyRef,
        HumanOversightRef,
        AccuracyRef,
        CEMarkingAttestation,
        EUDeclarationOfConformity,
        EUDatabaseRegistrationPayload,
        ConformityPackExportResult,
        ExportFormat,
        PackAssemblyIncompleteError,
        PackExportError,
        PackNotFoundError,
        CEAttestationError,
        EUDeclarationError,
        EUDatabasePayloadError,
    )

    # Get the singleton generator
    generator = get_conformity_pack_generator(event_log=event_log)

    # Bind sub-packages
    generator.bind_art11_package(TechnicalDocRef(...))
    generator.bind_art9_package(RiskMgmtRef(...))
    # ... bind other sections

    # Generate complete pack
    pack = generator.generate_pack(system_id="sys-1", provider_name="Provider Co.")

    # Export to JSON
    export = generator.export_pack(pack_id=pack.pack_id, format=ExportFormat.JSON)

Authority: WQ-UNI-245 architect design (2026-04-17)
"""

from __future__ import annotations

import threading
from typing import Optional

from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack_generator import (
    Art1629ConformityPackGenerator,
    CONFORMITY_PACK_GENERATOR_VERSION,
)
from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack_schema import (
    Art1629ConformityPack,
    ConformityPackSection,
    ConformitySection,
    TechnicalDocRef,
    RiskMgmtRef,
    DataGovRef,
    TransparencyRef,
    HumanOversightRef,
    AccuracyRef,
    CEMarkingAttestation,
    EUDeclarationOfConformity,
    EUDatabaseRegistrationPayload,
    ConformityPackExportResult,
    ExportFormat,
    ConformityPackError,
    PackAssemblyIncompleteError,
    PackExportError,
    PackNotFoundError,
    CEAttestationError,
    EUDeclarationError,
    EUDatabasePayloadError,
    _ALL_REQUIRED_SECTIONS,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Singleton management
# ---------------------------------------------------------------------------

_generator_instance: Optional[Art1629ConformityPackGenerator] = None
_generator_lock = threading.Lock()


def get_conformity_pack_generator(
    event_log: Optional[ImmutableEventLog] = None,
    region: str = "EU",
    jurisdiction: str = "EU",
) -> Art1629ConformityPackGenerator:
    """
    Get the Art 16-29 conformity pack generator singleton.

    Thread-safe lazy initialization. If an instance already exists with the
    same event_log, region, and jurisdiction parameters, it is returned.
    Otherwise, a new instance is created.

    Args:
        event_log: Optional ImmutableEventLog for event emission.
        region: WQ-UNI-204 region binding for event emissions.
        jurisdiction: WQ-UNI-204 jurisdiction binding for event emissions.

    Returns:
        The singleton Art1629ConformityPackGenerator instance.
    """
    global _generator_instance

    with _generator_lock:
        if _generator_instance is None:
            _generator_instance = Art1629ConformityPackGenerator(
                event_log=event_log,
                region=region,
                jurisdiction=jurisdiction,
            )
        return _generator_instance


def reset_conformity_pack_generator() -> None:
    """
    Reset the singleton generator instance.

    Testing only. Thread-safe.
    """
    global _generator_instance

    with _generator_lock:
        _generator_instance = None


__all__ = [
    # Generator
    "Art1629ConformityPackGenerator",
    "CONFORMITY_PACK_GENERATOR_VERSION",
    "get_conformity_pack_generator",
    "reset_conformity_pack_generator",
    # Root assembly record
    "Art1629ConformityPack",
    "ConformityPackSection",
    "ConformitySection",
    "_ALL_REQUIRED_SECTIONS",
    # Sub-package reference types
    "TechnicalDocRef",
    "RiskMgmtRef",
    "DataGovRef",
    "TransparencyRef",
    "HumanOversightRef",
    "AccuracyRef",
    # Attestation and declaration types
    "CEMarkingAttestation",
    "EUDeclarationOfConformity",
    "EUDatabaseRegistrationPayload",
    # Export types
    "ConformityPackExportResult",
    "ExportFormat",
    # Exceptions
    "ConformityPackError",
    "PackAssemblyIncompleteError",
    "PackExportError",
    "PackNotFoundError",
    "CEAttestationError",
    "EUDeclarationError",
    "EUDatabasePayloadError",
    # Event types (from art16_29_event_types)
    "art1629_pack_section_bound",
    "art1629_pack_generated",
    "art1629_pack_export_requested",
    "art1629_pack_export_completed",
    "art1629_pack_incomplete_violation",
]