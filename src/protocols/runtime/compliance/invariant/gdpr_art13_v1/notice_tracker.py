"""
Privacy Notice Delivery Tracker — WQ-UNI-400.

Append-only log of privacy notice delivery events.
Provides stop-condition verification for notice_served and acknowledgment gates.

Event types:
  notice_served:    Data intake event classified as Art 13 or Art 14
  notice_acknowledged: Subject interaction recorded (acknowledgment_event=True)
  notice_withdrawn:  Consent withdrawal event (annotation in separate table)

Regulatory basis:
  - GDPR Art 13(1): information must be provided at the time of collection
  - GDPR Art 14(1): information must be provided within a reasonable period
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.schema import (
    NoticeDeliveryRecord,
    new_uuid,
    now_iso,
)


# ---------------------------------------------------------------------------
# NoticeTracker
# ---------------------------------------------------------------------------

class NoticeTracker:
    """
    Append-only log for privacy notice delivery records.

    Provides lookup and verification methods for enforcement gate stop conditions.

    Usage:
        tracker = NoticeTracker()
        tracker.record_notice_served(subject_id="sub-001", notice_version_id="v1.0", ...)
        record = tracker.get_record(subject_id="sub-001", notice_version_id="v1.0")
    """

    def __init__(self) -> None:
        self._records: list[NoticeDeliveryRecord] = []

    def record_notice_served(
        self,
        subject_id: str,
        notice_version_id: str,
        delivery_format: str,
        art_scope: str,
        source_attribution: str | None = None,
        *,
        record_id_fn=None,
        now_fn=None,
    ) -> NoticeDeliveryRecord:
        """
        Record a new notice_served event.

        Parameters
        ----------
        subject_id:
            Pseudonymized subject identifier.
        notice_version_id:
            Version of notice being served.
        delivery_format:
            "short_form" | "full_policy" | "both"
        art_scope:
            "art_13" | "art_14"
        source_attribution:
            Required for Art 14. Third-party source description.
        record_id_fn:
            Override for testing.
        now_fn:
            Override for testing.

        Returns
        -------
        NoticeDeliveryRecord
            The newly created immutable record.
        """
        _new_id = record_id_fn if record_id_fn is not None else new_uuid
        _now = now_fn if now_fn is not None else now_iso

        record = NoticeDeliveryRecord(
            record_id=_new_id(),
            subject_id=subject_id,
            notice_version_id=notice_version_id,
            delivery_timestamp=_now(),
            delivery_format=delivery_format,
            acknowledgment_event=False,
            acknowledgment_timestamp=None,
            art_scope=art_scope,
            source_attribution=source_attribution,
        )
        self._records.append(record)
        return record

    def record_notice_acknowledged(
        self,
        subject_id: str,
        notice_version_id: str,
        *,
        record_id_fn=None,
        now_fn=None,
    ) -> NoticeDeliveryRecord:
        """
        Record a notice_acknowledged event.

        Creates a new immutable record with acknowledgment_event=True.
        Original record remains unmodified (append-only).

        Parameters
        ----------
        subject_id:
            Pseudonymized subject identifier.
        notice_version_id:
            Version of notice being served.

        Returns
        -------
        NoticeDeliveryRecord
            The new acknowledgment record.

        Raises
        ------
        LookupError
            If no notice_served record exists for the given subject_id + notice_version_id.
        """
        _new_id = record_id_fn if record_id_fn is not None else new_uuid
        _now = now_fn if now_fn is not None else now_iso

        # Find the original notice_served record
        original = self._find_notice_served(subject_id, notice_version_id)
        if original is None:
            raise LookupError(
                f"No notice_served record found for subject_id={subject_id!r}, "
                f"notice_version_id={notice_version_id!r}"
            )

        # Create new acknowledgment record (append-only)
        ack_record = NoticeDeliveryRecord(
            record_id=_new_id(),
            subject_id=original.subject_id,
            notice_version_id=original.notice_version_id,
            delivery_timestamp=original.delivery_timestamp,
            delivery_format=original.delivery_format,
            acknowledgment_event=True,
            acknowledgment_timestamp=_now(),
            art_scope=original.art_scope,
            source_attribution=original.source_attribution,
        )
        self._records.append(ack_record)
        return ack_record

    def get_latest_record(
        self,
        subject_id: str,
        notice_version_id: str | None = None,
    ) -> NoticeDeliveryRecord | None:
        """
        Get the latest record for a subject and optional notice version.

        Parameters
        ----------
        subject_id:
            Pseudonymized subject identifier.
        notice_version_id:
            Optional notice version to filter on.

        Returns
        -------
        NoticeDeliveryRecord | None
            The most recent record, or None if not found.
        """
        candidates = [
            r for r in self._records
            if r.subject_id == subject_id
            and (notice_version_id is None or r.notice_version_id == notice_version_id)
        ]
        if not candidates:
            return None
        # Return the most recently created (last in list)
        return candidates[-1]

    def get_acknowledged_record(
        self,
        subject_id: str,
        notice_version_id: str,
    ) -> NoticeDeliveryRecord | None:
        """
        Get the acknowledgment record for a subject and notice version.

        Parameters
        ----------
        subject_id:
            Pseudonymized subject identifier.
        notice_version_id:
            Version of notice.

        Returns
        -------
        NoticeDeliveryRecord | None
            The acknowledgment record if it exists, otherwise None.
        """
        for record in reversed(self._records):
            if (record.subject_id == subject_id
                    and record.notice_version_id == notice_version_id
                    and record.acknowledgment_event):
                return record
        return None

    def has_notice_served(
        self,
        subject_id: str,
        notice_version_id: str,
        art_scope: str,
    ) -> bool:
        """
        Check if a notice_served record exists (stop condition check).

        Parameters
        ----------
        subject_id:
            Pseudonymized subject identifier.
        notice_version_id:
            Version of notice.
        art_scope:
            "art_13" | "art_14"

        Returns
        -------
        bool
            True if a record exists with matching subject_id, notice_version_id, art_scope.
        """
        for record in self._records:
            if (record.subject_id == subject_id
                    and record.notice_version_id == notice_version_id
                    and record.art_scope == art_scope
                    and not record.acknowledgment_event):
                return True
        return False

    def has_acknowledged_notice(
        self,
        subject_id: str,
        notice_version_id: str,
    ) -> bool:
        """
        Check if an acknowledged notice exists for the subject and version.

        Parameters
        ----------
        subject_id:
            Pseudonymized subject identifier.
        notice_version_id:
            Version of notice.

        Returns
        -------
        bool
            True if an acknowledgment record exists.
        """
        return self.get_acknowledged_record(subject_id, notice_version_id) is not None

    def get_all_records(self) -> list[NoticeDeliveryRecord]:
        """Return a copy of all records (append-only log)."""
        return list(self._records)

    def _find_notice_served(
        self,
        subject_id: str,
        notice_version_id: str,
    ) -> NoticeDeliveryRecord | None:
        """Find the original notice_served record (not acknowledged)."""
        for record in self._records:
            if (record.subject_id == subject_id
                    and record.notice_version_id == notice_version_id
                    and not record.acknowledgment_event):
                return record
        return None
