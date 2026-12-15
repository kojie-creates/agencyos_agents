# coding: utf-8
"""
LGPD Article 18 Data Subject Rights Workflow — WQ-UNI-212.

Intake module for LGPD Art. 18 data subject rights workflows:
- Article18IntakeRequest — structured intake with validation
- Article18EvidenceItem — immutable evidence item record
- Article18EvidencePack — assembled evidence pack with ownership stamps
- Evidence assembly engine
- ImmutableEventLog emission functions

Hard lines (never crossed):
  - OBEXGATE never authenticates a data subject — customer attests at intake
  - OBEXGATE never physically delivers a response — evidence assembly and audit only
  - OBEXGATE never deletes data — anonymization or blocking per WQ-UNI-191
  - OBEXGATE never retains data beyond cross-border residency scope per WQ-UNI-204

Consequence ownership per WQ-UNI-176:
  Every evidence pack carries consequence_owner, accountable_role, and ownership_basis
  stamps at assembly time.
"""

from __future__ import annotations

import enum
import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

from src.protocols.runtime.admissibility.role_resolver import validate_role

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: Default response window in calendar days per LGPD Art. 19.
DEFAULT_RESPONSE_WINDOW_DAYS: int = 15

#: Permitted delivery channel values for response_delivery records.
RESPONSE_CHANNELS: frozenset[str] = frozenset({
    "email",
    "portal",
    "written",
    "certified_mail",
})

#: Permitted evidence_type values per evidence item schema.
EVIDENCE_TYPES: frozenset[str] = frozenset({
    "intake",
    "attestation",
    "record",
    "correction",
    "anonymization",
    "portability",
    "disclosure_log",
    "consent_record",
    "revocation",
    "opposition",
    "delivery_receipt",
    "processing_history",
    "source_systems",
    "third_party_recipient_list",
    "purpose_of_disclosure",
    "assessment_record",
    "withdrawal_evidence",
})

#: WQ-UNI-176 consequence ownership map per right_id.
#: Maps right_id -> (consequence_owner, accountable_role, ownership_basis).
CONSEQUENCE_OWNER_MAP: Dict[str, Tuple[str, str, str]] = {
    "ART18_CONFIRMATION": (
        "Data Protection Officer",
        "Legal Compliance Lead",
        "WQ-UNI-212: Art.18 I confirmation — Data Protection Officer signs off on response",
    ),
    "ART18_ACCESS": (
        "Data Protection Officer",
        "Legal Compliance Lead",
        "WQ-UNI-212: Art.18 II access — Data Protection Officer signs off on response",
    ),
    "ART18_CORRECTION": (
        "Data Governance Lead",
        "Legal Compliance Lead",
        "WQ-UNI-212: Art.18 III correction — Data Governance Lead approves correction operation",
    ),
    "ART18_ANONYMIZATION": (
        "Data Governance Lead",
        "Data Protection Officer",
        "WQ-UNI-212: Art.18 IV anonymization/blocking — Data Governance Lead approves per WQ-UNI-191",
    ),
    "ART18_PORTABILITY": (
        "Data Protection Officer",
        "Legal Compliance Lead",
        "WQ-UNI-212: Art.18 V portability — Data Protection Officer signs off on export",
    ),
    "ART18_SHARED_PARTIES": (
        "Data Protection Officer",
        "Legal Compliance Lead",
        "WQ-UNI-212: Art.18 VI disclosure — Data Protection Officer reviews third-party list",
    ),
    "ART18_NO_CONSENT": (
        "Data Protection Officer",
        "Legal Compliance Lead",
        "WQ-UNI-212: Art.18 VII consent info — Data Protection Officer reviews notice",
    ),
    "ART18_CONSENT_REVOKE": (
        "Legal Compliance Lead",
        "Data Protection Officer",
        "WQ-UNI-212: Art.18 VIII revocation — Legal Compliance Lead processes withdrawal",
    ),
    "ART18_OPPOSITION": (
        "Legal Compliance Lead",
        "Authority Review Board",
        "WQ-UNI-212: Art.18 IX opposition — Legal Compliance Lead assesses; Authority Review Board escalates",
    ),
}

#: Evidence items required per right_id per contract §4.1.
EVIDENCE_TYPE_MAP: Dict[str, Tuple[str, ...]] = {
    "ART18_CONFIRMATION": ("intake", "attestation", "record"),
    "ART18_ACCESS": ("intake", "attestation", "record", "processing_history", "source_systems"),
    "ART18_CORRECTION": ("intake", "attestation", "correction", "record"),
    "ART18_ANONYMIZATION": ("intake", "attestation", "anonymization", "record"),
    "ART18_PORTABILITY": ("intake", "attestation", "portability", "record"),
    "ART18_SHARED_PARTIES": ("intake", "attestation", "disclosure_log", "third_party_recipient_list", "purpose_of_disclosure", "record"),
    "ART18_NO_CONSENT": ("intake", "attestation", "consent_record", "withdrawal_evidence"),
    "ART18_CONSENT_REVOKE": ("intake", "attestation", "revocation", "consent_record"),
    "ART18_OPPOSITION": ("intake", "attestation", "opposition", "assessment_record", "record"),
}


