# WQ-UNI-330
"""
runtime/compliance/eu_ai_act/art30_41_submission_envelope.py -- WQ-UNI-330

EU AI Act Articles 30-41 Submission Envelope.

Implements option (b) from the WQ-UNI-330 architect disposition: a thin wrapper
that packages Art 16-29 pack outputs into a format suitable for submission to a
notified body. This is NOT an implementation of Art 30-39 obligations -- those
fall on Member States and notified bodies. This module packages the existing
Art 16-29 outputs (CE marking attestation, EU declaration, EU database
registration payload) into a submission-ready envelope.

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Articles 30-41 scope decision
    - Art 40 (conformity assessment procedures) is addressed by the Art 16-29
      pack -- the pack produces the declaration, CE marking, and EU database
      registration that conformity assessment procedures validate against.
    - Art 16-29 outputs (Art 18 EU declaration, Art 19 CE marking, Art 20/23
      EU database registration) are the inputs to notified body assessment.

§4.5b note:
    This module is a doc+runtime hybrid:
    - Runtime: NotifiedBodySubmissionEnvelope dataclass + generator; purely
      derived from validated Art 16-29 pack inputs.
    - Doc: SubmissionEnvelopeManifest is a structured document artifact;
      the ZIP bundle it produces is the human-readable submission package.

Design constraints:
    - All dataclasses frozen (immutable once constructed)
    - All timestamps ISO8601 UTC
    - SHA256 tamper-evidence hash on the envelope
    - Strictly derived from Art1629ConformityPack inputs -- no new obligations
    - NotifiedBodySubmissionType enum is a closed taxonomy

Author: WQ-UNI-330 Engineering
"""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, timezone, timedelta
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.eu_ai_act.provider_jurisdiction import ProviderJurisdiction

from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack_schema import (
    Art1629ConformityPack,
    ConformityPackSection,
    ConformitySection,
    CEMarkingAttestation,
    EUDeclarationOfConformity,
    EUDatabaseRegistrationPayload,
    ConformityPackError,
    ConformityPackExportResult,
    ExportFormat,
)


# ---------------------------------------------------------------------------
# Notified Body Submission Type -- Closed taxonomy
# ---------------------------------------------------------------------------

class NotifiedBodySubmissionType(str, Enum):
    """
    Closed taxonomy of notified body submission package types.

    Values:
        INITIAL_ASSESSMENT     -- Initial conformity assessment (Art 40)
        PERIODIC_REASSESSMENT  -- Periodic reassessment (Art 40(3))
        SUBSTANTIVE_CHANGE     -- Notification of substantive change (Art 40(4))
        VOLUNTARY              -- Voluntary submission for pre-assessment
    """
    INITIAL_ASSESSMENT = "initial_assessment"
    PERIODIC_REASSESSMENT = "periodic_reassessment"
    SUBSTANTIVE_CHANGE = "substantive_change"
    VOLUNTARY = "voluntary"


