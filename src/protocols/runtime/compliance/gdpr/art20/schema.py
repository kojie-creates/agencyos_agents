"""
GDPR Art 20 Data Portability Schema — WQ-UNI-401.

Core data structures:
  - ProcessingBasis: consent | contract | legal_obligation | official_authority
  - RequestStatus: 8-state lifecycle (initiated → completed/failed)
  - VerificationMethod: authenticated_session | verified_written | eidas_qualified
  - ExportFormat: json | xml
  - ExclusionType: other_subject_data | legal_obligation | official_authority | non_automated
  - PortabilityRequest: main request record with mutable lifecycle state
  - LifecycleTransition: state change record
  - ExclusionRecord: audit log entry for each Art 20(3) exclusion
  - DeliveryRecord: delivery confirmation record
  - PortabilityAttestation: HMAC-signed compliance attestation
  - DataScope: summary of included/excluded data
  - LegalBasisVerification: Art 20(1) conditions check
  - PortabilityRequestSchema: EVF v2 10-domain compliance

Regulatory basis: GDPR Art 20 (EU) 2016/679

EVF instrument: gdpr-art20-v1
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class ProcessingBasis(str, enum.Enum):
    """Art 20(1) processing basis — consent or contract only for portability.

    legal_obligation and official_authority are Art 20(3)(b) exclusions.
    """
    CONSENT = "consent"
    CONTRACT = "contract"
    LEGAL_OBLIGATION = "legal_obligation"       # Art 20(3)(b) exclusion
    OFFICIAL_AUTHORITY = "official_authority"    # Art 20(3)(b) exclusion


class RequestStatus(str, enum.Enum):
    """8-state portability request lifecycle."""
    INITIATED = "initiated"                    # Subject submitted request
    IDENTITY_VERIFIED = "identity_verified"   # Identity confirmed
    EXTRACTING = "extracting"                  # Data extraction in progress
    FILTERING = "filtering"                   # Art 20(3) exclusions applied
    CONVERTING = "converting"                 # JSON/XML generation
    DELIVERING = "delivering"                 # Export transmitted
    COMPLETED = "completed"                   # Successfully delivered
    FAILED = "failed"                         # Unrecoverable error


class VerificationMethod(str, enum.Enum):
    """How subject identity was verified."""
    AUTHENTICATED_SESSION = "authenticated_session"
    VERIFIED_WRITTEN = "verified_written"
    EIDAS_QUALIFIED = "eidas_qualified"


class ExportFormat(str, enum.Enum):
    """Export format types."""
    JSON = "json"
    XML = "xml"


class DeliveryMethod(str, enum.Enum):
    """How export was delivered to subject."""
    DIRECT_TO_SUBJECT = "direct_to_subject"
    NOMINATED_CONTROLLER = "nominated_controller"


class ExclusionType(str, enum.Enum):
    """Art 20(3) exclusion types."""
    OTHER_SUBJECT_DATA = "other_subject_data"   # Art 20(3)(a)
    LEGAL_OBLIGATION = "legal_obligation"       # Art 20(3)(b)
    OFFICIAL_AUTHORITY = "official_authority"    # Art 20(3)(b)
    NON_AUTOMATED = "non_automated"             # Art 20(2) qualifier


# ---------------------------------------------------------------------------
# Identity and Verification Records
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ControllerIdentity:
    """Controller identity for export metadata."""
    name: str
    contact: str
    registration_number: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "contact": self.contact,
            "registration_number": self.registration_number,
        }


@dataclass(frozen=True)
class VerificationRecord:
    """
    Identity verification record.

    Fields:
      verification_id: Unique identifier.
      request_id: Reference to portability request.
      method: How identity was verified.
      verified_at: ISO8601 when verification occurred.
      subject_pseudonym: Pseudonymized subject identifier used for data access.
    """
    verification_id: str
    request_id: uuid.UUID
    method: VerificationMethod
    verified_at: str
    subject_pseudonym: str

    def to_dict(self) -> dict:
        return {
            "verification_id": self.verification_id,
            "request_id": str(self.request_id),
            "method": self.method.value,
            "verified_at": self.verified_at,
            "subject_pseudonym": self.subject_pseudonym,
        }


# ---------------------------------------------------------------------------
# Lifecycle Transition
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LifecycleTransition:
    """
    Record of a state change in the request lifecycle.

    Fields:
      from_state: Previous state.
      to_state: New state.
      timestamp: ISO8601 when transition occurred.
      triggered_by: Actor or system that triggered the transition.
      event_id: Unique identifier for this transition event.
      metadata: Additional context (reason, method, etc.).
    """
    from_state: RequestStatus
    to_state: RequestStatus
    timestamp: datetime
    triggered_by: str
    event_id: uuid.UUID
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "from_state": self.from_state.value,
            "to_state": self.to_state.value,
            "timestamp": self.timestamp.isoformat(),
            "triggered_by": self.triggered_by,
            "event_id": str(self.event_id),
            "metadata": self.metadata,
        }


# ---------------------------------------------------------------------------
# Exclusion Records
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ExclusionRecord:
    """
    Audit log entry for each Art 20(3) exclusion applied.

    Fields:
      request_id: The portability request this exclusion belongs to.
      record_id: Which data record was excluded.
      field_or_tag: Which field/tag was excluded (category or field name).
      exclusion_type: Type of exclusion.
      legal_basis: "Art 20(3)(a)" or "Art 20(3)(b)".
      obligation_reference: Legal reference (e.g. court order number) if applicable.
      attribution_rule: Which rule in the decision table triggered this exclusion.
      excluded_at: ISO8601 when exclusion was applied.
      excluded_by: System component that applied the exclusion.
    """
    request_id: uuid.UUID
    record_id: str
    field_or_tag: str
    exclusion_type: ExclusionType
    legal_basis: str              # "Art 20(3)(a)" or "Art 20(3)(b)"
    obligation_reference: Optional[str]
    attribution_rule: str
    excluded_at: datetime
    excluded_by: str = "exclusion_filter"

    def to_dict(self) -> dict:
        return {
            "request_id": str(self.request_id),
            "record_id": self.record_id,
            "field_or_tag": self.field_or_tag,
            "exclusion_type": self.exclusion_type.value,
            "legal_basis": self.legal_basis,
            "obligation_reference": self.obligation_reference,
            "attribution_rule": self.attribution_rule,
            "excluded_at": self.excluded_at.isoformat(),
            "excluded_by": self.excluded_by,
        }


@dataclass(frozen=True)
class ExclusionSummary:
    """
    Summary of exclusions for attestation.

    Fields:
      exclusion_type: Type of exclusion.
      legal_basis: Art 20(3)(a) or Art 20(3)(b).
      count: Number of records excluded of this type.
    """
    exclusion_type: str
    legal_basis: str
    count: int

    def to_dict(self) -> dict:
        return {
            "exclusion_type": self.exclusion_type,
            "legal_basis": self.legal_basis,
            "count": self.count,
        }


# ---------------------------------------------------------------------------
# Data Scope
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DataScope:
    """
    Summary of data included and excluded in the export.

    Fields:
      categories_included: List of data categories included.
      categories_excluded: Summary of exclusion types and counts.
      total_records_included: Total record count included.
      total_records_excluded: Total record count excluded.
    """
    categories_included: List[str]
    categories_excluded: List[ExclusionSummary]
    total_records_included: int
    total_records_excluded: int

    def to_dict(self) -> dict:
        return {
            "categories_included": self.categories_included,
            "categories_excluded": [e.to_dict() for e in self.categories_excluded],
            "total_records_included": self.total_records_included,
            "total_records_excluded": self.total_records_excluded,
        }


# ---------------------------------------------------------------------------
# Legal Basis Verification
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LegalBasisVerification:
    """
    Verification that Art 20(1) conditions are met.

    Fields:
      art20_1_conditions_met: True if all Art 20(1) conditions satisfied.
      consent_record_ref: Consent record reference (if basis is consent).
      contract_record_ref: Contract record reference (if basis is contract).
      automated_processing_confirmed: True if processing is automated.
      verification_performed_at: ISO8601 when verification was performed.
    """
    art20_1_conditions_met: bool
    consent_record_ref: Optional[str]
    contract_record_ref: Optional[str]
    automated_processing_confirmed: bool
    verification_performed_at: datetime

    def to_dict(self) -> dict:
        return {
            "art20_1_conditions_met": self.art20_1_conditions_met,
            "consent_record_ref": self.consent_record_ref,
            "contract_record_ref": self.contract_record_ref,
            "automated_processing_confirmed": self.automated_processing_confirmed,
            "verification_performed_at": self.verification_performed_at.isoformat(),
        }


# ---------------------------------------------------------------------------
# Delivery Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DeliveryRecord:
    """
    Record of export delivery to subject.

    Fields:
      request_id: The portability request.
      delivery_timestamp: ISO8601 when delivery occurred.
      delivery_method: How the export was delivered.
      delivery_recipient: Where/to whom the export was delivered.
      export_format: Format of the delivered export.
      digest_verified: True if SHA-256 digest was verified at delivery.
    """
    request_id: uuid.UUID
    delivery_timestamp: datetime
    delivery_method: DeliveryMethod
    delivery_recipient: str
    export_format: ExportFormat
    digest_verified: bool

    def to_dict(self) -> dict:
        return {
            "request_id": str(self.request_id),
            "delivery_timestamp": self.delivery_timestamp.isoformat(),
            "delivery_method": self.delivery_method.value,
            "delivery_recipient": self.delivery_recipient,
            "export_format": self.export_format.value,
            "digest_verified": self.digest_verified,
        }


# ---------------------------------------------------------------------------
# Portability Request
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DataCategory:
    """
    A data category with its fields and values.

    Used in JSON/XML export structure.
    """
    category_name: str
    fields: List[str]
    values: List[object]
    source_system: str
    last_updated: str

    def to_dict(self) -> dict:
        return {
            "category_name": self.category_name,
            "fields": self.fields,
            "values": self.values,
            "source_system": self.source_system,
            "last_updated": self.last_updated,
        }


@dataclass
class PortabilityRequest:
    """
    Art 20 portability request record.

    This is the central data structure for the portability workflow.

    Fields:
      request_id: Unique identifier.
      subject_id: Pseudonymized subject identifier.
      request_timestamp: ISO8601 when request was submitted.
      verification_method: How subject identity was verified.
      processing_basis: consent | contract | legal_obligation | official_authority.
      data_categories: Data categories requested for export.
      excluded_categories: Art 20(3) exclusion records applied.
      export_format: Primary export format (json | xml).
      export_digest: SHA-256 digest of the export file.
      delivery_timestamp: ISO8601 when delivery occurred (None if not delivered).
      delivery_method: How export was delivered (None if not delivered).
      delivery_recipient: Delivery recipient (None if not delivered).
      status: Current 8-state lifecycle status.
      lifecycle_trace: List of all lifecycle transitions.
      controller_identity: Controller information for export metadata.
      consent_record_ref: Consent record reference (if consent basis).
      contract_record_ref: Contract record reference (if contract basis).
    """
    request_id: uuid.UUID
    subject_id: str
    request_timestamp: datetime
    verification_method: VerificationMethod
    processing_basis: ProcessingBasis
    data_categories: List[str]
    excluded_categories: List[ExclusionRecord]
    export_format: ExportFormat
    export_digest: str
    delivery_timestamp: Optional[datetime]
    delivery_method: Optional[DeliveryMethod]
    delivery_recipient: Optional[str]
    status: RequestStatus
    lifecycle_trace: List[LifecycleTransition]
    controller_identity: ControllerIdentity
    consent_record_ref: Optional[str] = None
    contract_record_ref: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "request_id": str(self.request_id),
            "subject_id": self.subject_id,
            "request_timestamp": self.request_timestamp.isoformat(),
            "verification_method": self.verification_method.value,
            "processing_basis": self.processing_basis.value,
            "data_categories": self.data_categories,
            "excluded_categories": [e.to_dict() for e in self.excluded_categories],
            "export_format": self.export_format.value,
            "export_digest": self.export_digest,
            "delivery_timestamp": (
                self.delivery_timestamp.isoformat()
                if self.delivery_timestamp else None
            ),
            "delivery_method": (
                self.delivery_method.value
                if self.delivery_method else None
            ),
            "delivery_recipient": self.delivery_recipient,
            "status": self.status.value,
            "lifecycle_trace": [t.to_dict() for t in self.lifecycle_trace],
            "controller_identity": self.controller_identity.to_dict(),
            "consent_record_ref": self.consent_record_ref,
            "contract_record_ref": self.contract_record_ref,
        }

    def add_transition(self, transition: LifecycleTransition) -> "PortabilityRequest":
        """Return a new PortabilityRequest with the transition appended."""
        return PortabilityRequest(
            request_id=self.request_id,
            subject_id=self.subject_id,
            request_timestamp=self.request_timestamp,
            verification_method=self.verification_method,
            processing_basis=self.processing_basis,
            data_categories=self.data_categories,
            excluded_categories=self.excluded_categories,
            export_format=self.export_format,
            export_digest=self.export_digest,
            delivery_timestamp=self.delivery_timestamp,
            delivery_method=self.delivery_method,
            delivery_recipient=self.delivery_recipient,
            status=self.status,
            lifecycle_trace=self.lifecycle_trace + [transition],
            controller_identity=self.controller_identity,
            consent_record_ref=self.consent_record_ref,
            contract_record_ref=self.contract_record_ref,
        )

    def update_status(self, new_status: RequestStatus) -> "PortabilityRequest":
        """Return a new PortabilityRequest with updated status."""
        return PortabilityRequest(
            request_id=self.request_id,
            subject_id=self.subject_id,
            request_timestamp=self.request_timestamp,
            verification_method=self.verification_method,
            processing_basis=self.processing_basis,
            data_categories=self.data_categories,
            excluded_categories=self.excluded_categories,
            export_format=self.export_format,
            export_digest=self.export_digest,
            delivery_timestamp=self.delivery_timestamp,
            delivery_method=self.delivery_method,
            delivery_recipient=self.delivery_recipient,
            status=new_status,
            lifecycle_trace=self.lifecycle_trace,
            controller_identity=self.controller_identity,
            consent_record_ref=self.consent_record_ref,
            contract_record_ref=self.contract_record_ref,
        )

    def set_export_digest(self, digest: str) -> "PortabilityRequest":
        """Return a new PortabilityRequest with the export digest set."""
        return PortabilityRequest(
            request_id=self.request_id,
            subject_id=self.subject_id,
            request_timestamp=self.request_timestamp,
            verification_method=self.verification_method,
            processing_basis=self.processing_basis,
            data_categories=self.data_categories,
            excluded_categories=self.excluded_categories,
            export_format=self.export_format,
            export_digest=digest,
            delivery_timestamp=self.delivery_timestamp,
            delivery_method=self.delivery_method,
            delivery_recipient=self.delivery_recipient,
            status=self.status,
            lifecycle_trace=self.lifecycle_trace,
            controller_identity=self.controller_identity,
            consent_record_ref=self.consent_record_ref,
            contract_record_ref=self.contract_record_ref,
        )

    def set_delivery(
        self,
        timestamp: datetime,
        method: DeliveryMethod,
        recipient: str,
    ) -> "PortabilityRequest":
        """Return a new PortabilityRequest with delivery information set."""
        return PortabilityRequest(
            request_id=self.request_id,
            subject_id=self.subject_id,
            request_timestamp=self.request_timestamp,
            verification_method=self.verification_method,
            processing_basis=self.processing_basis,
            data_categories=self.data_categories,
            excluded_categories=self.excluded_categories,
            export_format=self.export_format,
            export_digest=self.export_digest,
            delivery_timestamp=timestamp,
            delivery_method=method,
            delivery_recipient=recipient,
            status=self.status,
            lifecycle_trace=self.lifecycle_trace,
            controller_identity=self.controller_identity,
            consent_record_ref=self.consent_record_ref,
            contract_record_ref=self.contract_record_ref,
        )

    def add_exclusion(self, exclusion: ExclusionRecord) -> "PortabilityRequest":
        """Return a new PortabilityRequest with the exclusion appended."""
        return PortabilityRequest(
            request_id=self.request_id,
            subject_id=self.subject_id,
            request_timestamp=self.request_timestamp,
            verification_method=self.verification_method,
            processing_basis=self.processing_basis,
            data_categories=self.data_categories,
            excluded_categories=self.excluded_categories + [exclusion],
            export_format=self.export_format,
            export_digest=self.export_digest,
            delivery_timestamp=self.delivery_timestamp,
            delivery_method=self.delivery_method,
            delivery_recipient=self.delivery_recipient,
            status=self.status,
            lifecycle_trace=self.lifecycle_trace,
            controller_identity=self.controller_identity,
            consent_record_ref=self.consent_record_ref,
            contract_record_ref=self.contract_record_ref,
        )


# ---------------------------------------------------------------------------
# Portability Attestation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PortabilityAttestation:
    """
    HMAC-signed compliance attestation for Art 20 portability export.

    Embedded in export metadata; immutable once signed.

    Fields:
      attestation_id: Unique identifier.
      request_id: Reference to the portability request.
      subject_pseudonym: Pseudonymized subject identifier.
      data_scope: Summary of included/excluded data.
      legal_basis_verification: Art 20(1) conditions verification.
      export_format: Format of the exported data.
      schema_version: EVF schema version.
      export_digest: SHA-256 of export file.
      verification_method: How subject identity was verified.
      controller_identity: Controller information.
      attestation_timestamp: ISO8601 when attestation was signed.
      signature: HMAC-SHA256 signature over all preceding fields.
      embedded_in: Which export this is embedded in.
    """
    attestation_id: uuid.UUID
    request_id: uuid.UUID
    subject_pseudonym: str
    data_scope: DataScope
    legal_basis_verification: LegalBasisVerification
    export_format: ExportFormat
    schema_version: str
    export_digest: str
    verification_method: VerificationMethod
    controller_identity: ControllerIdentity
    attestation_timestamp: datetime
    signature: str
    embedded_in: str   # "json_export" | "xml_export"

    def to_dict(self) -> dict:
        return {
            "attestation_id": str(self.attestation_id),
            "request_id": str(self.request_id),
            "subject_pseudonym": self.subject_pseudonym,
            "data_scope": self.data_scope.to_dict(),
            "legal_basis_verification": self.legal_basis_verification.to_dict(),
            "export_format": self.export_format.value,
            "schema_version": self.schema_version,
            "export_digest": self.export_digest,
            "verification_method": self.verification_method.value,
            "controller_identity": self.controller_identity.to_dict(),
            "attestation_timestamp": self.attestation_timestamp.isoformat(),
            "signature": self.signature,
            "embedded_in": self.embedded_in,
        }


# ---------------------------------------------------------------------------
# EVF v2 10-Domain Schema Compliance
# ---------------------------------------------------------------------------

class PortabilityRequestSchema:
    """
    EVF v2 10-domain schema compliance for Art 20.

    Art 20 maps to the 4 EVF v2 domains as specified:
      portability_request_intake  -> data_subject_rights
      data_extraction             -> export
      exclusion_filter             -> audit
      format_conversion            -> interoperability
      delivery                     -> data_subject_rights
      attestation                  -> audit

    Domains covered:
      data_subject_rights — Art 20 portability rights enforcement
      export — data extraction and format conversion
      interoperability — machine-readable format stability
      audit — compliance record and attestation
    """

    SCHEMA_ID = "gdpr-art20-v1"
    VERSION = "1.0.0"

    DOMAIN_MAP: Dict[str, str] = {
        "portability_request_intake": "data_subject_rights",
        "data_extraction": "export",
        "exclusion_filter": "audit",
        "format_conversion": "interoperability",
        "delivery": "data_subject_rights",
        "attestation": "audit",
    }

    @classmethod
    def get_evf_domains(cls) -> List[str]:
        """Return the 4 EVF v2 domains covered by Art 20."""
        return list(set(cls.DOMAIN_MAP.values()))

    @classmethod
    def get_enforcement_points(cls) -> List[str]:
        """Return all 6 enforcement points."""
        return list(cls.DOMAIN_MAP.keys())