# ---------------------------------------------------------------------------
# RIGHT_ID enum — the nine LGPD Art. 18 rights per contract §1
# ---------------------------------------------------------------------------

class RIGHT_ID(str, enum.Enum):
    """
    The nine LGPD Art. 18 data subject rights.

    Values (per contract §1):
        ART18_CONFIRMATION   — Art. 18, I — Confirmation of existence of processing
        ART18_ACCESS        — Art. 18, II — Access to personal data
        ART18_CORRECTION    — Art. 18, III — Correction of incomplete or inaccurate data
        ART18_ANONYMIZATION — Art. 18, IV — Anonymization, blocking, or deletion of unnecessary data
        ART18_PORTABILITY   — Art. 18, V — Portability of data to another provider
        ART18_SHARED_PARTIES — Art. 18, VI — Information on sharing with third parties
        ART18_NO_CONSENT    — Art. 18, VII — Information on option to refuse consent
        ART18_CONSENT_REVOKE — Art. 18, VIII — Revocation of consent (immediate/operational)
        ART18_OPPOSITION    — Art. 18, IX — Opposition to processing that violates the law
    """
    ART18_CONFIRMATION = "ART18_CONFIRMATION"
    ART18_ACCESS = "ART18_ACCESS"
    ART18_CORRECTION = "ART18_CORRECTION"
    ART18_ANONYMIZATION = "ART18_ANONYMIZATION"
    ART18_PORTABILITY = "ART18_PORTABILITY"
    ART18_SHARED_PARTIES = "ART18_SHARED_PARTIES"
    ART18_NO_CONSENT = "ART18_NO_CONSENT"
    ART18_CONSENT_REVOKE = "ART18_CONSENT_REVOKE"
    ART18_OPPOSITION = "ART18_OPPOSITION"


#: Frozen set of all valid right_id values for validation.
RIGHT_ID_values: frozenset[str] = frozenset(r.value for r in RIGHT_ID)


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------


class IntakeValidationError(ValueError):
    """
    Raised when Article18IntakeRequest construction fails validation.

    Triggers:
        - Null/empty/unspecified request_id, right_id, or data_subject_id
        - right_id not in the nine enumerated values
        - identity_attestation not "verified"
        - Missing required timestamp fields
        - Invalid causal_context
    """


class EvidenceAssemblyError(ValueError):
    """
    Raised when Article18EvidencePack assembly fails.

    Triggers:
        - Unknown right_id
        - Missing required evidence items
        - Invalid consequence ownership stamps
        - Integrity hash computation failure
    """


# ---------------------------------------------------------------------------
# Introspection helpers — WQ-UNI-176 ownership validation
# ---------------------------------------------------------------------------

_SPECULATIVE_PATTERNS = frozenset({
    "derived from", "inferred", "assumed", "likely",
    "presumed", "probably", "default owner", "fallback", "submitter"
})


def _validate_ownership_fields(
    consequence_owner: str,
    accountable_role: str,
    ownership_basis: str,
) -> None:
    """
    Validate the three WQ-UNI-176 ownership fields.

    Raises:
        ValueError: If any field is null/empty, unresolvable, or speculative.
    """
    if not consequence_owner or not consequence_owner.strip():
        raise ValueError("consequence_owner is required — cannot be empty")
    if not validate_role(consequence_owner):
        raise ValueError(
            f"consequence_owner '{consequence_owner}' is not a valid role "
            f"in role_descriptions.md"
        )

    if not accountable_role or not accountable_role.strip():
        raise ValueError("accountable_role is required — cannot be empty")
    if not validate_role(accountable_role):
        raise ValueError(
            f"accountable_role '{accountable_role}' is not a valid role "
            f"in role_descriptions.md"
        )

    if not ownership_basis or not ownership_basis.strip():
        raise ValueError("ownership_basis is required — cannot be empty")
    basis_lower = ownership_basis.lower()
    for pattern in _SPECULATIVE_PATTERNS:
        if pattern in basis_lower:
            raise ValueError(
                f"ownership_basis contains speculative language: '{pattern}'"
            )