# ---------------------------------------------------------------------------
# Submission Envelope Manifest (document artifact)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SubmissionEnvelopeManifest:
    """
    Structured document artifact -- the cover page / checklist of the
    notified body submission package.

    This is a frozen dataclass representation of the submission cover
    document. The document is assembled by the generator and included
    in the submission ZIP bundle.

    Fields:
        manifest_id:          Unique identifier.
        submission_type:      Type of notified body submission.
        pack_id:              Reference to the Art 16-29 conformity pack.
        system_id:            AI system identifier.
        system_name:          Commercial name of the AI system.
        provider_name:        Legal name of the provider.
        provider_country:     2-letter EU member state code.
        notified_body_id:     Notified body identifier (if assigned).
        submission_reference: Provider's internal submission reference.
        submitted_at:         ISO8601 UTC timestamp.
        valid_until:           ISO8601 UTC expiry of this submission.
        enclosed_artifacts:    List of enclosed artifact names.
        ce_marking_included:   True if CE marking attestation is enclosed.
        eu_declaration_included: True if EU declaration is enclosed.
        db_registration_included: True if EU DB registration payload is enclosed.
        regulatory_framework: Always "EU AI Act (EU) 2024/1689".
        manifest_hash:        SHA256 hex for tamper-evidence.
        article_refs:          Article references covered by this submission.
    """
    manifest_id: str
    submission_type: NotifiedBodySubmissionType
    pack_id: str
    system_id: str
    system_name: str
    provider_name: str
    provider_country: str
    notified_body_id: Optional[str]
    submission_reference: str
    submitted_at: str               # ISO8601 UTC
    valid_until: str                # ISO8601 UTC
    enclosed_artifacts: tuple[str, ...]
    ce_marking_included: bool
    eu_declaration_included: bool
    db_registration_included: bool
    regulatory_framework: str = "EU AI Act (EU) 2024/1689"
    manifest_hash: str = ""
    article_refs: tuple[str, ...] = field(default_factory=tuple)
    provider_jurisdiction: Optional[ProviderJurisdiction] = None

    def to_dict(self) -> dict:
        result = {
            "manifest_id": self.manifest_id,
            "submission_type": self.submission_type.value,
            "pack_id": self.pack_id,
            "system_id": self.system_id,
            "system_name": self.system_name,
            "provider_name": self.provider_name,
            "provider_country": self.provider_country,
            "notified_body_id": self.notified_body_id,
            "submission_reference": self.submission_reference,
            "submitted_at": self.submitted_at,
            "valid_until": self.valid_until,
            "enclosed_artifacts": list(self.enclosed_artifacts),
            "ce_marking_included": self.ce_marking_included,
            "eu_declaration_included": self.eu_declaration_included,
            "db_registration_included": self.db_registration_included,
            "regulatory_framework": self.regulatory_framework,
            "manifest_hash": self.manifest_hash,
            "article_refs": list(self.article_refs),
        }
        if self.provider_jurisdiction is not None:
            result["provider_jurisdiction"] = self.provider_jurisdiction.to_dict()
        return result

    def compute_hash(self) -> str:
        """Compute SHA256 hex of manifest contents for tamper-evidence."""
        content = {
            "manifest_id": self.manifest_id,
            "submission_type": self.submission_type.value,
            "pack_id": self.pack_id,
            "system_id": self.system_id,
            "system_name": self.system_name,
            "provider_name": self.provider_name,
            "provider_country": self.provider_country,
            "notified_body_id": self.notified_body_id,
            "submission_reference": self.submission_reference,
            "submitted_at": self.submitted_at,
            "valid_until": self.valid_until,
            "enclosed_artifacts": list(self.enclosed_artifacts),
            "ce_marking_included": self.ce_marking_included,
            "eu_declaration_included": self.eu_declaration_included,
            "db_registration_included": self.db_registration_included,
            "regulatory_framework": self.regulatory_framework,
            "article_refs": list(self.article_refs),
        }
        if self.provider_jurisdiction is not None:
            content["provider_jurisdiction"] = self.provider_jurisdiction.to_dict()
        content_str = json.dumps(content, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(content_str.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Notified Body Submission Envelope (root record)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class NotifiedBodySubmissionEnvelope:
    """
    Complete notified body submission envelope.

    Packages all relevant Art 16-29 pack outputs (CE marking attestation,
    EU declaration of conformity, EU database registration payload) into a
    single submission envelope suitable for transmission to a notified body.

    This is the root assembly record for Art 30-41 submission packaging.
    It is produced by the NotifiedBodySubmissionEnvelopeGenerator from a
    complete Art1629ConformityPack.

    Fields:
        envelope_id:           Unique identifier.
        submission_type:       Type of submission (NotifiedBodySubmissionType).
        pack_id:               Reference to the Art 16-29 conformity pack.
        system_id:             AI system identifier.
        system_name:           Commercial name of the AI system.
        provider_name:         Legal name of the provider.
        provider_country:      2-letter EU member state code.
        notified_body_id:      Notified body identifier (if assigned).
        submission_reference:   Provider's internal submission reference.
        manifest:              The submission envelope manifest document.
        ce_attestation:        CE marking attestation (Art 19) if present.
        eu_declaration:        EU declaration of conformity (Art 18) if present.
        eu_db_payload:         EU database registration payload (Art 20/23) if present.
        conformity_pack_summary: Summary dict of the Art 16-29 pack.
        submitted_at:          ISO8601 UTC timestamp.
        valid_until:            ISO8601 UTC expiry of this envelope.
        regulatory_framework:   Always "EU AI Act (EU) 2024/1689".
        envelope_hash:         SHA256 hex for tamper-evidence.
        article_refs:           Article references covered by this envelope.
    """
    envelope_id: str
    submission_type: NotifiedBodySubmissionType
    pack_id: str
    system_id: str
    system_name: str
    provider_name: str
    provider_country: str
    notified_body_id: Optional[str]
    submission_reference: str
    manifest: SubmissionEnvelopeManifest
    ce_attestation: Optional[CEMarkingAttestation]
    eu_declaration: Optional[EUDeclarationOfConformity]
    eu_db_payload: Optional[EUDatabaseRegistrationPayload]
    conformity_pack_summary: dict
    submitted_at: str               # ISO8601 UTC
    valid_until: str                # ISO8601 UTC
    regulatory_framework: str = "EU AI Act (EU) 2024/1689"
    envelope_hash: str = ""
    article_refs: tuple[str, ...] = field(default_factory=tuple)
    provider_jurisdiction: Optional[ProviderJurisdiction] = None

    def to_dict(self) -> dict:
        result = {
            "envelope_id": self.envelope_id,
            "submission_type": self.submission_type.value,
            "pack_id": self.pack_id,
            "system_id": self.system_id,
            "system_name": self.system_name,
            "provider_name": self.provider_name,
            "provider_country": self.provider_country,
            "notified_body_id": self.notified_body_id,
            "submission_reference": self.submission_reference,
            "manifest": self.manifest.to_dict(),
            "ce_attestation": self.ce_attestation.to_dict() if self.ce_attestation else None,
            "eu_declaration": self.eu_declaration.to_dict() if self.eu_declaration else None,
            "eu_db_payload": self.eu_db_payload.to_dict() if self.eu_db_payload else None,
            "conformity_pack_summary": self.conformity_pack_summary,
            "submitted_at": self.submitted_at,
            "valid_until": self.valid_until,
            "regulatory_framework": self.regulatory_framework,
            "envelope_hash": self.envelope_hash,
            "article_refs": list(self.article_refs),
        }
        if self.provider_jurisdiction is not None:
            result["provider_jurisdiction"] = self.provider_jurisdiction.to_dict()
        return result

    def compute_hash(self) -> str:
        """Compute SHA256 hex of envelope contents for tamper-evidence."""
        content = {
            "envelope_id": self.envelope_id,
            "submission_type": self.submission_type.value,
            "pack_id": self.pack_id,
            "system_id": self.system_id,
            "system_name": self.system_name,
            "provider_name": self.provider_name,
            "provider_country": self.provider_country,
            "notified_body_id": self.notified_body_id,
            "submission_reference": self.submission_reference,
            "manifest": self.manifest.to_dict(),
            "ce_attestation": self.ce_attestation.to_dict() if self.ce_attestation else None,
            "eu_declaration": self.eu_declaration.to_dict() if self.eu_declaration else None,
            "eu_db_payload": self.eu_db_payload.to_dict() if self.eu_db_payload else None,
            "conformity_pack_summary": self.conformity_pack_summary,
            "submitted_at": self.submitted_at,
            "valid_until": self.valid_until,
            "regulatory_framework": self.regulatory_framework,
            "article_refs": list(self.article_refs),
        }
        if self.provider_jurisdiction is not None:
            content["provider_jurisdiction"] = self.provider_jurisdiction.to_dict()
        content_str = json.dumps(content, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(content_str.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Submission Envelope Export Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SubmissionEnvelopeExportResult:
    """
    Result of a submission envelope export operation.

    Fields:
        export_id:          Unique identifier for this export.
        envelope_id:        Reference to the exported envelope.
        format:             Export format (JSON or ZIP_BUNDLE).
        file_path:          Path to the exported file.
        file_hash:          SHA256 hex of exported file.
        file_size_bytes:    Size of the exported file in bytes.
        exported_at:        ISO8601 UTC timestamp.
        exported_by:        Actor/system that performed the export.
    """
    export_id: str
    envelope_id: str
    format: ExportFormat
    file_path: str
    file_hash: str           # SHA256 hex
    file_size_bytes: int
    exported_at: str         # ISO8601 UTC
    exported_by: str

    def to_dict(self) -> dict:
        return {
            "export_id": self.export_id,
            "envelope_id": self.envelope_id,
            "format": self.format.value,
            "file_path": self.file_path,
            "file_hash": self.file_hash,
            "file_size_bytes": self.file_size_bytes,
            "exported_at": self.exported_at,
            "exported_by": self.exported_by,
        }


# ---------------------------------------------------------------------------
# Failure Modes
# ---------------------------------------------------------------------------

class SubmissionEnvelopeError(ConformityPackError):
    """Base exception for submission envelope errors."""
    pass


class EnvelopeExportError(SubmissionEnvelopeError):
    """
    Raised when submission envelope export fails.

    Triggers:
        - ZIP bundle creation fails
        - File write operation fails
        - Required artifact is missing from the pack
    """
    pass


class EnvelopePackIncompleteError(SubmissionEnvelopeError):
    """
    Raised when envelope assembly is attempted with insufficient pack data.

    Triggers:
        - No CE attestation in the pack when one is required for the submission
        - Pack is not complete (pack_complete=False)
    """
    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__(f"Pack missing required artifacts: {missing}")


# ---------------------------------------------------------------------------
# Submission Envelope Generator
# ---------------------------------------------------------------------------

_SUBMISSION_VALIDITY_PERIOD = timedelta(days=30)


class NotifiedBodySubmissionEnvelopeGenerator:
    """
    Notified Body Submission Envelope Assembly Engine.

    Thread-safe; internal state protected by threading.RLock.

    Responsibilities:
        - assemble_envelope(): Assemble a submission envelope from a complete
          Art1629ConformityPack and submission metadata.
        - export_envelope(): Export envelope to JSON or ZIP bundle format.
        - get_envelope(): Retrieve envelope by ID.
        - list_envelopes(): List envelopes, optionally filtered.

    Admissibility rules:
        - assemble_envelope() requires a complete Art1629ConformityPack
          (pack_complete=True) -- incompleteness means the pack is not ready
          for notified body submission.
        - CE marking attestation is required for standard submissions.
        - EU declaration is required for all submissions.
        - The generator does NOT create Art 16-29 artifacts -- it only
          packages existing ones from the provided pack.

    §4.5b note:
        The assembled ZIP bundle is a doc artifact: it contains the manifest
        (structured document), the CE attestation record, the EU declaration,
        and the DB registration payload. The JSON export is the machine-readable
        representation of the full envelope. Both are derived strictly from
        the Art1629ConformityPack inputs.
    """

    _DEFAULT_OUTPUT_DIR = "runtime_state/art30_41_submission_envelopes"

    def __init__(
        self,
        output_dir: str = _DEFAULT_OUTPUT_DIR,
    ) -> None:
        """
        Initialize the submission envelope generator.

        Args:
            output_dir: Directory for exported submission envelopes.
        """
        self._lock = threading.RLock()
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)
        self._envelopes: Dict[str, NotifiedBodySubmissionEnvelope] = {}
        self._exports: Dict[str, SubmissionEnvelopeExportResult] = {}

    def assemble_envelope(
        self,
        pack: Art1629ConformityPack,
        submission_type: NotifiedBodySubmissionType,
        submission_reference: str,
        system_name: str,
        provider_country: str,
        notified_body_id: Optional[str] = None,
        *,
        system_id: Optional[str] = None,
        valid_days: int = 30,
        provider_domicile: str = "",
        output_jurisdictions: tuple[str, ...] = (),
        eu_aia_deferral_date: Optional[date] = None,
    ) -> NotifiedBodySubmissionEnvelope:
        """
        Assemble a notified body submission envelope from a complete pack.

        The envelope packages all relevant Art 16-29 outputs (CE attestation,
        EU declaration, EU DB registration payload) into a submission-ready
        envelope.

        Args:
            pack:             Complete Art1629ConformityPack to package.
            submission_type:  Type of notified body submission.
            submission_reference: Provider's internal submission reference.
            system_name:      Commercial name of the AI system.
            provider_country: 2-letter EU member state code of provider.
            notified_body_id: Notified body identifier (if already assigned).
            system_id:        Override system_id (defaults to pack.system_id).
            valid_days:       Validity period for this envelope (default 30).

        Returns:
            NotifiedBodySubmissionEnvelope assembly record.

        Raises:
            EnvelopePackIncompleteError: If pack is not complete or is missing
              required Art 16-29 artifacts.
            SubmissionEnvelopeError: If validation fails.
        """
        with self._lock:
            # --- Validate pack completeness ---
            if not pack.pack_complete:
                raise EnvelopePackIncompleteError([
                    "Art 16-29 conformity pack is not complete; "
                    "pack_complete=False",
                ])

            # --- Extract artifacts from pack sections ---
            ce_attestation: Optional[CEMarkingAttestation] = None
            eu_declaration: Optional[EUDeclarationOfConformity] = None
            eu_db_payload: Optional[EUDatabaseRegistrationPayload] = None
            enclosed_artifacts: List[str] = []
            article_refs_set: set = set()

            for section in pack.sections:
                article_refs_set.add(section.article_ref)
                if isinstance(section.ref_record, CEMarkingAttestation):
                    ce_attestation = section.ref_record
                elif isinstance(section.ref_record, EUDeclarationOfConformity):
                    eu_declaration = section.ref_record
                elif isinstance(section.ref_record, EUDatabaseRegistrationPayload):
                    eu_db_payload = section.ref_record

            # --- Validate required artifacts ---
            missing: List[str] = []
            if eu_declaration is None:
                missing.append("EU declaration of conformity (Art 18)")
            # CE attestation is required for standard submissions
            if ce_attestation is None and submission_type != NotifiedBodySubmissionType.VOLUNTARY:
                missing.append("CE marking attestation (Art 19)")

            if missing:
                raise EnvelopePackIncompleteError(missing)

            if ce_attestation:
                enclosed_artifacts.append("ce_marking_attestation.json")
            if eu_declaration:
                enclosed_artifacts.append("eu_declaration_of_conformity.json")
            if eu_db_payload:
                enclosed_artifacts.append("eu_database_registration_payload.json")
            enclosed_artifacts.append("submission_manifest.json")
            enclosed_artifacts.append("conformity_pack_summary.json")

            # --- Derive provider_country from EU DB payload if not given ---
            final_provider_country = provider_country
            if eu_db_payload is not None and not provider_country:
                final_provider_country = eu_db_payload.provider_country

            # --- Timestamps ---
            submitted_at = datetime.now(timezone.utc).isoformat()
            valid_until = (
                datetime.now(timezone.utc) + timedelta(days=valid_days)
            ).isoformat()

            # --- Build ProviderJurisdiction when domicile is provided ---
            pj: Optional[ProviderJurisdiction] = None
            if provider_domicile:
                from src.protocols.runtime.compliance.eu_ai_act.provider_jurisdiction import (
                    ProviderJurisdiction,
                )
                pj = ProviderJurisdiction(
                    provider_domicile=provider_domicile,
                    output_jurisdictions=output_jurisdictions,
                    eu_aia_deferral_date=eu_aia_deferral_date,
                )

            # --- Build manifest ---
            envelope_id = f"nb-submission-{uuid.uuid4().hex[:12]}"
            manifest_id = f"manifest-{uuid.uuid4().hex[:12]}"

            manifest = SubmissionEnvelopeManifest(
                manifest_id=manifest_id,
                submission_type=submission_type,
                pack_id=pack.pack_id,
                system_id=system_id or pack.system_id,
                system_name=system_name,
                provider_name=pack.provider_name,
                provider_country=final_provider_country,
                notified_body_id=notified_body_id,
                submission_reference=submission_reference,
                submitted_at=submitted_at,
                valid_until=valid_until,
                enclosed_artifacts=tuple(enclosed_artifacts),
                ce_marking_included=ce_attestation is not None,
                eu_declaration_included=eu_declaration is not None,
                db_registration_included=eu_db_payload is not None,
                regulatory_framework="EU AI Act (EU) 2024/1689",
                manifest_hash="",
                article_refs=tuple(sorted(article_refs_set)),
                provider_jurisdiction=pj,
            )

            # Compute manifest hash (post-init -- frozen dataclass trick)
            manifest_hash = manifest.compute_hash()
            manifest = SubmissionEnvelopeManifest(
                manifest_id=manifest.manifest_id,
                submission_type=manifest.submission_type,
                pack_id=manifest.pack_id,
                system_id=manifest.system_id,
                system_name=manifest.system_name,
                provider_name=manifest.provider_name,
                provider_country=manifest.provider_country,
                notified_body_id=manifest.notified_body_id,
                submission_reference=manifest.submission_reference,
                submitted_at=manifest.submitted_at,
                valid_until=manifest.valid_until,
                enclosed_artifacts=manifest.enclosed_artifacts,
                ce_marking_included=manifest.ce_marking_included,
                eu_declaration_included=manifest.eu_declaration_included,
                db_registration_included=manifest.db_registration_included,
                regulatory_framework=manifest.regulatory_framework,
                manifest_hash=manifest_hash,
                article_refs=manifest.article_refs,
                provider_jurisdiction=manifest.provider_jurisdiction,
            )

            # --- Build conformity pack summary ---
            pack_summary: dict = {
                "pack_id": pack.pack_id,
                "system_id": pack.system_id,
                "provider_name": pack.provider_name,
                "pack_complete": pack.pack_complete,
                "generated_at": pack.generated_at,
                "valid_until": pack.valid_until,
                "regulatory_framework": pack.regulatory_framework,
                "section_count": len(pack.sections),
                "sections": [
                    {
                        "section": s.section.value,
                        "status": s.status,
                        "article_ref": s.article_ref,
                    }
                    for s in pack.sections
                ],
            }

            # --- Build article_refs ---
            envelope_article_refs = tuple(sorted(article_refs_set))

            # --- Build envelope ---
            envelope = NotifiedBodySubmissionEnvelope(
                envelope_id=envelope_id,
                submission_type=submission_type,
                pack_id=pack.pack_id,
                system_id=system_id or pack.system_id,
                system_name=system_name,
                provider_name=pack.provider_name,
                provider_country=final_provider_country,
                notified_body_id=notified_body_id,
                submission_reference=submission_reference,
                manifest=manifest,
                ce_attestation=ce_attestation,
                eu_declaration=eu_declaration,
                eu_db_payload=eu_db_payload,
                conformity_pack_summary=pack_summary,
                submitted_at=submitted_at,
                valid_until=valid_until,
                regulatory_framework="EU AI Act (EU) 2024/1689",
                envelope_hash="",
                article_refs=envelope_article_refs,
                provider_jurisdiction=pj,
            )

            # Compute envelope hash
            envelope_hash = envelope.compute_hash()
            envelope = NotifiedBodySubmissionEnvelope(
                envelope_id=envelope.envelope_id,
                submission_type=envelope.submission_type,
                pack_id=envelope.pack_id,
                system_id=envelope.system_id,
                system_name=envelope.system_name,
                provider_name=envelope.provider_name,
                provider_country=envelope.provider_country,
                notified_body_id=envelope.notified_body_id,
                submission_reference=envelope.submission_reference,
                manifest=envelope.manifest,
                ce_attestation=envelope.ce_attestation,
                eu_declaration=envelope.eu_declaration,
                eu_db_payload=envelope.eu_db_payload,
                conformity_pack_summary=envelope.conformity_pack_summary,
                submitted_at=envelope.submitted_at,
                valid_until=envelope.valid_until,
                regulatory_framework=envelope.regulatory_framework,
                envelope_hash=envelope_hash,
                article_refs=envelope.article_refs,
                provider_jurisdiction=envelope.provider_jurisdiction,
            )

            # --- Store ---
            self._envelopes[envelope_id] = envelope

            return envelope

    def export_envelope(
        self,
        envelope_id: str,
        format: ExportFormat = ExportFormat.ZIP_BUNDLE,
        exported_by: str = "system",
    ) -> SubmissionEnvelopeExportResult:
        """
        Export a submission envelope to file.

        Args:
            envelope_id: Envelope to export.
            format:      Export format (JSON or ZIP_BUNDLE).
            exported_by: Actor/system performing the export.

        Returns:
            SubmissionEnvelopeExportResult with file location and integrity hash.

        Raises:
            SubmissionEnvelopeError: If envelope not found.
            EnvelopeExportError: If export fails.
        """
        with self._lock:
            if envelope_id not in self._envelopes:
                raise SubmissionEnvelopeError(
                    f"Envelope '{envelope_id}' not found"
                )
            envelope = self._envelopes[envelope_id]

        export_id = f"env-exp-{uuid.uuid4().hex[:12]}"
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

        try:
            if format == ExportFormat.JSON:
                file_path = self._export_json(envelope, timestamp)
            elif format == ExportFormat.ZIP_BUNDLE:
                file_path = self._export_zip(envelope, timestamp)
            else:
                raise EnvelopeExportError(
                    f"Unsupported export format: {format.value}. "
                    f"Supported: {ExportFormat.JSON.value}, {ExportFormat.ZIP_BUNDLE.value}"
                )
        except EnvelopeExportError:
            raise
        except Exception as e:
            raise EnvelopeExportError(f"Envelope export failed: {e}") from e

        # Compute file hash and size
        file_hash = self._compute_file_hash(file_path)
        file_size = Path(file_path).stat().st_size
        exported_at = datetime.now(timezone.utc).isoformat()

        result = SubmissionEnvelopeExportResult(
            export_id=export_id,
            envelope_id=envelope_id,
            format=format,
            file_path=file_path,
            file_hash=file_hash,
            file_size_bytes=file_size,
            exported_at=exported_at,
            exported_by=exported_by,
        )

        with self._lock:
            self._exports[export_id] = result

        return result

    def get_envelope(self, envelope_id: str) -> NotifiedBodySubmissionEnvelope:
        """
        Retrieve envelope by ID.

        Raises SubmissionEnvelopeError if not found.
        """
        with self._lock:
            if envelope_id not in self._envelopes:
                raise SubmissionEnvelopeError(
                    f"Envelope '{envelope_id}' not found"
                )
            return self._envelopes[envelope_id]

    def list_envelopes(
        self,
        pack_id: Optional[str] = None,
        submission_type: Optional[NotifiedBodySubmissionType] = None,
    ) -> List[NotifiedBodySubmissionEnvelope]:
        """
        List envelopes, optionally filtered.

        Args:
            pack_id:          Filter by Art 16-29 pack ID.
            submission_type:  Filter by submission type.

        Returns:
            List of matching envelopes.
        """
        with self._lock:
            envelopes = list(self._envelopes.values())

        if pack_id is not None:
            envelopes = [e for e in envelopes if e.pack_id == pack_id]

        if submission_type is not None:
            envelopes = [e for e in envelopes if e.submission_type == submission_type]

        return sorted(envelopes, key=lambda e: e.submitted_at, reverse=True)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _export_json(
        self,
        envelope: NotifiedBodySubmissionEnvelope,
        timestamp: str,
    ) -> str:
        """Export envelope to JSON format."""
        base_name = f"nb_submission_{envelope.system_id}_{timestamp}"
        file_path = str(self._output_dir / f"{base_name}.json")

        export_data = envelope.to_dict()

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(export_data, f, indent=2, ensure_ascii=False)

        return file_path

    def _export_zip(
        self,
        envelope: NotifiedBodySubmissionEnvelope,
        timestamp: str,
    ) -> str:
        """
        Export envelope to ZIP bundle format.

        The bundle contains:
            submission_manifest.json   -- The manifest cover document
            eu_declaration_of_conformity.json -- EU declaration (if present)
            ce_marking_attestation.json       -- CE attestation (if present)
            eu_database_registration_payload.json -- DB payload (if present)
            conformity_pack_summary.json       -- Pack summary
            envelope_metadata.json              -- Envelope metadata
        """
        base_name = f"nb_submission_{envelope.system_id}_{timestamp}"
        file_path = str(self._output_dir / f"{base_name}.zip")

        with zipfile.ZipFile(file_path, "w", zipfile.ZIP_DEFLATED) as zf:
            # submission_manifest.json
            zf.writestr(
                "submission_manifest.json",
                json.dumps(envelope.manifest.to_dict(), indent=2, ensure_ascii=False),
            )

            # eu_declaration_of_conformity.json
            if envelope.eu_declaration is not None:
                zf.writestr(
                    "eu_declaration_of_conformity.json",
                    json.dumps(
                        envelope.eu_declaration.to_dict(), indent=2, ensure_ascii=False
                    ),
                )

            # ce_marking_attestation.json
            if envelope.ce_attestation is not None:
                zf.writestr(
                    "ce_marking_attestation.json",
                    json.dumps(
                        envelope.ce_attestation.to_dict(), indent=2, ensure_ascii=False
                    ),
                )

            # eu_database_registration_payload.json
            if envelope.eu_db_payload is not None:
                zf.writestr(
                    "eu_database_registration_payload.json",
                    json.dumps(
                        envelope.eu_db_payload.to_dict(), indent=2, ensure_ascii=False
                    ),
                )

            # conformity_pack_summary.json
            zf.writestr(
                "conformity_pack_summary.json",
                json.dumps(envelope.conformity_pack_summary, indent=2, ensure_ascii=False),
            )

            # envelope_metadata.json
            metadata = {
                "envelope_id": envelope.envelope_id,
                "submission_type": envelope.submission_type.value,
                "pack_id": envelope.pack_id,
                "system_id": envelope.system_id,
                "system_name": envelope.system_name,
                "provider_name": envelope.provider_name,
                "provider_country": envelope.provider_country,
                "notified_body_id": envelope.notified_body_id,
                "submission_reference": envelope.submission_reference,
                "submitted_at": envelope.submitted_at,
                "valid_until": envelope.valid_until,
                "regulatory_framework": envelope.regulatory_framework,
                "envelope_hash": envelope.envelope_hash,
                "article_refs": list(envelope.article_refs),
            }
            if envelope.provider_jurisdiction is not None:
                metadata["provider_jurisdiction"] = (
                    envelope.provider_jurisdiction.to_dict()
                )
            zf.writestr(
                "envelope_metadata.json",
                json.dumps(metadata, indent=2, ensure_ascii=False),
            )

        return file_path

    def _compute_file_hash(self, file_path: str) -> str:
        """Compute SHA256 hex of a file."""
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        return sha256.hexdigest()


# ---------------------------------------------------------------------------
# Module version
# ---------------------------------------------------------------------------

SUBMISSION_ENVELOPE_VERSION = "1.0"
