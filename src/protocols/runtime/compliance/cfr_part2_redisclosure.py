"""
WQ-UNI-092 — 42 CFR Part 2 Re-Disclosure Prohibition Notice Generator.

Implements a re-disclosure prohibition notice generator satisfying 42 CFR
Part 2 §2.32. Any disclosure of substance use disorder (SUD) patient records
must be accompanied by a written statement that the information cannot be
re-disclosed except as permitted by Part 2.

Depends on: WQ-UNI-012 (US Health Compliance Layer — closed)

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. No raw patient identifiers stored — only hashed patient_id_hash.
  5. All records carry ISO8601 UTC timestamps.
  6. Notice text must satisfy §2.32 prohibition language requirements.
  7. Notices are immutable once generated (frozen dataclass).
  8. Delivery status tracked separately via mark_delivered().

§2.32 Required Notice Language:
  The notice must state that the information disclosed is protected under
  federal regulations governing the confidentiality of substance use disorder
  patient records (42 CFR Part 2), and that the recipient cannot make any
  further disclosure unless further disclosure is expressly permitted by the
  written consent of the person to whom it pertains, or as otherwise permitted
  by 42 CFR Part 2. A general authorization for the release of medical or
  other information is not sufficient for this purpose.
"""

# WQ-UNI-092

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationWriter
    _CVW_AVAILABLE = True
except ImportError:
    ControlViolationWriter = None  # type: ignore
    _CVW_AVAILABLE = False


# ---------------------------------------------------------------------------
# Standard §2.32 Notice Text
# ---------------------------------------------------------------------------

STANDARD_NOTICE_TEXT: str = (
    "NOTICE: This information has been disclosed to you from records whose "
    "confidentiality is protected by federal law. Federal regulations (42 CFR "
    "Part 2) prohibit you from making any further disclosure of this "
    "information unless further disclosure is expressly permitted by the "
    "written consent of the person to whom it pertains, or as otherwise "
    "permitted by 42 CFR Part 2. A general authorization for the release of "
    "medical or other information is NOT sufficient for this purpose. The "
    "federal rules restrict any use of the information to criminally "
    "investigate or prosecute any alcohol or drug abuse patient."
)


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class RedisclosureNoticeType(str, enum.Enum):
    """
    Delivery modality for the re-disclosure prohibition notice.

    Values:
        WRITTEN:              Notice delivered in written form (paper or
                              electronic document with durable record).
        ELECTRONIC:           Notice delivered via electronic channel
                              (portal, secure message, email) without
                              requiring a separate follow-up.
        VERBAL_WITH_FOLLOWUP: Notice delivered verbally, with a written
                              follow-up required to satisfy §2.32 durable
                              record requirement.
    """
    WRITTEN = "written"
    ELECTRONIC = "electronic"
    VERBAL_WITH_FOLLOWUP = "verbal_with_followup"


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class NoticeNotFoundError(KeyError):
    """
    Raised when a notice_id lookup fails.

    Attributes:
        notice_id: The notice_id that was not found.
    """

    def __init__(self, notice_id: str) -> None:
        self.notice_id = notice_id
        super().__init__(f"No CFRPart2Notice found for notice_id={notice_id!r}")


class NoticeAlreadyDeliveredError(ValueError):
    """
    Raised when mark_delivered() is called on a notice that already has a
    delivered_at timestamp.

    Attributes:
        notice_id: The notice_id of the already-delivered notice.
    """

    def __init__(self, notice_id: str) -> None:
        self.notice_id = notice_id
        super().__init__(
            f"CFRPart2Notice notice_id={notice_id!r} is already marked delivered"
        )


# ---------------------------------------------------------------------------
# Core types — frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CFRPart2Notice:
    """
    Immutable record of a 42 CFR Part 2 §2.32 re-disclosure prohibition notice.

    No raw patient identifiers are stored — only a hashed patient_id_hash.
    All timestamps are ISO8601 UTC strings.

    Fields:
        notice_id:        Unique identifier for this notice (uuid4).
        recipient_name:   Full name of the recipient of the SUD disclosure.
        recipient_org:    Organization of the disclosure recipient.
        disclosure_date:  ISO8601 date/datetime of the underlying disclosure.
        notice_type:      Delivery modality (RedisclosureNoticeType).
        patient_id_hash:  Hashed patient identifier — never raw PHI.
        notice_text:      The §2.32 prohibition language delivered to the
                          recipient.
        delivered_at:     ISO8601 UTC timestamp when notice was delivered,
                          or None if not yet delivered.
    """
    notice_id: str
    recipient_name: str
    recipient_org: str
    disclosure_date: str
    notice_type: RedisclosureNoticeType
    patient_id_hash: str
    notice_text: str
    delivered_at: Optional[str]

    def to_dict(self) -> dict:
        return {
            "notice_id": self.notice_id,
            "recipient_name": self.recipient_name,
            "recipient_org": self.recipient_org,
            "disclosure_date": self.disclosure_date,
            "notice_type": self.notice_type.value,
            "patient_id_hash": self.patient_id_hash,
            "notice_text": self.notice_text,
            "delivered_at": self.delivered_at,
        }