# ---------------------------------------------------------------------------
# Article18IntakeRequest — frozen intake dataclass per contract §2.1
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Article18IntakeRequest:
    """
    Immutable LGPD Art. 18 intake request record.

    Constructed at intake. Once created, the record is immutable — any
    modification requires reconstruction with new request_id.

    Fields (per contract §2.1):
        request_id              — Unique identifier; UUID4 string; required
        right_id               — One of the nine RIGHT_ID values; required
        data_subject_id        — Identifier of the data subject; required
        system_id              — AI system this request pertains to; required
        request_payload        — Right-specific payload dict per §2.2
        identity_attestation   — "verified" only — customer attestation
        attested_by            — Customer role that verified identity
        attested_at            — ISO8601 UTC when identity was attested
        submitted_at           — ISO8601 UTC when OBEXGATE received intake
        causal_context         — Full causal trace from EnforcementDecision
        trace_id               — Runtime trace identifier

    Intake validation rules:
        - request_id, right_id, data_subject_id must be non-empty
        - right_id must be in RIGHT_ID_values
        - identity_attestation must be "verified" — "pending" means identity
          not confirmed and request is not formally lodged
        - system_id must be non-empty
        - causal_context must be a dict with at least trace_id
    """

    request_id: str
    right_id: str
    data_subject_id: str
    system_id: str
    request_payload: Dict[str, Any]
    identity_attestation: str
    attested_by: str
    attested_at: str
    submitted_at: str
    causal_context: Dict[str, Any]
    trace_id: str

    def __post_init__(self) -> None:
        """Validate intake invariants."""
        # Gate 1: required non-empty fields
        if not self.request_id or not self.request_id.strip():
            raise IntakeValidationError(
                "request_id is required — cannot be empty"
            )
        if not self.right_id or not self.right_id.strip():
            raise IntakeValidationError(
                "right_id is required — cannot be empty"
            )
        if not self.data_subject_id or not self.data_subject_id.strip():
            raise IntakeValidationError(
                "data_subject_id is required — cannot be empty"
            )
        if not self.system_id or not self.system_id.strip():
            raise IntakeValidationError(
                "system_id is required — cannot be empty"
            )

        # Gate 2: right_id must be in the enumerated set
        if self.right_id not in RIGHT_ID_values:
            raise IntakeValidationError(
                f"right_id '{self.right_id}' is not a valid LGPD Art. 18 right. "
                f"Valid values: {sorted(RIGHT_ID_values)}"
            )

        # Gate 3: identity_attestation must be "verified"
        if self.identity_attestation != "verified":
            raise IntakeValidationError(
                f"identity_attestation must be 'verified', got '{self.identity_attestation}'. "
                "Pending attestation means the request is not formally lodged."
            )

        # Gate 4: causal_context must be a dict with trace_id
        if not isinstance(self.causal_context, dict):
            raise IntakeValidationError(
                f"causal_context must be a dict, got {type(self.causal_context).__name__}"
            )
        if not self.trace_id or not self.trace_id.strip():
            raise IntakeValidationError(
                "trace_id is required — cannot be empty"
            )

    def response_deadline(self) -> str:
        """
        Compute the response deadline: submitted_at + 15 calendar days.

        Returns ISO8601 UTC timestamp of the deadline.
        """
        submitted = datetime.fromisoformat(self.submitted_at.replace("Z", "+00:00"))
        deadline = submitted + timedelta(days=DEFAULT_RESPONSE_WINDOW_DAYS)
        return deadline.isoformat()

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "request_id": self.request_id,
            "right_id": self.right_id,
            "data_subject_id": self.data_subject_id,
            "system_id": self.system_id,
            "request_payload": dict(self.request_payload),
            "identity_attestation": self.identity_attestation,
            "attested_by": self.attested_by,
            "attested_at": self.attested_at,
            "submitted_at": self.submitted_at,
            "causal_context": dict(self.causal_context),
            "trace_id": self.trace_id,
            "response_deadline": self.response_deadline(),
        }


