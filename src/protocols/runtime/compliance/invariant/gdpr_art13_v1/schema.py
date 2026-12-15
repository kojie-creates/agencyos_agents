"""
GDPR Art 13-14 Schema — WQ-UNI-400.

Defines frozen dataclasses for all record types in the Art 13-14 transparency engine:
  - NoticeDeliveryRecord: immutable privacy notice delivery log entry
  - Layer1Notice: short-form notice (Art 13(1) / Art 14(1) minimum content)
  - Layer2Notice: full policy reference/link
  - LayeredNotice: composite of layer1 + layer2
  - ArtScopeResult: scope classifier output
  - TransparencyLabel: machine + human readable label composite
  - MachineReadableLabel: PRISM-parseable JSON-compatible label
  - HumanReadableLabel: natural language summary
  - ConsentRecord: immutable consent log entry
  - ConsentRecordAnnotation: immutable annotation for withdrawals/corrections
  - EnforcementResult: gate evaluation output
  - IntakeEvent: data collection event input

Regulatory basis:
  - GDPR Art 13(1)(a)-(f) — information to be provided when collecting from subject
  - GDPR Art 14(1)(a)-(f) — information to be provided when data not from subject
  - GDPR Art 20 — right to data portability
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


# ---------------------------------------------------------------------------
# Notice Delivery Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class NoticeDeliveryRecord:
    """
    Immutable record of a privacy notice being served to a data subject.

    Attributes:
        record_id: UUID v4 — immutable identifier
        subject_id: Pseudonymized subject identifier
        notice_version_id: Version of notice served
        delivery_timestamp: ISO 8601 UTC
        delivery_format: "short_form" | "full_policy" | "both"
        acknowledgment_event: True if subject acknowledged
        acknowledgment_timestamp: ISO 8601 UTC or None
        art_scope: "art_13" | "art_14"
        source_attribution: Required for Art 14 — third-party source description

    Immutability: frozen dataclass — no field may be mutated after construction.
    For withdrawals/acknowledgments, a new record is appended to the log.
    """
    record_id: str
    subject_id: str
    notice_version_id: str
    delivery_timestamp: str
    delivery_format: str  # "short_form" | "full_policy" | "both"
    acknowledgment_event: bool
    acknowledgment_timestamp: Optional[str]
    art_scope: str  # "art_13" | "art_14"
    source_attribution: Optional[str] = None

    def __post_init__(self) -> None:
        if self.art_scope == "art_14" and not self.source_attribution:
            raise ValueError("Art 14 record requires source_attribution")
        if self.delivery_format not in ("short_form", "full_policy", "both"):
            raise ValueError(
                f"delivery_format must be one of 'short_form', 'full_policy', 'both'; "
                f"got {self.delivery_format!r}"
            )

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "subject_id": self.subject_id,
            "notice_version_id": self.notice_version_id,
            "delivery_timestamp": self.delivery_timestamp,
            "delivery_format": self.delivery_format,
            "acknowledgment_event": self.acknowledgment_event,
            "acknowledgment_timestamp": self.acknowledgment_timestamp,
            "art_scope": self.art_scope,
            "source_attribution": self.source_attribution,
        }


# ---------------------------------------------------------------------------
# Layered Notice
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Layer1Notice:
    """
    Art 13(1)(a)-(f) / Art 14(1) minimum content — must not omit any element.

    Attributes:
        controller_identity: Art 13(1)(a) / Art 14(1)(a)
        controller_contact: Art 13(1)(a) / Art 14(1)(a)
        purpose_of_processing: Art 13(1)(c) / Art 14(1)(c)
        lawful_basis: Art 13(1)(c) / Art 14(1)(c)
        recipients_category: Art 13(1)(e) / Art 14(1)(e)
        retention_period_or_criteria: Art 13(1)(d) / Art 14(1)(d)
        data_subject_rights: Art 13(1)(b) / Art 14(1)(b) — all 8 rights enumerated
        right_to_withdraw_consent: Art 13(1)(b) / Art 14(1)(b)
        right_to_lodge_complaint: Art 13(1)(b) / Art 14(1)(b)
        third_country_transfer_intent: Art 13(1)(f) / Art 14(1)(f) — None if no transfer
        source_of_data: Art 14(1)(f) — required when art_scope == "art_14"
    """
    controller_identity: str
    controller_contact: str
    purpose_of_processing: str
    lawful_basis: str
    recipients_category: str
    retention_period_or_criteria: str
    data_subject_rights: str  # All 8 rights: access, rectification, erasure, restriction, portability, objection, automated decision-making, complaints
    right_to_withdraw_consent: str
    right_to_lodge_complaint: str
    third_country_transfer_intent: Optional[str] = None
    source_of_data: Optional[str] = None  # Required for Art 14

    def get_art_scope(self) -> str:
        """Return the implied art_scope based on whether source_of_data is set."""
        return "art_14" if self.source_of_data is not None else "art_13"

    def is_complete_for_art13(self) -> bool:
        """Check if all 7 Art 13(1) required elements are present and non-empty."""
        required = [
            self.controller_identity,
            self.controller_contact,
            self.purpose_of_processing,
            self.lawful_basis,
            self.recipients_category,
            self.retention_period_or_criteria,
            self.data_subject_rights,
            self.right_to_withdraw_consent,
            self.right_to_lodge_complaint,
        ]
        return all(_is_non_placeholder(v) for v in required)

    def is_complete_for_art14(self) -> bool:
        """Check if all 8 Art 14(1) required elements are present and non-empty."""
        if not self.is_complete_for_art13():
            return False
        if not self.source_of_data or not _is_non_placeholder(self.source_of_data):
            return False
        return True

    def is_complete(self, art_scope: str) -> bool:
        """Check completeness for the given art_scope."""
        if art_scope == "art_14":
            return self.is_complete_for_art14()
        return self.is_complete_for_art13()


@dataclass(frozen=True)
class Layer2Notice:
    """
    Full policy content or reference for Layer 2 of the layered notice.

    Attributes:
        full_policy_text: Full policy content or None if referenced by URL
        full_policy_url: URL to the full policy
        version_of_layer1_applied: Version of Layer 1 this Layer 2 accompanies
    """
    full_policy_text: Optional[str] = None
    full_policy_url: Optional[str] = None
    version_of_layer1_applied: str = ""


@dataclass(frozen=True)
class LayeredNotice:
    """
    Composite of Layer 1 (short form) and Layer 2 (full policy).

    Attributes:
        notice_id: Unique identifier
        version: Notice version
        art_scope: "art_13" | "art_14" | "both"
        layer1: Layer 1 short form — must be legally complete
        layer2: Layer 2 full policy reference or None
    """
    notice_id: str
    version: str
    art_scope: str
    layer1: Layer1Notice
    layer2: Optional[Layer2Notice] = None


# ---------------------------------------------------------------------------
# Art Scope Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ArtScopeResult:
    """
    Output of the Art 13 vs Art 14 scope classifier.

    Attributes:
        article: "art_13" | "art_14"
        source_required: True for Art 14
        source_attribution_default: Default label for common cases
        decision_hash: SHA-256 of inputs for audit trail
        classification_timestamp: ISO 8601 UTC
    """
    article: str  # "art_13" | "art_14"
    source_required: bool
    source_attribution_default: Optional[str]
    decision_hash: str
    classification_timestamp: str


# ---------------------------------------------------------------------------
# Transparency Label
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MachineReadableLabel:
    """
    PRISM-parseable JSON-compatible label.

    All fields use controlled vocabularies. No free-form text.

    Attributes:
        what_collected: Data categories
        why_purpose: Processing purpose
        why_lawful_basis: Lawful basis (Art 6 categories)
        retention: Retention period or criteria
        recipients: Recipient categories
        rights: Enumerated Art 15-22 rights
        complaint_how: Supervisory authority contact
        third_country_transfer: Third country transfer information or None
    """
    what_collected: list[str]
    why_purpose: str
    why_lawful_basis: str
    retention: str
    recipients: list[str]
    rights: list[str]
    complaint_how: str
    third_country_transfer: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "what_collected": self.what_collected,
            "why_purpose": self.why_purpose,
            "why_lawful_basis": self.why_lawful_basis,
            "retention": self.retention,
            "recipients": self.recipients,
            "rights": self.rights,
            "complaint_how": self.complaint_how,
            "third_country_transfer": self.third_country_transfer,
        }


@dataclass(frozen=True)
class HumanReadableLabel:
    """
    Natural language summary of transparency information.

    Attributes:
        what_collected: Natural language summary
        why_purpose: Processing purpose
        lawful_basis: Lawful basis
        retention: Retention period
        recipients: Recipient description
        rights: All 8 rights in plain language
        complaint_how: How to lodge complaint
        third_country_transfer: Third country transfer info or None
    """
    what_collected: str
    why_purpose: str
    lawful_basis: str
    retention: str
    recipients: str
    rights: str
    complaint_how: str
    third_country_transfer: Optional[str] = None


@dataclass(frozen=True)
class TransparencyLabel:
    """
    Composite transparency label (machine + human readable).

    Attributes:
        label_id: Unique identifier
        processing_activity_id: Associated processing activity
        machine_readable: PRISM-parseable label
        human_readable: Natural language label
        generated_at: ISO 8601 UTC
    """
    label_id: str
    processing_activity_id: str
    machine_readable: MachineReadableLabel
    human_readable: HumanReadableLabel
    generated_at: str


# ---------------------------------------------------------------------------
# Consent Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ConsentRecord:
    """
    Immutable consent log entry.

    Attributes:
        consent_id: UUID v4 — immutable
        subject_id: Pseudonymized
        timestamp: ISO 8601 UTC
        art_scope: "art_13" | "art_14"
        notice_version_id: Version of notice served
        acknowledgment_status: Whether subject acknowledged the notice
        processing_activity_id: Associated processing activity
        lawful_basis: Art 6(1)(a) or other declared basis
        source_attribution: Required for Art 14
        correlation_hash: SHA-256 for integrity verification

    Immutability: frozen dataclass. No field may be mutated after construction.
    For withdrawals/corrections, create a ConsentRecordAnnotation.
    """
    consent_id: str
    subject_id: str
    timestamp: str
    art_scope: str
    notice_version_id: str
    acknowledgment_status: bool
    processing_activity_id: str
    lawful_basis: str
    source_attribution: Optional[str] = None
    correlation_hash: str = ""

    def __post_init__(self) -> None:
        if self.art_scope == "art_14" and not self.source_attribution:
            raise ValueError("Art 14 consent record requires source_attribution")

    def to_dict(self) -> dict:
        return {
            "consent_id": self.consent_id,
            "subject_id": self.subject_id,
            "timestamp": self.timestamp,
            "art_scope": self.art_scope,
            "notice_version_id": self.notice_version_id,
            "acknowledgment_status": self.acknowledgment_status,
            "processing_activity_id": self.processing_activity_id,
            "lawful_basis": self.lawful_basis,
            "source_attribution": self.source_attribution,
            "correlation_hash": self.correlation_hash,
        }


@dataclass(frozen=True)
class ConsentRecordAnnotation:
    """
    Immutable annotation on a ConsentRecord.

    Original record is never modified.

    Attributes:
        annotation_id: UUID v4
        consent_id: References the consent record
        annotated_at: ISO 8601 UTC
        annotated_by: System or human actor
        reason: Why the annotation was added
        annotation_type: "withdrawal" | "correction" | "audit_review" | "supervisor_access"
    """
    annotation_id: str
    consent_id: str
    annotated_at: str
    annotated_by: str
    reason: str
    annotation_type: str  # "withdrawal" | "correction" | "audit_review" | "supervisor_access"

    def __post_init__(self) -> None:
        valid_types = ("withdrawal", "correction", "audit_review", "supervisor_access")
        if self.annotation_type not in valid_types:
            raise ValueError(
                f"annotation_type must be one of {valid_types}; got {self.annotation_type!r}"
            )

    def to_dict(self) -> dict:
        return {
            "annotation_id": self.annotation_id,
            "consent_id": self.consent_id,
            "annotated_at": self.annotated_at,
            "annotated_by": self.annotated_by,
            "reason": self.reason,
            "annotation_type": self.annotation_type,
        }


# ---------------------------------------------------------------------------
# Intake Event
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class IntakeEvent:
    """
    Data collection event input to the enforcement gate.

    Attributes:
        event_id: Unique identifier
        subject_id: Pseudonymized subject identifier
        data_source: Source classification
            "direct_from_subject" | "third_party_source" | "publicly_available" | "derived" | "inferred"
        processing_activity_id: Associated processing activity
        lawful_basis: Art 6 lawful basis
        source_attribution: Description of third-party source (required for Art 14)
        occurred_at: ISO 8601 UTC
        metadata: Optional additional metadata
    """
    event_id: str
    subject_id: str
    data_source: str
    processing_activity_id: str
    lawful_basis: str
    source_attribution: Optional[str] = None
    occurred_at: Optional[str] = None
    metadata: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Enforcement Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EnforcementResult:
    """
    Result of the GDPR Art 13-14 enforcement gate evaluation.

    Attributes:
        decision: "pass" | "block"
        blockers: List of condition failures
        records: Dict of all produced records
        gate_timestamp: ISO 8601 UTC
        intake_event: The original intake event
    """
    decision: str
    blockers: list
    records: dict
    gate_timestamp: str
    intake_event: Optional[IntakeEvent] = None

    @property
    def passed(self) -> bool:
        return self.decision == "pass"


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _is_non_placeholder(value: str) -> bool:
    """Check if a string is non-empty and not a placeholder/deferral."""
    if not value or not value.strip():
        return False
    placeholders = (
        "see full policy", "tbd", "to be determined", "n/a", "none",
        "not provided", "not specified", "pending", "tbd.",
    )
    return value.strip().lower() not in placeholders


def new_uuid() -> str:
    """Generate a new UUID v4 string."""
    return str(uuid.uuid4())


def now_iso() -> str:
    """Return current UTC time in ISO 8601 format."""
    return datetime.now(tz=timezone.utc).isoformat()
