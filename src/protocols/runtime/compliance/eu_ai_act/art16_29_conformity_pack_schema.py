# WQ-UNI-245
"""
runtime/compliance/eu_ai_act/art16_29_conformity_pack_schema.py -- WQ-UNI-245

EU AI Act Article 16-29 Conformity Pack Schema Definitions.

Defines the frozen dataclasses for the Art 16-29 conformity pack assembly
engine: sub-package reference records, CE marking attestation, EU declaration
of conformity, EU database registration payload, pack section, and the
root Art1629ConformityPack assembly record.

Design constraints:
    - All dataclasses frozen (immutable once constructed)
    - All timestamps ISO8601 UTC
    - SHA256 tamper-evidence hash required on Art1629ConformityPack
    - WQ-UNI-204 region/jurisdiction binding on all event emissions
    - Closed taxonomy: ConformitySection enum must not be extended

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Articles 16-29
    - Art 16: obligations for high-risk AI system providers
    - Art 17: external/notified-body conformity assessment
    - Art 18: EU declaration of conformity
    - Art 19: CE marking affixing
    - Art 20/23: EU database registration
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING, Optional
import hashlib
import json

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.eu_ai_act.provider_jurisdiction import ProviderJurisdiction


# ---------------------------------------------------------------------------
# Conformity Section -- Closed taxonomy enum
# ---------------------------------------------------------------------------

class ConformitySection(str, Enum):
    """
    Closed taxonomy of required Art 16-29 conformity pack sections.

    Each value corresponds to a distinct EU AI Act obligation that must be
    satisfied for a complete Art 16-29 conformity pack.

    Values:
        TECHNICAL_DOCUMENTATION    -- Art 11 + Annex IV
        RISK_MANAGEMENT           -- Art 9
        DATA_GOVERNANCE           -- Art 10
        TRANSPARENCY              -- Art 13
        HUMAN_OVERSIGHT           -- Art 14
        ACCURACY_ROBUSTNESS       -- Art 15
        CE_MARKING_ATTESTATION     -- Art 19
        EU_DECLARATION            -- Art 18
        EU_DATABASE_REGISTRATION  -- Art 20/23
        CONFORMITY_ASSESSMENT_REF -- Art 17 (reference to external assessment)
        POST_MARKET_MONITORING    -- Art 72 (reference; WQ-UNI-210)
    """
    TECHNICAL_DOCUMENTATION = "technical_documentation"
    RISK_MANAGEMENT = "risk_management"
    DATA_GOVERNANCE = "data_governance"
    TRANSPARENCY = "transparency"
    HUMAN_OVERSIGHT = "human_oversight"
    ACCURACY_ROBUSTNESS = "accuracy_robustness"
    CE_MARKING_ATTESTATION = "ce_marking_attestation"
    EU_DECLARATION = "eu_declaration"
    EU_DATABASE_REGISTRATION = "eu_database_registration"
    CONFORMITY_ASSESSMENT_REF = "conformity_assessment_ref"
    POST_MARKET_MONITORING = "post_market_monitoring"


_ALL_REQUIRED_SECTIONS: frozenset[ConformitySection] = frozenset(ConformitySection)


# ---------------------------------------------------------------------------
# Sub-Package Reference Records
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TechnicalDocRef:
    """Reference to an Art 11 technical documentation package (WQ-UNI-087)."""
    package_ref: str           # ART11TechnicalDocPackage.package_id
    system_id: str
    generated_at: str          # ISO8601 UTC
    complete: bool
    article_ref: str = "Art 11 + Annex IV"

    def to_dict(self) -> dict:
        return {
            "package_ref": self.package_ref,
            "system_id": self.system_id,
            "generated_at": self.generated_at,
            "complete": self.complete,
            "article_ref": self.article_ref,
        }


@dataclass(frozen=True)
class RiskMgmtRef:
    """Reference to an Art 9 risk management package (WQ-UNI-206)."""
    package_ref: str           # ART9RiskManagementPackage.package_id
    system_id: str
    generated_at: str
    complete: bool
    article_ref: str = "Art 9"

    def to_dict(self) -> dict:
        return {
            "package_ref": self.package_ref,
            "system_id": self.system_id,
            "generated_at": self.generated_at,
            "complete": self.complete,
            "article_ref": self.article_ref,
        }


@dataclass(frozen=True)
class DataGovRef:
    """Reference to an Art 10 data governance record."""
    record_ref: str
    system_id: str
    generated_at: str
    complete: bool
    article_ref: str = "Art 10"

    def to_dict(self) -> dict:
        return {
            "record_ref": self.record_ref,
            "system_id": self.system_id,
            "generated_at": self.generated_at,
            "complete": self.complete,
            "article_ref": self.article_ref,
        }


@dataclass(frozen=True)
class TransparencyRef:
    """Reference to an Art 13 transparency documentation record."""
    record_ref: str
    system_id: str
    generated_at: str
    complete: bool
    article_ref: str = "Art 13"

    def to_dict(self) -> dict:
        return {
            "record_ref": self.record_ref,
            "system_id": self.system_id,
            "generated_at": self.generated_at,
            "complete": self.complete,
            "article_ref": self.article_ref,
        }


@dataclass(frozen=True)
class HumanOversightRef:
    """Reference to an Art 14 human oversight surface binding."""
    surface_ref: str           # OperatorSurfaceService instance ID
    system_id: str
    generated_at: str
    complete: bool
    article_ref: str = "Art 14"

    def to_dict(self) -> dict:
        return {
            "surface_ref": self.surface_ref,
            "system_id": self.system_id,
            "generated_at": self.generated_at,
            "complete": self.complete,
            "article_ref": self.article_ref,
        }


@dataclass(frozen=True)
class AccuracyRef:
    """Reference to an Art 15 accuracy/robustness documentation record."""
    record_ref: str
    system_id: str
    generated_at: str
    complete: bool
    article_ref: str = "Art 15"

    def to_dict(self) -> dict:
        return {
            "record_ref": self.record_ref,
            "system_id": self.system_id,
            "generated_at": self.generated_at,
            "complete": self.complete,
            "article_ref": self.article_ref,
        }


# ---------------------------------------------------------------------------
# CE Marking Attestation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CEMarkingAttestation:
    """
    CE marking attestation evidence record (Art 19).

    Attests that CE marking has been or will be applied to the AI system.
    The attestation is NOT the act of marking itself — it is the documented
    evidence that the conditions for marking are satisfied.

    Fields:
        attestation_id:  Unique identifier.
        system_id:       AI system this attestation covers.
        ce_marking_applied: True if CE marking has been physically applied.
        marking_method:  "self-declaration" | "notified_body" (Art 17).
        basis:           Regulatory basis for marking (e.g. "Art 19(1)").
        attested_at:     ISO8601 UTC timestamp.
        attested_by:     Role/entity that authored the attestation.
        conditions_satisfied: Tuple of section names that are satisfied.
        article_ref:     Always "Art 19".
    """
    attestation_id: str
    system_id: str
    ce_marking_applied: bool
    marking_method: str          # "self-declaration" | "notified_body"
    basis: str
    attested_at: str             # ISO8601 UTC
    attested_by: str
    conditions_satisfied: tuple[str, ...]
    article_ref: str = "Art 19"

    def to_dict(self) -> dict:
        return {
            "attestation_id": self.attestation_id,
            "system_id": self.system_id,
            "ce_marking_applied": self.ce_marking_applied,
            "marking_method": self.marking_method,
            "basis": self.basis,
            "attested_at": self.attested_at,
            "attested_by": self.attested_by,
            "conditions_satisfied": list(self.conditions_satisfied),
            "article_ref": self.article_ref,
        }

    def __post_init__(self) -> None:
        if self.marking_method not in ("self-declaration", "notified_body"):
            raise CEAttestationError(
                f"marking_method must be 'self-declaration' or 'notified_body', "
                f"got {self.marking_method!r}"
            )
        if not self.conditions_satisfied:
            raise CEAttestationError("conditions_satisfied must be non-empty")
        if not self.attested_by:
            raise CEAttestationError("attested_by must be non-empty")


# ---------------------------------------------------------------------------
# EU Declaration of Conformity
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EUDeclarationOfConformity:
    """
    EU Declaration of Conformity template record (Art 18).

    Fulfills the requirement in Art 18 that the provider draws up and signs
    an EU declaration of conformity before placing the AI system on the market
    or putting it into service.

    Fields:
        declaration_id:  Unique identifier.
        system_id:       AI system this declaration covers.
        provider_name:   Legal name of the provider.
        provider_address: Registered place of business address.
        system_name:     Name of the AI system.
        system_description: Brief description of the system.
        serial_number:   System serial number / hardware ID.
        conformity_assessment_body: Notified body name+ID if applicable.
        art9_package_ref:  Reference to Art 9 risk management package.
        art11_package_ref: Reference to Art 11 technical doc package.
        art13_package_ref: Reference to Art 13 transparency documentation.
        art14_package_ref: Reference to Art 14 human oversight documentation.
        art15_package_ref: Reference to Art 15 accuracy documentation.
        declared_at:     ISO8601 UTC timestamp of signing.
        valid_until:     ISO8601 UTC expiry of declaration validity.
        article_ref:     Always "Art 18".
        signature_ref:   Reference to digital signature artifact if present.
    """
    declaration_id: str
    system_id: str
    provider_name: str
    provider_address: str
    system_name: str
    system_description: str
    serial_number: str
    conformity_assessment_body: Optional[str]
    art9_package_ref: str
    art11_package_ref: str
    art13_package_ref: str
    art14_package_ref: str
    art15_package_ref: str
    declared_at: str              # ISO8601 UTC
    valid_until: str              # ISO8601 UTC
    article_ref: str = "Art 18"
    signature_ref: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "declaration_id": self.declaration_id,
            "system_id": self.system_id,
            "provider_name": self.provider_name,
            "provider_address": self.provider_address,
            "system_name": self.system_name,
            "system_description": self.system_description,
            "serial_number": self.serial_number,
            "conformity_assessment_body": self.conformity_assessment_body,
            "art9_package_ref": self.art9_package_ref,
            "art11_package_ref": self.art11_package_ref,
            "art13_package_ref": self.art13_package_ref,
            "art14_package_ref": self.art14_package_ref,
            "art15_package_ref": self.art15_package_ref,
            "declared_at": self.declared_at,
            "valid_until": self.valid_until,
            "article_ref": self.article_ref,
            "signature_ref": self.signature_ref,
        }

    def __post_init__(self) -> None:
        if not self.provider_name or not self.provider_address:
            raise EUDeclarationError("provider_name and provider_address are required")
        if not self.art9_package_ref or not self.art11_package_ref:
            raise EUDeclarationError("art9_package_ref and art11_package_ref are required")


# ---------------------------------------------------------------------------
# EU Database Registration Payload
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EUDatabaseRegistrationPayload:
    """
    EU database (Art 20/23) registration payload.

    Produces the machine-readable payload required to register a high-risk
    AI system in the EU database operated by the Commission.

    Art 23 requires registration before the system is placed on the market
    or put into service. Art 20 sets out the information required.

    Fields:
        registration_id:     Unique identifier.
        system_id:           AI system identifier.
        provider_name:       Legal name of provider.
        provider_country:    EU member state of provider registration.
        system_name:         Commercial name of the AI system.
        system_serial:       Serial/hardware ID.
        annex_iii_category:  Annex III category applicable to the system.
        conformity_pack_ref: Reference to the Art 16-29 conformity pack ID.
        art9_package_ref:   Art 9 risk management package reference.
        art11_package_ref:  Art 11 technical documentation package reference.
        art14_surface_ref:   Art 14 human oversight surface reference.
        registration_date:   ISO8601 UTC date of registration.
        expiry_date:         ISO8601 UTC expiry date.
        status:              "pending" | "active" | "updated" | "withdrawn".
        article_ref:         Always "Art 20/23".
    """
    registration_id: str
    system_id: str
    provider_name: str
    provider_country: str        # EU member state code (e.g. "DE", "FR")
    system_name: str
    system_serial: str
    annex_iii_category: str       # AnnexIIICategory.value
    conformity_pack_ref: str
    art9_package_ref: str
    art11_package_ref: str
    art14_surface_ref: Optional[str]
    registration_date: str        # ISO8601 UTC date
    expiry_date: str              # ISO8601 UTC date
    status: str                   # "pending" | "active" | "updated" | "withdrawn"
    article_ref: str = "Art 20/23"
    provider_jurisdiction: Optional[ProviderJurisdiction] = None

    def to_dict(self) -> dict:
        result = {
            "registration_id": self.registration_id,
            "system_id": self.system_id,
            "provider_name": self.provider_name,
            "provider_country": self.provider_country,
            "system_name": self.system_name,
            "system_serial": self.system_serial,
            "annex_iii_category": self.annex_iii_category,
            "conformity_pack_ref": self.conformity_pack_ref,
            "art9_package_ref": self.art9_package_ref,
            "art11_package_ref": self.art11_package_ref,
            "art14_surface_ref": self.art14_surface_ref,
            "registration_date": self.registration_date,
            "expiry_date": self.expiry_date,
            "status": self.status,
            "article_ref": self.article_ref,
        }
        if self.provider_jurisdiction is not None:
            result["provider_jurisdiction"] = self.provider_jurisdiction.to_dict()
        return result

    def __post_init__(self) -> None:
        valid_statuses = {"pending", "active", "updated", "withdrawn"}
        if self.status not in valid_statuses:
            raise EUDatabasePayloadError(
                f"status must be one of {valid_statuses}, got {self.status!r}"
            )
        if len(self.provider_country) != 2:
            raise EUDatabasePayloadError(
                f"provider_country must be a 2-letter EU member state code, "
                f"got {self.provider_country!r}"
            )


# ---------------------------------------------------------------------------
# Conformity Pack Section
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ConformityPackSection:
    """
    A single section within the Art 16-29 conformity pack.

    Fields:
        section:          The ConformitySection this record satisfies.
        status:           "complete" | "incomplete" | "not_applicable".
        ref_record:       Union of all sub-package reference types above.
        article_ref:      The specific EU AI Act article reference.
        last_updated:     ISO8601 UTC timestamp of last update.
    """
    section: ConformitySection
    status: str                  # "complete" | "incomplete" | "not_applicable"
    ref_record: Optional[object]  # One of TechnicalDocRef, RiskMgmtRef, CEMarkingAttestation, etc.
    article_ref: str
    last_updated: str             # ISO8601 UTC

    def to_dict(self) -> dict:
        return {
            "section": self.section.value,
            "status": self.status,
            "ref_record": self.ref_record.to_dict() if self.ref_record else None,
            "article_ref": self.article_ref,
            "last_updated": self.last_updated,
        }

    def __post_init__(self) -> None:
        valid_statuses = {"complete", "incomplete", "not_applicable"}
        if self.status not in valid_statuses:
            raise ConformityPackError(
                f"status must be one of {valid_statuses}, got {self.status!r}"
            )


# ---------------------------------------------------------------------------
# Art 16-29 Conformity Pack (Root Assembly Record)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art1629ConformityPack:
    """
    Complete Art 16-29 conformity pack.

    This is the root assembly record. It is produced only when all applicable
    sections are either "complete" or "not_applicable". "incomplete" sections
    block pack completion.

    Fields:
        pack_id:            Unique identifier for this pack.
        system_id:          AI system this pack covers.
        provider_name:      Legal name of the provider.
        sections:           Tuple of ConformityPackSection — one per required section.
        pack_complete:      True only when all applicable sections are "complete".
        generated_at:       ISO8601 UTC timestamp of pack generation.
        valid_until:        ISO8601 UTC expiry of pack validity.
        regulatory_framework: Always "EU AI Act (EU) 2024/1689".
        pack_hash:          SHA256 hex of pack contents for tamper-evidence.
        article_refs:        Tuple of all article references this pack covers.
    """
    pack_id: str
    system_id: str
    provider_name: str
    sections: tuple[ConformityPackSection, ...]
    pack_complete: bool
    generated_at: str             # ISO8601 UTC
    valid_until: str              # ISO8601 UTC
    regulatory_framework: str = "EU AI Act (EU) 2024/1689"
    pack_hash: str = ""
    article_refs: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict:
        return {
            "pack_id": self.pack_id,
            "system_id": self.system_id,
            "provider_name": self.provider_name,
            "sections": [s.to_dict() for s in self.sections],
            "pack_complete": self.pack_complete,
            "generated_at": self.generated_at,
            "valid_until": self.valid_until,
            "regulatory_framework": self.regulatory_framework,
            "pack_hash": self.pack_hash,
            "article_refs": list(self.article_refs),
        }

    def __post_init__(self) -> None:
        if not self.provider_name:
            raise ConformityPackError("provider_name is required")

    def compute_hash(self) -> str:
        """Compute SHA256 hex hash of pack contents for tamper-evidence."""
        # Serialize pack contents excluding the hash itself
        content = {
            "pack_id": self.pack_id,
            "system_id": self.system_id,
            "provider_name": self.provider_name,
            "sections": [s.to_dict() for s in self.sections],
            "pack_complete": self.pack_complete,
            "generated_at": self.generated_at,
            "valid_until": self.valid_until,
            "regulatory_framework": self.regulatory_framework,
            "article_refs": list(self.article_refs),
        }
        content_str = json.dumps(content, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(content_str.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Export Format Enum
# ---------------------------------------------------------------------------

class ExportFormat(str, Enum):
    """Supported export formats for conformity pack export."""
    JSON = "json"
    PDF = "pdf"
    ZIP_BUNDLE = "zip_bundle"


# ---------------------------------------------------------------------------
# Conformity Pack Export Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ConformityPackExportResult:
    """
    Result of a conformity pack export operation.

    Fields:
        export_id:          Unique identifier for this export.
        pack_id:            Reference to the exported pack.
        format:             Export format used.
        file_path:          Path to the exported file.
        file_hash:          SHA256 hex of exported file.
        file_size_bytes:    Size of the exported file in bytes.
        exported_at:        ISO8601 UTC timestamp of export.
        exported_by:        Actor/system that performed the export.
        includes_artifacts: True if full artifacts are embedded.
    """
    export_id: str
    pack_id: str
    format: ExportFormat
    file_path: str
    file_hash: str          # SHA256 hex
    file_size_bytes: int
    exported_at: str        # ISO8601 UTC
    exported_by: str
    includes_artifacts: bool

    def to_dict(self) -> dict:
        return {
            "export_id": self.export_id,
            "pack_id": self.pack_id,
            "format": self.format.value,
            "file_path": self.file_path,
            "file_hash": self.file_hash,
            "file_size_bytes": self.file_size_bytes,
            "exported_at": self.exported_at,
            "exported_by": self.exported_by,
            "includes_artifacts": self.includes_artifacts,
        }


# ---------------------------------------------------------------------------
# Failure Modes -- Typed Exceptions
# ---------------------------------------------------------------------------

class ConformityPackError(ValueError):
    """Base exception for Art 16-29 conformity pack errors."""


class PackAssemblyIncompleteError(ConformityPackError):
    """
    Raised when pack assembly is attempted with incomplete sections.

    Triggers:
        - generate_pack() called when any required section is incomplete
        - add_ce_marking_attestation() called when check_completeness() is False
    """
    def __init__(self, missing_sections: list[str]) -> None:
        self.missing_sections = missing_sections
        super().__init__(f"Incomplete conformity pack; missing sections: {missing_sections}")


class PackExportError(ConformityPackError):
    """
    Raised when pack export fails.

    Triggers:
        - Export operation fails (file write, ZIP creation, etc.)
        - Export format is not supported
    """


class PackNotFoundError(ConformityPackError):
    """
    Raised when a requested pack_id is not found in the generator store.

    Triggers:
        - get_pack() called with an unknown pack_id
        - export_pack() called with an unknown pack_id
    """


class CEAttestationError(ConformityPackError):
    """
    Raised when CE marking attestation validation fails.

    Triggers:
        - attestation conditions_satisfied is empty
        - attested_by is empty
        - marking_method is not a known value
    """


class EUDeclarationError(ConformityPackError):
    """
    Raised when EU declaration of conformity validation fails.

    Triggers:
        - provider_name or provider_address is empty
        - art9_package_ref or art11_package_ref is empty
        - valid_until is not strictly after declared_at
    """


class EUDatabasePayloadError(ConformityPackError):
    """
    Raised when EU database registration payload validation fails.

    Triggers:
        - provider_country is not a valid 2-letter EU member state code
        - annex_iii_category is not a valid AnnexIIICategory value
        - status is not a known value
        - registration_date or expiry_date is not a valid ISO8601 date
    """