# ---------------------------------------------------------------------------
# Article18EvidenceItem — frozen evidence item dataclass per contract §4.2
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Article18EvidenceItem:
    """
    Immutable evidence item within an Article18EvidencePack.

    Each evidence item represents a discrete piece of supporting documentation
    for an Art-18 request.

    Fields (per contract §4.2):
        item_id         — Unique identifier; UUID4 string
        evidence_type   — Category of evidence; one of EVIDENCE_TYPES
        description     — Human-readable description of the evidence
        content_ref     — Path or identifier of the actual content
        generated_at    — ISO8601 UTC when this evidence was generated
        validity_start  — ISO8601 UTC start of validity window
        validity_end    — ISO8601 UTC end of validity window
        redacted        — True if WQ-UNI-194 redaction was applied

    Evidence type taxonomy (per contract §4.2):
        intake              — Original intake request record
        attestation         — Identity attestation from customer
        record              — System processing record or data subject record
        correction          — Correction request and corrected record
        anonymization       — Anonymization operation log and result
        portability         — Portability export and target acknowledgment
        disclosure_log      — Third-party disclosure log
        consent_record      — Consent or withdrawal record
        revocation          — Revocation confirmation
        opposition          — Opposition filing and assessment
        delivery_receipt     — Evidence of response delivery
    """

    item_id: str
    evidence_type: str
    description: str
    content_ref: str
    generated_at: str
    validity_start: str
    validity_end: str
    redacted: bool = False

    def __post_init__(self) -> None:
        """Validate evidence item invariants."""
        if not self.item_id or not self.item_id.strip():
            raise EvidenceAssemblyError(
                "item_id is required — cannot be empty"
            )
        if not self.evidence_type or not self.evidence_type.strip():
            raise EvidenceAssemblyError(
                "evidence_type is required — cannot be empty"
            )
        if self.evidence_type not in EVIDENCE_TYPES:
            raise EvidenceAssemblyError(
                f"evidence_type '{self.evidence_type}' is not a valid evidence type. "
                f"Valid values: {sorted(EVIDENCE_TYPES)}"
            )
        if not self.content_ref or not self.content_ref.strip():
            raise EvidenceAssemblyError(
                "content_ref is required — cannot be empty"
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "item_id": self.item_id,
            "evidence_type": self.evidence_type,
            "description": self.description,
            "content_ref": self.content_ref,
            "generated_at": self.generated_at,
            "validity_start": self.validity_start,
            "validity_end": self.validity_end,
            "redacted": self.redacted,
        }


# ---------------------------------------------------------------------------
# Article18EvidencePack — frozen evidence pack dataclass per contract §4.1
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Article18EvidencePack:
    """
    Immutable evidence pack for an LGPD Art. 18 request.

    Assembled at response boundary after WQ-UNI-194 redaction is applied.
    Carries WQ-UNI-176 consequence ownership stamps.

    Fields (per contract §4.1):
        pack_id              — Unique identifier; UUID4 string
        request_id           — Reference to the intake request
        right_id             — The Art. 18 right being satisfied
        system_id            — AI system this request pertains to
        evidence_items       — Tuple of Article18EvidenceItem records
        assembled_at         — ISO8601 UTC when pack was assembled
        assembled_by         — Always "OBEXGATE" — automated assembly
        integrity_hash       — SHA256 of pack contents for tamper evidence
        consequence_owner    — WQ-UNI-176: role owning downstream consequences
        accountable_role     — WQ-UNI-176: role with policy authority
        ownership_basis      — WQ-UNI-176: non-speculative grounding string
        trace_id             — Runtime trace identifier for audit binding
    """

    pack_id: str
    request_id: str
    right_id: str
    system_id: str
    evidence_items: Tuple[Article18EvidenceItem, ...]
    assembled_at: str
    assembled_by: str = "OBEXGATE"
    integrity_hash: str = ""
    consequence_owner: str = ""
    accountable_role: str = ""
    ownership_basis: str = ""
    trace_id: str = ""

    def __post_init__(self) -> None:
        """Validate evidence pack invariants."""
        if not self.pack_id or not self.pack_id.strip():
            raise EvidenceAssemblyError(
                "pack_id is required — cannot be empty"
            )
        if not self.request_id or not self.request_id.strip():
            raise EvidenceAssemblyError(
                "request_id is required — cannot be empty"
            )
        if not self.right_id or not self.right_id.strip():
            raise EvidenceAssemblyError(
                "right_id is required — cannot be empty"
            )
        if self.right_id not in RIGHT_ID_values:
            raise EvidenceAssemblyError(
                f"right_id '{self.right_id}' is not a valid LGPD Art. 18 right"
            )
        if not self.system_id or not self.system_id.strip():
            raise EvidenceAssemblyError(
                "system_id is required — cannot be empty"
            )

        # Note: WQ-UNI-176 ownership field validation (consequence_owner, accountable_role,
        # ownership_basis) is NOT performed in this dataclass. Ownership stamps are applied
        # at evidence assembly time (assemble_evidence_pack) per the contract. The pack
        # is immutable once created and carries these stamps for downstream enforcement gates.

        # Validate evidence_items is a tuple
        if not isinstance(self.evidence_items, tuple):
            raise EvidenceAssemblyError(
                f"evidence_items must be a tuple, got {type(self.evidence_items).__name__}"
            )

        # Compute integrity hash if not provided
        if not self.integrity_hash:
            object.__setattr__(self, "integrity_hash", self._compute_integrity_hash())

    def _compute_integrity_hash(self) -> str:
        """
        Compute SHA256 hash of pack contents for tamper evidence.

        Hashes a deterministic canonical representation of the pack
        excluding the hash field itself.
        """
        # Build canonical content dict
        content = {
            "pack_id": self.pack_id,
            "request_id": self.request_id,
            "right_id": self.right_id,
            "system_id": self.system_id,
            "evidence_items": [item.to_dict() for item in self.evidence_items],
            "assembled_at": self.assembled_at,
            "assembled_by": self.assembled_by,
        }
        canonical = __import__("json").dumps(content, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "pack_id": self.pack_id,
            "request_id": self.request_id,
            "right_id": self.right_id,
            "system_id": self.system_id,
            "evidence_items": [item.to_dict() for item in self.evidence_items],
            "assembled_at": self.assembled_at,
            "assembled_by": self.assembled_by,
            "integrity_hash": self.integrity_hash,
            "consequence_owner": self.consequence_owner,
            "accountable_role": self.accountable_role,
            "ownership_basis": self.ownership_basis,
            "trace_id": self.trace_id,
        }


