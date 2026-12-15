# coding: utf-8
"""
runtime/compliance/brazil/anpd_package_schema.py -- WQ-BRA-004

ANPD-Ready Compliance Evidence Package Schema for Brazil PL-2338/2023.

Defines the complete schema for regulator-ready compliance evidence packages
submitted to ANPD (Autoridade Nacional de Proteção de Dados).

This is an aggregation layer that combines:
    - Risk classification (WQ-BRA-001)
    - Explanation artefacts (WQ-BRA-002)
    - Algorithmic Impact Assessment (WQ-BRA-003)
    - PRISM trace records (WQ-UNI-034)

Design constraints:
    - Regulator-ready output: structured for direct ANPD submission
    - Self-contained package: all evidence embedded, no external references
    - No internal-only fields exposed: sensitive operational data filtered
    - Export-ready: JSON, PDF, and ZIP bundle formats supported
    - Integrity verification: SHA256 hashes for all artifacts
    - Temporal validity: all records carry validity context

Regulatory basis:
    - PL-2338/2023 (Brazilian AI Legal Framework)
    - ANPD regulatory requirements for AI system registration
    - LGPD (Lei Geral de Proteção de Dados) data handling requirements
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Package Status and Type Enums
# ---------------------------------------------------------------------------


class PackageStatus(str, Enum):
    """
    Status of compliance evidence package.

    Values:
        DRAFT           -- Package being assembled, not ready for submission.
        READY_FOR_SUBMIT -- Complete package awaiting submission.
        SUBMITTED       -- Package submitted to ANPD.
        ACKNOWLEDGED    -- ANPD acknowledgment received.
        UNDER_REVIEW    -- Under regulatory review.
        APPROVED        -- Package approved by ANPD.
        REQUIRES_UPDATE -- ANPD requires additional information.
    """
    DRAFT = "draft"
    READY_FOR_SUBMIT = "ready_for_submit"
    SUBMITTED = "submitted"
    ACKNOWLEDGED = "acknowledged"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REQUIRES_UPDATE = "requires_update"


class PackageType(str, Enum):
    """
    Type of compliance evidence package.

    Values:
        INITIAL_REGISTRATION -- Initial system registration with ANPD.
        ANNUAL_REASSESSMENT  -- Annual compliance reassessment.
        MATERIAL_CHANGE      -- Triggered by material system changes.
        INCIDENT_RESPONSE    -- Triggered by significant incident.
        VOLUNTARY_UPDATE     -- Voluntary update with additional evidence.
    """
    INITIAL_REGISTRATION = "initial_registration"
    ANNUAL_REASSESSMENT = "annual_reassessment"
    MATERIAL_CHANGE = "material_change"
    INCIDENT_RESPONSE = "incident_response"
    VOLUNTARY_UPDATE = "voluntary_update"


# ---------------------------------------------------------------------------
# Evidence Item Schema
# ---------------------------------------------------------------------------


class EvidenceType(str, Enum):
    """
    Type of evidence artifact in the package.

    Values:
        RISK_CLASSIFICATION     -- Brazil risk classification result.
        EXPLANATION_ARTEFACT    -- LGPD-aligned explanation.
        AIA_REPORT              -- Algorithmic Impact Assessment report.
        PRISM_TRACE             -- PRISM evaluation trace record.
        VALIDATION_METRICS      -- System validation metrics.
        SUPERVISION_LOG         -- Human supervision records.
        TECHNICAL_DOCUMENTATION -- Technical system documentation.
        POLICY_DOCUMENT         -- Governance policy documents.
        AUDIT_REPORT            -- Third-party audit reports.
        INCIDENT_LOG            -- Security/incident records.
    """
    RISK_CLASSIFICATION = "risk_classification"
    EXPLANATION_ARTEFACT = "explanation_artefact"
    AIA_REPORT = "aia_report"
    PRISM_TRACE = "prism_trace"
    VALIDATION_METRICS = "validation_metrics"
    SUPERVISION_LOG = "supervision_log"
    TECHNICAL_DOCUMENTATION = "technical_documentation"
    POLICY_DOCUMENT = "policy_document"
    AUDIT_REPORT = "audit_report"
    INCIDENT_LOG = "incident_log"


class EvidenceSensitivity(str, Enum):
    """
    Sensitivity level of evidence for ANPD submission.

    Values:
        PUBLIC          -- Suitable for public disclosure.
        REGULATORY_ONLY -- For ANPD eyes only, not public.
        CONFIDENTIAL    -- Confidential business information.
        INTERNAL_ONLY   -- Internal use only, not for submission.
    """
    PUBLIC = "public"
    REGULATORY_ONLY = "regulatory_only"
    CONFIDENTIAL = "confidential"
    INTERNAL_ONLY = "internal_only"


@dataclass(frozen=True)
class EvidenceItem:
    """
    Individual evidence item in the compliance package.

    Fields:
        evidence_id:        Unique identifier for this evidence item.
        evidence_type:      EvidenceType classification.
        title:              Human-readable title.
        description:        Description of evidence content/purpose.
        sensitivity:        EvidenceSensitivity level.
        content_hash:       SHA256 hash of content (for integrity).
        content_ref:        Reference to actual content (path or embedded).
        generated_at:       ISO8601 UTC timestamp of generation.
        validity_start:     ISO8601 UTC start of validity period.
        validity_end:       ISO8601 UTC end of validity period.
        source_system:      System that generated this evidence.
        regulatory_refs:    Regulatory article/section citations.
    """
    evidence_id: str
    evidence_type: EvidenceType
    title: str
    description: str
    sensitivity: EvidenceSensitivity
    content_hash: str
    content_ref: str
    generated_at: str
    validity_start: str
    validity_end: str
    source_system: str
    regulatory_refs: Tuple[str, ...]

    def __post_init__(self) -> None:
        """Validate evidence item invariants."""
        # Hash must be 64 hex characters (SHA256)
        if len(self.content_hash) != 64:
            raise ValueError(
                f"content_hash must be 64 hex characters (SHA256), "
                f"got {len(self.content_hash)}"
            )

        # Validity end must be >= start
        if self.validity_end < self.validity_start:
            raise ValueError(
                f"validity_end ({self.validity_end}) must be >= "
                f"validity_start ({self.validity_start})"
            )

    def is_valid_at(self, reference_date: str) -> bool:
        """Check if evidence is valid at the given date."""
        return self.validity_start <= reference_date <= self.validity_end

    def is_submission_ready(self) -> bool:
        """Check if evidence is suitable for ANPD submission."""
        return self.sensitivity != EvidenceSensitivity.INTERNAL_ONLY

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "evidence_id": self.evidence_id,
            "evidence_type": self.evidence_type.value,
            "title": self.title,
            "description": self.description,
            "sensitivity": self.sensitivity.value,
            "content_hash": self.content_hash,
            "content_ref": self.content_ref,
            "generated_at": self.generated_at,
            "validity_start": self.validity_start,
            "validity_end": self.validity_end,
            "source_system": self.source_system,
            "regulatory_refs": list(self.regulatory_refs),
        }


# ---------------------------------------------------------------------------
# Package Manifest Schema
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PackageManifest:
    """
    Manifest listing all evidence items in the package.

    Provides an index of all artifacts with their metadata for
    regulator verification and integrity checking.

    Fields:
        manifest_id:        Unique manifest identifier.
        package_id:         Reference to parent ANPDCompliancePackage.
        total_items:        Total number of evidence items.
        items_by_type:      Count of items grouped by EvidenceType.
        items_by_sensitivity: Count grouped by EvidenceSensitivity.
        validity_range_start: Earliest validity_start in package.
        validity_range_end:   Latest validity_end in package.
        generated_at:       ISO8601 UTC timestamp of manifest generation.
    """
    manifest_id: str
    package_id: str
    total_items: int
    items_by_type: Dict[str, int]
    items_by_sensitivity: Dict[str, int]
    validity_range_start: str
    validity_range_end: str
    generated_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "manifest_id": self.manifest_id,
            "package_id": self.package_id,
            "total_items": self.total_items,
            "items_by_type": self.items_by_type,
            "items_by_sensitivity": self.items_by_sensitivity,
            "validity_range_start": self.validity_range_start,
            "validity_range_end": self.validity_range_end,
            "generated_at": self.generated_at,
        }


# ---------------------------------------------------------------------------
# ANPD Submission Metadata
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ANPDSubmissionMetadata:
    """
    Metadata for ANPD regulatory submission.

    Fields:
        submission_id:          Unique submission identifier.
        submitting_entity:      Legal entity name submitting to ANPD.
        entity_cnpj:            Brazilian CNPJ registration number.
        entity_address:         Registered business address.
        contact_email:          Regulatory contact email.
        contact_phone:          Regulatory contact phone.
        legal_representative:   Name of legal representative.
        system_name:            AI system name for registration.
        system_category:        System category per ANPD classification.
        submission_channel:     Channel used: "portal", "email", "manual".
        submission_date:        ISO8601 date of submission.
        anpd_protocol_number:   ANPD protocol number (assigned on receipt).
    """
    submission_id: str
    submitting_entity: str
    entity_cnpj: str
    entity_address: str
    contact_email: str
    contact_phone: str
    legal_representative: str
    system_name: str
    system_category: str
    submission_channel: str
    submission_date: str
    anpd_protocol_number: Optional[str]

    def __post_init__(self) -> None:
        """Validate submission metadata invariants."""
        valid_channels = frozenset({"portal", "email", "manual"})
        if self.submission_channel not in valid_channels:
            raise ValueError(
                f"submission_channel must be one of {valid_channels}, "
                f"got '{self.submission_channel}'"
            )

        # CNPJ format validation (basic check: 14 digits)
        digits = "".join(c for c in self.entity_cnpj if c.isdigit())
        if len(digits) != 14:
            raise ValueError(
                f"entity_cnpj must have 14 digits, got {len(digits)}"
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "submission_id": self.submission_id,
            "submitting_entity": self.submitting_entity,
            "entity_cnpj": self.entity_cnpj,
            "entity_address": self.entity_address,
            "contact_email": self.contact_email,
            "contact_phone": self.contact_phone,
            "legal_representative": self.legal_representative,
            "system_name": self.system_name,
            "system_category": self.system_category,
            "submission_channel": self.submission_channel,
            "submission_date": self.submission_date,
            "anpd_protocol_number": self.anpd_protocol_number,
        }


# ---------------------------------------------------------------------------
# Integrity Verification Record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IntegrityVerificationRecord:
    """
    Integrity verification record for the compliance package.

    Provides cryptographic proof of package integrity for
    regulatory audit purposes.

    Fields:
        verification_id:    Unique verification identifier.
        package_id:         Reference to ANPDCompliancePackage.
        package_hash:       SHA256 hash of complete package.
        manifest_hash:      SHA256 hash of manifest.
        evidence_hashes:    Map of evidence_id to SHA256 hash.
        verification_algo:  Algorithm used (e.g., "SHA256").
        verified_at:        ISO8601 UTC timestamp of verification.
        verified_by:        Actor/system performing verification.
        signature:          Optional digital signature (base64).
    """
    verification_id: str
    package_id: str
    package_hash: str
    manifest_hash: str
    evidence_hashes: Dict[str, str]
    verification_algo: str
    verified_at: str
    verified_by: str
    signature: Optional[str]

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "verification_id": self.verification_id,
            "package_id": self.package_id,
            "package_hash": self.package_hash,
            "manifest_hash": self.manifest_hash,
            "evidence_hashes": self.evidence_hashes,
            "verification_algo": self.verification_algo,
            "verified_at": self.verified_at,
            "verified_by": self.verified_by,
            "signature": self.signature,
        }


# ---------------------------------------------------------------------------
# Main ANPD Compliance Package Schema
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ANPDCompliancePackage:
    """
    Complete ANPD-ready compliance evidence package.

    This is the primary output artifact for WQ-BRA-004.
    The package aggregates all required evidence for regulatory
    submission under Brazil PL-2338/2023.

    Fields:
        package_id:             Unique package identifier.
        package_type:           PackageType classification.
        status:                 PackageStatus.
        system_id:              AI system identifier.
        system_name:            Human-readable system name.
        system_description:     Description of system purpose/functionality.

        # Core evidence (required)
        risk_classification:    BrazilClassificationResult (WQ-BRA-001).
        aia_report_ref:         Reference to AIA report (WQ-BRA-003).
        explanation_refs:       List of explanation artefact refs (WQ-BRA-002).

        # Supporting evidence
        evidence_items:         List of EvidenceItem in package.
        prism_trace_ref:        Optional PRISM trace reference (WQ-UNI-034).

        # Package metadata
        manifest:               PackageManifest index.
        submission_metadata:    Optional ANPDSubmissionMetadata.
        integrity_record:       IntegrityVerificationRecord.

        # Temporal context
        assembled_at:           ISO8601 timestamp of assembly.
        assembled_by:           Actor/system assembling package.
        validity_until:         ISO8601 date when package expires.

        # Regulatory metadata
        regulatory_framework:   Framework reference ("PL-2338/2023").
        anpd_category:          ANPD system category.
        lgpd_compliance:        True if LGPD data handling verified.

        # Export artifacts
        export_paths:           List of exported file paths.
    """
    package_id: str
    package_type: PackageType
    status: PackageStatus
    system_id: str
    system_name: str
    system_description: str

    # Core evidence (required)
    risk_classification: dict  # Serialized BrazilClassificationResult
    aia_report_ref: str  # Reference to AIA report
    explanation_refs: Tuple[str, ...]

    # Supporting evidence
    evidence_items: Tuple[EvidenceItem, ...]
    prism_trace_ref: Optional[str]

    # Package metadata
    manifest: PackageManifest
    submission_metadata: Optional[ANPDSubmissionMetadata]
    integrity_record: IntegrityVerificationRecord

    # Temporal context
    assembled_at: str
    assembled_by: str
    validity_until: str

    # Regulatory metadata
    regulatory_framework: str
    anpd_category: str
    lgpd_compliance: bool

    # Export artifacts
    export_paths: Tuple[str, ...]

    def __post_init__(self) -> None:
        """Validate ANPD compliance package invariants."""
        # Package must have at least one evidence item
        if len(self.evidence_items) == 0:
            raise ValueError(
                "ANPDCompliancePackage must have at least one evidence item"
            )

        # All evidence items must be submission-ready for submitted packages
        if self.status in (PackageStatus.SUBMITTED, PackageStatus.READY_FOR_SUBMIT):
            for item in self.evidence_items:
                if not item.is_submission_ready():
                    raise ValueError(
                        f"Evidence item '{item.evidence_id}' has sensitivity "
                        f"'{item.sensitivity.value}' which is not suitable "
                        f"for ANPD submission"
                    )

        # LGPD compliance is mandatory
        if not self.lgpd_compliance:
            raise ValueError(
                "ANPDCompliancePackage must have lgpd_compliance=True"
            )

        # AIA report required for HIGH risk systems (only for non-DRAFT packages)
        if self.status != PackageStatus.DRAFT:
            if self._is_high_risk() and not self.aia_report_ref:
                raise ValueError(
                    "HIGH risk systems must have an AIA report reference"
                )

    def _is_high_risk(self) -> bool:
        """Check if system is classified as HIGH risk."""
        risk_level = self.risk_classification.get("risk_level", "")
        return risk_level == "high"

    def get_submission_evidence(self) -> List[EvidenceItem]:
        """Get evidence items suitable for ANPD submission."""
        return [
            item for item in self.evidence_items
            if item.is_submission_ready()
        ]

    def get_evidence_by_type(self, evidence_type: EvidenceType) -> List[EvidenceItem]:
        """Get evidence items of a specific type."""
        return [
            item for item in self.evidence_items
            if item.evidence_type == evidence_type
        ]

    def verify_integrity(self, expected_hash: str) -> bool:
        """Verify package integrity against expected hash."""
        return self.integrity_record.package_hash == expected_hash

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "package_id": self.package_id,
            "package_type": self.package_type.value,
            "status": self.status.value,
            "system_id": self.system_id,
            "system_name": self.system_name,
            "system_description": self.system_description,
            "risk_classification": self.risk_classification,
            "aia_report_ref": self.aia_report_ref,
            "explanation_refs": list(self.explanation_refs),
            "evidence_items": [item.to_dict() for item in self.evidence_items],
            "prism_trace_ref": self.prism_trace_ref,
            "manifest": self.manifest.to_dict(),
            "submission_metadata": (
                self.submission_metadata.to_dict()
                if self.submission_metadata else None
            ),
            "integrity_record": self.integrity_record.to_dict(),
            "assembled_at": self.assembled_at,
            "assembled_by": self.assembled_by,
            "validity_until": self.validity_until,
            "regulatory_framework": self.regulatory_framework,
            "anpd_category": self.anpd_category,
            "lgpd_compliance": self.lgpd_compliance,
            "export_paths": list(self.export_paths),
        }


# ---------------------------------------------------------------------------
# Export Result Schema
# ---------------------------------------------------------------------------


class ExportFormat(str, Enum):
    """
    Export format for ANPD compliance package.

    Values:
        JSON        -- JSON format for programmatic consumption.
        PDF         -- PDF format for regulatory submission.
        ZIP_BUNDLE  -- ZIP archive with all artifacts embedded.
    """
    JSON = "json"
    PDF = "pdf"
    ZIP_BUNDLE = "zip_bundle"


@dataclass(frozen=True)
class ANPDExportResult:
    """
    Result of ANPD package export operation.

    Fields:
        export_id:          Unique export identifier.
        package_id:         Reference to exported ANPDCompliancePackage.
        format:             ExportFormat used.
        file_path:          Path to exported file.
        file_hash:          SHA256 hash of exported file.
        file_size_bytes:    Size of exported file in bytes.
        exported_at:        ISO8601 timestamp of export.
        exported_by:        Actor performing export.
        includes_artifacts: True if full artifacts are embedded.
    """
    export_id: str
    package_id: str
    format: ExportFormat
    file_path: str
    file_hash: str
    file_size_bytes: int
    exported_at: str
    exported_by: str
    includes_artifacts: bool

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "export_id": self.export_id,
            "package_id": self.package_id,
            "format": self.format.value,
            "file_path": self.file_path,
            "file_hash": self.file_hash,
            "file_size_bytes": self.file_size_bytes,
            "exported_at": self.exported_at,
            "exported_by": self.exported_by,
            "includes_artifacts": self.includes_artifacts,
        }


# ---------------------------------------------------------------------------
# Package Assembly Error Types
# ---------------------------------------------------------------------------


class ANPDPackageError(Exception):
    """Base error for ANPD package operations."""


class ANPDPackageAssemblyError(ANPDPackageError):
    """Raised when package assembly fails."""


class ANPDMissingEvidenceError(ANPDPackageError):
    """Raised when required evidence is missing."""


class ANPDIntegrityVerificationError(ANPDPackageError):
    """Raised when integrity verification fails."""


class ANPDExportError(ANPDPackageError):
    """Raised when export operation fails."""
