"""
Consent Record — WQ-UNI-400.

Immutable consent log with annotation support for withdrawals and corrections.
Provides Art 20 portability via JSON serialization.

ConsentRecord is append-only. No field of an existing record may be mutated.
Annotations are separate records referencing the original by consent_id.

Regulatory basis:
  - GDPR Art 6(1)(a): consent as lawful basis
  - GDPR Art 20: right to data portability
  - GDPR Art 7: conditions for consent
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Optional

from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.schema import (
    ConsentRecord,
    ConsentRecordAnnotation,
    new_uuid,
    now_iso,
)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class ConsentRecordError(Exception):
    """Raised when consent record operations fail."""
    pass


# ---------------------------------------------------------------------------
# ConsentRecordManager
# ---------------------------------------------------------------------------

class ConsentRecordManager:
    """
    Append-only consent record manager with annotation support.

    Provides:
      - Immutable consent record creation
      - Annotation for withdrawals and corrections
      - Art 20 portability via JSON serialization
      - Audit trail for all consent events

    Usage:
        manager = ConsentRecordManager()
        record = manager.create_consent(subject_id="sub-001", art_scope="art_13", ...)
        manager.annotate_withdrawal(consent_id=record.consent_id, reason="subject requested")
        json_export = manager.export_subject_records(subject_id="sub-001")
    """

    def __init__(self) -> None:
        self._records: list[ConsentRecord] = []
        self._annotations: list[ConsentRecordAnnotation] = []

    def create_consent(
        self,
        subject_id: str,
        art_scope: str,
        notice_version_id: str,
        acknowledgment_status: bool,
        processing_activity_id: str,
        lawful_basis: str,
        source_attribution: str | None = None,
        *,
        consent_id_fn=None,
        now_fn=None,
    ) -> ConsentRecord:
        """
        Create a new immutable consent record.

        Parameters
        ----------
        subject_id:
            Pseudonymized subject identifier.
        art_scope:
            "art_13" | "art_14"
        notice_version_id:
            Version of notice served.
        acknowledgment_status:
            Whether subject acknowledged the notice.
        processing_activity_id:
            Associated processing activity.
        lawful_basis:
            Art 6 lawful basis (e.g., "consent", "legitimate_interest").
        source_attribution:
            Required for Art 14. Description of third-party source.
        consent_id_fn:
            Override for testing.
        now_fn:
            Override for testing.

        Returns
        -------
        ConsentRecord
            The newly created immutable record.
        """
        _new_id = consent_id_fn if consent_id_fn is not None else new_uuid
        _now = now_fn if now_fn is not None else now_iso

        if art_scope == "art_14" and not source_attribution:
            raise ConsentRecordError(
                "Art 14 consent record requires source_attribution"
            )

        signable_content = self._build_signable_content(
            subject_id=subject_id,
            art_scope=art_scope,
            notice_version_id=notice_version_id,
            processing_activity_id=processing_activity_id,
            lawful_basis=lawful_basis,
            source_attribution=source_attribution,
            timestamp=_now(),
        )
        correlation_hash = hashlib.sha256(signable_content.encode("utf-8")).hexdigest()

        record = ConsentRecord(
            consent_id=_new_id(),
            subject_id=subject_id,
            timestamp=_now(),
            art_scope=art_scope,
            notice_version_id=notice_version_id,
            acknowledgment_status=acknowledgment_status,
            processing_activity_id=processing_activity_id,
            lawful_basis=lawful_basis,
            source_attribution=source_attribution,
            correlation_hash=correlation_hash,
        )
        self._records.append(record)
        return record

    def annotate_withdrawal(
        self,
        consent_id: str,
        reason: str,
        annotated_by: str = "system",
        *,
        annotation_id_fn=None,
        now_fn=None,
    ) -> ConsentRecordAnnotation:
        """
        Annotate a consent record with a withdrawal.

        Original record is never modified (append-only).

        Parameters
        ----------
        consent_id:
            The consent record to withdraw.
        reason:
            Reason for withdrawal.
        annotated_by:
            System or human actor performing the withdrawal.
        annotation_id_fn:
            Override for testing.
        now_fn:
            Override for testing.

        Returns
        -------
        ConsentRecordAnnotation

        Raises
        ------
        ConsentRecordError
            If consent_id is not found.
        """
        _new_id = annotation_id_fn if annotation_id_fn is not None else new_uuid
        _now = now_fn if now_fn is not None else now_iso

        # Verify consent record exists
        if not self._consent_exists(consent_id):
            raise ConsentRecordError(f"Consent record {consent_id!r} not found")

        annotation = ConsentRecordAnnotation(
            annotation_id=_new_id(),
            consent_id=consent_id,
            annotated_at=_now(),
            annotated_by=annotated_by,
            reason=reason,
            annotation_type="withdrawal",
        )
        self._annotations.append(annotation)
        return annotation

    def annotate_correction(
        self,
        consent_id: str,
        reason: str,
        annotated_by: str = "system",
        *,
        annotation_id_fn=None,
        now_fn=None,
    ) -> ConsentRecordAnnotation:
        """
        Annotate a consent record with a correction.

        Parameters
        ----------
        consent_id:
            The consent record to correct.
        reason:
            Reason for correction.
        annotated_by:
            System or human actor performing the correction.

        Returns
        -------
        ConsentRecordAnnotation
        """
        _new_id = annotation_id_fn if annotation_id_fn is not None else new_uuid
        _now = now_fn if now_fn is not None else now_iso

        if not self._consent_exists(consent_id):
            raise ConsentRecordError(f"Consent record {consent_id!r} not found")

        annotation = ConsentRecordAnnotation(
            annotation_id=_new_id(),
            consent_id=consent_id,
            annotated_at=_now(),
            annotated_by=annotated_by,
            reason=reason,
            annotation_type="correction",
        )
        self._annotations.append(annotation)
        return annotation

    def annotate_audit_review(
        self,
        consent_id: str,
        reason: str,
        annotated_by: str = "auditor",
        *,
        annotation_id_fn=None,
        now_fn=None,
    ) -> ConsentRecordAnnotation:
        """Annotate with audit review."""
        _new_id = annotation_id_fn if annotation_id_fn is not None else new_uuid
        _now = now_fn if now_fn is not None else now_iso

        if not self._consent_exists(consent_id):
            raise ConsentRecordError(f"Consent record {consent_id!r} not found")

        annotation = ConsentRecordAnnotation(
            annotation_id=_new_id(),
            consent_id=consent_id,
            annotated_at=_now(),
            annotated_by=annotated_by,
            reason=reason,
            annotation_type="audit_review",
        )
        self._annotations.append(annotation)
        return annotation

    def annotate_supervisor_access(
        self,
        consent_id: str,
        reason: str,
        annotated_by: str = "supervisor",
        *,
        annotation_id_fn=None,
        now_fn=None,
    ) -> ConsentRecordAnnotation:
        """Annotate with supervisory authority access event."""
        _new_id = annotation_id_fn if annotation_id_fn is not None else new_uuid
        _now = now_fn if now_fn is not None else now_iso

        if not self._consent_exists(consent_id):
            raise ConsentRecordError(f"Consent record {consent_id!r} not found")

        annotation = ConsentRecordAnnotation(
            annotation_id=_new_id(),
            consent_id=consent_id,
            annotated_at=_now(),
            annotated_by=annotated_by,
            reason=reason,
            annotation_type="supervisor_access",
        )
        self._annotations.append(annotation)
        return annotation

    def get_record(self, consent_id: str) -> ConsentRecord | None:
        """Get a consent record by ID."""
        for record in self._records:
            if record.consent_id == consent_id:
                return record
        return None

    def get_annotations(self, consent_id: str) -> list[ConsentRecordAnnotation]:
        """Get all annotations for a consent record."""
        return [a for a in self._annotations if a.consent_id == consent_id]

    def get_subject_records(self, subject_id: str) -> list[ConsentRecord]:
        """Get all consent records for a subject."""
        return [r for r in self._records if r.subject_id == subject_id]

    def has_withdrawal(self, consent_id: str) -> bool:
        """Check if a consent record has a withdrawal annotation."""
        for annotation in self._annotations:
            if annotation.consent_id == consent_id and annotation.annotation_type == "withdrawal":
                return True
        return False

    def export_subject_records(self, subject_id: str) -> str:
        """
        Export all consent records for a subject as JSON.

        Satisfies Art 20 portability requirement: structured, machine-readable
        format containing all processing activity linked to the subject.

        Parameters
        ----------
        subject_id:
            The subject identifier.

        Returns
        -------
        str
            JSON string of all records and annotations for the subject.
        """
        records = self.get_subject_records(subject_id)
        export_data = {
            "subject_id": subject_id,
            "consent_records": [r.to_dict() for r in records],
            "annotations": [
                a.to_dict()
                for r in records
                for a in self.get_annotations(r.consent_id)
            ],
        }
        return json.dumps(export_data, indent=2, default=str)

    def get_all_records(self) -> list[ConsentRecord]:
        """Return a copy of all consent records."""
        return list(self._records)

    def get_all_annotations(self) -> list[ConsentRecordAnnotation]:
        """Return a copy of all annotations."""
        return list(self._annotations)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _consent_exists(self, consent_id: str) -> bool:
        """Check if a consent record exists."""
        return any(r.consent_id == consent_id for r in self._records)

    @staticmethod
    def _build_signable_content(
        subject_id: str,
        art_scope: str,
        notice_version_id: str,
        processing_activity_id: str,
        lawful_basis: str,
        source_attribution: str | None,
        timestamp: str,
    ) -> str:
        """Build the signable content string for correlation hash."""
        parts = [
            subject_id,
            art_scope,
            notice_version_id,
            processing_activity_id,
            lawful_basis,
            source_attribution or "",
            timestamp,
        ]
        return "|".join(parts)