# ---------------------------------------------------------------------------
# Evidence assembly engine
# ---------------------------------------------------------------------------

def assemble_evidence_pack(
    request_id: str,
    right_id: str,
    system_id: str,
    evidence_items: List[Article18EvidenceItem],
    consequence_owner: str,
    accountable_role: str,
    ownership_basis: str,
    trace_id: str,
    *,
    assembled_at: Optional[str] = None,
    pack_id: Optional[str] = None,
) -> Article18EvidencePack:
    """
    Assemble an Article18EvidencePack for an LGPD Art. 18 request.

    This function is the evidence assembly engine. It validates the right_id,
    verifies that required evidence types are present, stamps WQ-UNI-176
    ownership, and computes the integrity hash.

    Args:
        request_id          — Reference to the intake request
        right_id           — The Art. 18 right being satisfied
        system_id          — AI system this request pertains to
        evidence_items     — List of Article18EvidenceItem to include in pack
        consequence_owner  — WQ-UNI-176: role owning downstream consequences
        accountable_role   — WQ-UNI-176: role with policy authority
        ownership_basis    — WQ-UNI-176: non-speculative grounding string
        trace_id           — Runtime trace identifier for audit binding
        assembled_at       — Optional ISO8601 UTC; defaults to now
        pack_id            — Optional UUID4 string; defaults to generated UUID

    Returns:
        Article18EvidencePack with ownership stamps and integrity hash

    Raises:
        EvidenceAssemblyError: If right_id is unknown, evidence items are
            missing, or ownership fields fail WQ-UNI-176 validation.

    Evidence completeness check:
        The function verifies that the provided evidence_items cover all
        required evidence types for the given right_id per EVIDENCE_TYPE_MAP.
        Missing required evidence types raise EvidenceAssemblyError.

    WQ-UNI-194 coordination:
        Redaction is applied BEFORE this function is called (by the caller).
        Items that were redacted are flagged with redacted=True. This function
        does NOT apply redaction — it accepts pre-redacted items.

    WQ-UNI-191 coordination:
        Deletion requests are satisfied by anonymization or blocking. The
        evidence_items for ART18_ANONYMIZATION include the pre-anonymization
        record, the anonymization operation log, and the anonymized record.
    """
    # Validate right_id
    if right_id not in RIGHT_ID_values:
        raise EvidenceAssemblyError(
            f"right_id '{right_id}' is not a valid LGPD Art. 18 right. "
            f"Valid values: {sorted(RIGHT_ID_values)}"
        )

    # Validate evidence completeness per right_id
    required_types = set(EVIDENCE_TYPE_MAP.get(right_id, ()))
    provided_types = set(item.evidence_type for item in evidence_items)
    missing_types = required_types - provided_types

    if missing_types:
        raise EvidenceAssemblyError(
            f"Evidence pack for '{right_id}' is missing required evidence types: {sorted(missing_types)}. "
            f"Required: {sorted(required_types)}, Provided: {sorted(provided_types)}."
        )

    # WQ-UNI-176: validate ownership fields before stamping
    _validate_ownership_fields(consequence_owner, accountable_role, ownership_basis)

    # Generate IDs and timestamps if not provided
    now = assembled_at or datetime.now(timezone.utc).isoformat()
    generated_pack_id = pack_id or str(uuid.uuid4())

    # Build evidence items tuple (frozen)
    items_tuple = tuple(evidence_items)

    # Construct pack with integrity hash (will be computed in __post_init__)
    pack = Article18EvidencePack(
        pack_id=generated_pack_id,
        request_id=request_id,
        right_id=right_id,
        system_id=system_id,
        evidence_items=items_tuple,
        assembled_at=now,
        assembled_by="OBEXGATE",
        integrity_hash="",  # Will be computed in __post_init__
        consequence_owner=consequence_owner,
        accountable_role=accountable_role,
        ownership_basis=ownership_basis,
        trace_id=trace_id,
    )

    return pack


# ---------------------------------------------------------------------------
# Event emission functions — ImmutableEventLog integration
# ---------------------------------------------------------------------------