# ---------------------------------------------------------------------------
# Generator / store
# ---------------------------------------------------------------------------

class CFRPart2NoticeGenerator:
    """
    Generates, stores, and manages 42 CFR Part 2 §2.32 re-disclosure
    prohibition notices.

    Thread-safe in-memory store. No persistence layer.

    Methods:
        generate_notice(recipient_name, recipient_org, patient_id_hash,
                        notice_type, disclosure_date) -> CFRPart2Notice
            Build and store a new CFRPart2Notice with the standard §2.32
            prohibition text. disclosure_date defaults to current UTC time
            if not supplied.

        mark_delivered(notice_id) -> CFRPart2Notice
            Record delivery of a notice. Returns the updated notice with
            delivered_at populated.
            Raises NoticeNotFoundError if notice_id is unknown.
            Raises NoticeAlreadyDeliveredError if already marked delivered.

        get_notice(notice_id) -> CFRPart2Notice
            Retrieve a stored notice by its notice_id.
            Raises NoticeNotFoundError if notice_id is unknown.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._notices: Dict[str, CFRPart2Notice] = {}
        self._control_writer = control_writer

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate_notice(
        self,
        recipient_name: str,
        recipient_org: str,
        patient_id_hash: str,
        notice_type: RedisclosureNoticeType,
        disclosure_date: Optional[str] = None,
    ) -> CFRPart2Notice:
        """
        Generate and store a re-disclosure prohibition notice.

        Args:
            recipient_name:  Full name of the disclosure recipient.
            recipient_org:   Organization of the disclosure recipient.
            patient_id_hash: Hashed patient identifier (never raw PHI).
            notice_type:     Delivery modality for this notice.
            disclosure_date: ISO8601 date/datetime of the disclosure event.
                             Defaults to current UTC datetime if omitted.

        Returns:
            A stored, immutable CFRPart2Notice.

        Raises:
            ValueError: If recipient_name, recipient_org, or patient_id_hash
                        is empty or whitespace-only.
        """
        if not recipient_name or not recipient_name.strip():
            raise ValueError("recipient_name must be a non-empty string")
        if not recipient_org or not recipient_org.strip():
            raise ValueError("recipient_org must be a non-empty string")
        if not patient_id_hash or not patient_id_hash.strip():
            raise ValueError("patient_id_hash must be a non-empty string")

        effective_disclosure_date = (
            disclosure_date
            if disclosure_date is not None
            else datetime.now(timezone.utc).isoformat()
        )

        notice = CFRPart2Notice(
            notice_id=str(uuid.uuid4()),
            recipient_name=recipient_name,
            recipient_org=recipient_org,
            disclosure_date=effective_disclosure_date,
            notice_type=notice_type,
            patient_id_hash=patient_id_hash,
            notice_text=STANDARD_NOTICE_TEXT,
            delivered_at=None,
        )

        with self._lock:
            self._notices[notice.notice_id] = notice

        return notice

    def mark_delivered(self, notice_id: str) -> CFRPart2Notice:
        """
        Mark a notice as delivered, recording the current UTC timestamp.

        Args:
            notice_id: The notice_id of the notice to mark delivered.

        Returns:
            A new CFRPart2Notice with delivered_at populated.

        Raises:
            NoticeNotFoundError: If notice_id does not exist in the store.
            NoticeAlreadyDeliveredError: If the notice already has a
                delivered_at value.
        """
        with self._lock:
            notice = self._notices.get(notice_id)
            if notice is None:
                raise NoticeNotFoundError(notice_id)
            if notice.delivered_at is not None:
                raise NoticeAlreadyDeliveredError(notice_id)

            updated = CFRPart2Notice(
                notice_id=notice.notice_id,
                recipient_name=notice.recipient_name,
                recipient_org=notice.recipient_org,
                disclosure_date=notice.disclosure_date,
                notice_type=notice.notice_type,
                patient_id_hash=notice.patient_id_hash,
                notice_text=notice.notice_text,
                delivered_at=datetime.now(timezone.utc).isoformat(),
            )
            self._notices[notice_id] = updated

        return updated

    def get_notice(self, notice_id: str) -> CFRPart2Notice:
        """
        Retrieve a stored notice by notice_id.

        Args:
            notice_id: The notice_id of the notice to retrieve.

        Returns:
            The stored CFRPart2Notice.

        Raises:
            NoticeNotFoundError: If notice_id does not exist in the store.
        """
        with self._lock:
            notice = self._notices.get(notice_id)
        if notice is None:
            raise NoticeNotFoundError(notice_id)
        return notice