def record_intake_acknowledgement(
    request: Article18IntakeRequest,
    event_log,  # ImmutableEventLog — runtime type annotation avoided
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
) -> str:
    """
    Record intake acknowledgement to ImmutableEventLog.

    Emits: article18_intake_received

    Args:
        request        — The Article18IntakeRequest being acknowledged
        event_log      — ImmutableEventLog instance
        turn_number    — Turn number for the event (default 1)
        sequence       — Sequence number for the event (default 1)
        region         — WQ-UNI-204 region binding (default "BR")
        jurisdiction   — WQ-UNI-204 jurisdiction binding (default "BR")

    Returns:
        event_id of the emitted event

    Payload (per contract §2.3):
        request_id, right_id, data_subject_id, system_id,
        acknowledged_at, response_deadline
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    acknowledged_at = datetime.now(timezone.utc).isoformat()
    response_deadline = request.response_deadline()

    payload = {
        "request_id": request.request_id,
        "right_id": request.right_id,
        "data_subject_id": request.data_subject_id,
        "system_id": request.system_id,
        "acknowledged_at": acknowledged_at,
        "response_deadline": response_deadline,
    }

    event_id = event_log.append_event(
        trace_id=request.trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.article18_intake_received.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id="obexgate",
    )

    return event_id


def record_response_delivery(
    request_id: str,
    delivery_channel: str,
    delivered_by: str,
    data_subject_acknowledged: bool,
    trace_id: str,
    event_log,  # ImmutableEventLog
    delivered_at: Optional[str] = None,
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
) -> str:
    """
    Record response delivery to ImmutableEventLog.

    Emits: article18_response_delivered

    Args:
        request_id                  — The request being satisfied
        delivery_channel           — One of RESPONSE_CHANNELS values
        delivered_by               — Customer role that delivered the response
        data_subject_acknowledged  — Whether data subject confirmed receipt
        trace_id                   — Runtime trace identifier
        event_log                  — ImmutableEventLog instance
        delivered_at              — Optional ISO8601 UTC; defaults to now
        turn_number               — Turn number for the event (default 1)
        sequence                   — Sequence number for the event (default 1)
        region                     — WQ-UNI-204 region binding (default "BR")
        jurisdiction               — WQ-UNI-204 jurisdiction binding (default "BR")

    Returns:
        event_id of the emitted event

    Raises:
        ValueError: If delivery_channel is not in RESPONSE_CHANNELS

    Payload (per contract §3.3):
        request_id, delivery_channel, delivered_at, delivered_by,
        data_subject_acknowledged
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    if delivery_channel not in RESPONSE_CHANNELS:
        raise ValueError(
            f"delivery_channel '{delivery_channel}' is not a valid channel. "
            f"Valid values: {sorted(RESPONSE_CHANNELS)}"
        )

    delivered = delivered_at or datetime.now(timezone.utc).isoformat()

    payload = {
        "request_id": request_id,
        "delivery_channel": delivery_channel,
        "delivered_at": delivered,
        "delivered_by": delivered_by,
        "data_subject_acknowledged": data_subject_acknowledged,
    }

    event_id = event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.article18_response_delivered.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id="obexgate",
    )

    return event_id


def record_timeline_extension(
    request_id: str,
    original_deadline: str,
    extended_deadline: str,
    extension_basis: str,
    declared_by: str,
    trace_id: str,
    event_log,  # ImmutableEventLog
    declared_at: Optional[str] = None,
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
) -> str:
    """
    Record timeline extension declaration to ImmutableEventLog.

    Emits: article18_timeline_extension_declared

    Per LGPD Art. 19 §3: extension by additional 15 days where justified
    complexity requires it.

    Args:
        request_id         — The request whose deadline is being extended
        original_deadline  — ISO8601 UTC of the original deadline
        extended_deadline — ISO8601 UTC of the new deadline
        extension_basis   — "justified_complexity" or "regulatory_required"
        declared_by        — Customer role declaring the extension
        trace_id           — Runtime trace identifier
        event_log          — ImmutableEventLog instance
        declared_at        — Optional ISO8601 UTC; defaults to now
        turn_number        — Turn number (default 1)
        sequence           — Sequence number (default 1)
        region             — WQ-UNI-204 region binding (default "BR")
        jurisdiction       — WQ-UNI-204 jurisdiction binding (default "BR")

    Returns:
        event_id of the emitted event

    Raises:
        ValueError: If extension_basis is not "justified_complexity" or "regulatory_required"
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    valid_bases = frozenset({"justified_complexity", "regulatory_required"})
    if extension_basis not in valid_bases:
        raise ValueError(
            f"extension_basis '{extension_basis}' is not valid. "
            f"Valid values: {sorted(valid_bases)}"
        )

    declared = declared_at or datetime.now(timezone.utc).isoformat()

    payload = {
        "request_id": request_id,
        "original_deadline": original_deadline,
        "extended_deadline": extended_deadline,
        "extension_basis": extension_basis,
        "declared_by": declared_by,
        "declared_at": declared,
    }

    event_id = event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.article18_timeline_extension_declared.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id="obexgate",
    )

    return event_id


def record_evidence_redaction(
    pack_id: str,
    item_id: str,
    redaction_basis: str,
    trace_id: str,
    event_log,  # ImmutableEventLog
    redaction_timestamp: Optional[str] = None,
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
) -> str:
    """
    Record evidence redaction to ImmutableEventLog.

    Emits: article18_evidence_redacted

    Per WQ-UNI-194: redaction is applied at evidence pack assembly before
    delivery. Redaction never removes evidence that must be retained per
    LGPD Art. 37.

    Args:
        pack_id             — The evidence pack containing the redacted item
        item_id             — The evidence item that was redacted
        redaction_basis    — "pii" | "third_party_secret" | "legal_hold"
        trace_id            — Runtime trace identifier
        event_log           — ImmutableEventLog instance
        redaction_timestamp — Optional ISO8601 UTC; defaults to now
        turn_number         — Turn number (default 1)
        sequence            — Sequence number (default 1)
        region              — WQ-UNI-204 region binding (default "BR")
        jurisdiction        — WQ-UNI-204 jurisdiction binding (default "BR")

    Returns:
        event_id of the emitted event

    Raises:
        ValueError: If redaction_basis is not a permitted value
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    valid_bases = frozenset({"pii", "third_party_secret", "legal_hold"})
    if redaction_basis not in valid_bases:
        raise ValueError(
            f"redaction_basis '{redaction_basis}' is not valid. "
            f"Valid values: {sorted(valid_bases)}"
        )

    timestamp = redaction_timestamp or datetime.now(timezone.utc).isoformat()

    payload = {
        "pack_id": pack_id,
        "item_id": item_id,
        "redaction_applied_by": "OBEXGATE-WQ-UNI-194",
        "redaction_timestamp": timestamp,
        "redaction_basis": redaction_basis,
    }

    event_id = event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.article18_evidence_redacted.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id="obexgate",
    )

    return event_id


def record_cross_border_routing(
    request_id: str,
    transfer_jurisdiction: str,
    adequacy_status: str,
    safeguard_applied: str,
    safeguard_ref: str,
    trace_id: str,
    event_log,  # ImmutableEventLog
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
) -> str:
    """
    Record cross-border routing requirement to ImmutableEventLog.

    Emits: article18_cross_border_routing_required

    Per WQ-UNI-204: LGPD Art. 18 responses involving data transfers to countries
    without adequacy decisions require additional safeguards. OBEXGATE records
    the customer's declared safeguard and its reference.

    Args:
        request_id              — The request involving cross-border transfer
        transfer_jurisdiction  — Destination country/jurisdiction
        adequacy_status        — "adequate" | "equivalent" | "restricted"
        safeguard_applied      — "SCCs" | "BCRs" | "consent" | "legitimate_interest"
        safeguard_ref          — Reference to safeguard documentation
        trace_id               — Runtime trace identifier
        event_log              — ImmutableEventLog instance
        turn_number            — Turn number (default 1)
        sequence               — Sequence number (default 1)
        region                 — WQ-UNI-204 region binding (default "BR")
        jurisdiction           — WQ-UNI-204 jurisdiction binding (default "BR")

    Returns:
        event_id of the emitted event

    Raises:
        ValueError: If adequacy_status or safeguard_applied is not a permitted value
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    valid_adequacy = frozenset({"adequate", "equivalent", "restricted"})
    if adequacy_status not in valid_adequacy:
        raise ValueError(
            f"adequacy_status '{adequacy_status}' is not valid. "
            f"Valid values: {sorted(valid_adequacy)}"
        )

    valid_safeguards = frozenset({"SCCs", "BCRs", "consent", "legitimate_interest"})
    if safeguard_applied not in valid_safeguards:
        raise ValueError(
            f"safeguard_applied '{safeguard_applied}' is not valid. "
            f"Valid values: {sorted(valid_safeguards)}"
        )

    payload = {
        "request_id": request_id,
        "transfer_jurisdiction": transfer_jurisdiction,
        "adequacy_status": adequacy_status,
        "safeguard_applied": safeguard_applied,
        "safeguard_ref": safeguard_ref,
    }

    event_id = event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.article18_cross_border_routing_required.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id="obexgate",
    )

    return event_id


def record_transfer_prohibited(
    request_id: str,
    transfer_jurisdiction: str,
    prohibition_basis: str,
    alternative_delivery: str,
    trace_id: str,
    event_log,  # ImmutableEventLog
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
) -> str:
    """
    Record prohibited transfer to ImmutableEventLog.

    Emits: article18_transfer_prohibited

    Per WQ-UNI-204: If the destination jurisdiction is flagged as prohibited
    under LGPD cross-border transfer rules, OBEXGATE records this and the
    customer's declared alternative delivery method.

    Args:
        request_id             — The request involving prohibited transfer
        transfer_jurisdiction — The prohibited destination jurisdiction
        prohibition_basis     — Legal basis for the prohibition
        alternative_delivery  — "on_premises" | "encrypted_physical_media"
        trace_id              — Runtime trace identifier
        event_log             — ImmutableEventLog instance
        turn_number           — Turn number (default 1)
        sequence              — Sequence number (default 1)
        region                — WQ-UNI-204 region binding (default "BR")
        jurisdiction          — WQ-UNI-204 jurisdiction binding (default "BR")

    Returns:
        event_id of the emitted event

    Raises:
        ValueError: If alternative_delivery is not a permitted value
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    valid_alternatives = frozenset({"on_premises", "encrypted_physical_media"})
    if alternative_delivery not in valid_alternatives:
        raise ValueError(
            f"alternative_delivery '{alternative_delivery}' is not valid. "
            f"Valid values: {sorted(valid_alternatives)}"
        )

    payload = {
        "request_id": request_id,
        "transfer_jurisdiction": transfer_jurisdiction,
        "prohibition_basis": prohibition_basis,
        "alternative_delivery": alternative_delivery,
    }

    event_id = event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.article18_transfer_prohibited.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id="obexgate",
    )

    return event_id


# ---------------------------------------------------------------------------
# ControlViolationWriter — optional injection
# ---------------------------------------------------------------------------

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CVW_AVAILABLE = True
except ImportError:  # pragma: no cover
    _CVW_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# LGPDArt18Engine — factory-registerable engine wrapper
# ---------------------------------------------------------------------------

@dataclass
class ComplianceResult:
    compliant: bool
    reason: str = ""


class LGPDArt18Engine:
    """
    LGPD Art. 18 Data Subject Rights enforcement engine.

    Wraps the Art. 18 workflow functions with a factory-registerable
    evaluate() interface and ControlViolationWriter injection.

    Evaluates whether a data subject rights request has been satisfied:
    - If no evidence pack has been assembled and the 15-day response
      window has elapsed, a violation is emitted.
    - If an evidence pack is present, the request is compliant.
    - If still within the response window, compliant (pending is valid).
    """

    CONTROL_ID = "LGPD-ART18"

    def __init__(self, control_writer: Optional["ControlViolationWriter"] = None) -> None:
        self._control_writer = control_writer
        self._incident_engine: Optional["IncidentResponseEngine"] = IncidentResponseEngine() if _CVW_AVAILABLE else None

    def _emit_violation(self, request_id: str, right_id: str, detected_at: str) -> None:
        if not self._control_writer or not _CVW_AVAILABLE:
            return
        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="lgpd-art18-response-overdue",
            actor_id=request_id,
            violation_type="lgpd_art18_response_overdue",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "role_descriptions.md: Engineering §Owns — implementation; "
                "WQ-UNI-212 Art.18 response-overdue emission (LGPD-ART18)"
            ),
        )
        self._control_writer.write(
            violation=record,
            trace_id=f"lgpd-art18-{uuid.uuid4().hex[:8]}",
            turn_number=1,
            sequence=1,
        )
        canonical_incident_emit(record, engine=self._incident_engine)

    def evaluate(
        self,
        request: "Article18IntakeRequest",
        pack: Optional["Article18EvidencePack"] = None,
    ) -> ComplianceResult:
        """
        Evaluate compliance for an LGPD Art. 18 data subject rights request.

        Args:
            request: The intake request to evaluate.
            pack: The assembled evidence pack, if the request has been fulfilled.

        Returns:
            ComplianceResult(compliant=True) if the request is fulfilled or
            still within the 15-day response window.
            ComplianceResult(compliant=False) if the window has elapsed with
            no evidence pack — emits a ControlViolationRecord.
        """
        detected_at = datetime.now(timezone.utc).isoformat()

        if pack is not None:
            return ComplianceResult(
                compliant=True,
                reason=f"art18_satisfied: evidence pack {pack.pack_id} assembled for {request.right_id}",
            )

        # Check whether the 15-day window has elapsed
        try:
            deadline_str = request.response_deadline()
            deadline = datetime.fromisoformat(deadline_str)
            now = datetime.now(timezone.utc)
            if now <= deadline:
                return ComplianceResult(
                    compliant=True,
                    reason=(
                        f"art18_pending: request {request.request_id} within response window "
                        f"(deadline {deadline_str})"
                    ),
                )
        except (ValueError, TypeError):
            pass

        # Window elapsed, no pack — violation
        self._emit_violation(request.request_id, request.right_id, detected_at)
        return ComplianceResult(
            compliant=False,
            reason=(
                f"art18_overdue: request {request.request_id} ({request.right_id}) "
                "response window elapsed with no evidence pack assembled"
            ),
        )
