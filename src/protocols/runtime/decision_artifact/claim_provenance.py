"""
WQ-UNI-3335 Claim-Level Provenance Contract.

Distinguish evidence, inference, assertion, model output, discourse-derived
language, and unknown claims so that prose and repeated vocabulary cannot be
silently promoted to evidence.

This module is companion-only. It does not mutate frozen canonical artifacts
(`schema.py`, `truth_record.py`, `consent_record.py`, `accountability.py`).

Integration with `runtime/evidence/shared_envelope.EvidenceOrigin` is by name
only and is deferred to WQ-UNI-3332 (Builder A). When Builder A's enum lands,
update `EVIDENCE_ORIGIN_BRIDGE` if values change.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class ClaimOrigin(str, Enum):
    """Where the claim came from.

    `discourse_derived` covers AI-mediated public discourse, social posts,
    newsletters, and platform-recommended vocabulary (WQ-UNI-3342).
    `model_derived` covers any LLM/agent generation (WQ-UNI-3336).
    `unknown` and `disputed` remain explicit and cannot satisfy high-risk
    proof on their own (WQ-UNI-3332).
    """

    evidence = "evidence"
    inference = "inference"
    assertion = "assertion"
    human_attested = "human_attested"
    system_observed = "system_observed"
    external_signed = "external_signed"
    model_derived = "model_derived"
    discourse_derived = "discourse_derived"
    unsupported_assertion = "unsupported_assertion"
    unknown = "unknown"
    disputed = "disputed"


class ClaimSupportStatus(str, Enum):
    """Independent of origin: is the claim currently supported?"""

    supported = "supported"
    partial = "partial"
    unsupported = "unsupported"
    disputed = "disputed"
    unknown = "unknown"
    expired = "expired"
    conversation_derived_only = "conversation_derived_only"
    not_checked = "not_checked"
    # -- WQ-UNI-3374: ingestion gate enforcement --
    unsupported_due_to_unverified_ingestion = "unsupported_due_to_unverified_ingestion"


class DiscourseSourceType(str, Enum):
    """Type of discourse source a claim was derived from (WQ-UNI-3342)."""

    ai_summary = "ai_summary"
    social_post = "social_post"
    newsletter = "newsletter"
    platform_vocabulary = "platform_vocabulary"
    conversation_derived = "conversation_derived"


class DiscourseVerificationState(str, Enum):
    """Verification state of a discourse-derived claim."""

    unverified = "unverified"
    verified_independent = "verified_independent"
    requires_human_review = "requires_human_review"
    cannot_verify = "cannot_verify"


class GenerationProvenanceCategory(str, Enum):
    """WQ-UNI-3359: provenance category for published content and claims.

    Distinguishes human-authored, model-assisted, model-generated, and
    source-backed content so provenance is never collapsed into a single
    "generated" label. Unknown/disputed/unsupported ensure the honest
    state is representable.
    """
    human_authored = "human_authored"
    model_assisted = "model_assisted"
    model_generated = "model_generated"
    source_backed = "source_backed"
    unsupported = "unsupported"
    disputed = "disputed"
    unknown = "unknown"


@dataclass(frozen=True)
class PromptProvenanceRecord:
    """WQ-UNI-3359: provenance record for a prompt or generation event.

    Tracks the prompt text, model used, generation category, and whether
    source ingestion was verified before generation. Model self-attestation
    is not accepted as ingestion proof — ingestion_verified must come from
    an independent verification gate.
    """
    prompt_id: str
    prompt_text_hash: str
    model_id: str | None
    generation_category: GenerationProvenanceCategory
    ingestion_verified: bool                   # Must come from independent gate
    ingestion_verification_ref: str | None     # Evidence ID of verification event
    parent_prompt_id: str | None = None        # For chained/derived generations
    generated_at: str | None = None
    notes: str | None = None


@dataclass(frozen=True)
class DiscourseSourceMetadata:
    """Metadata about the discourse source of a claim."""

    source_type: DiscourseSourceType
    url: Optional[str] = None
    capture_date: Optional[str] = None
    verification_state: DiscourseVerificationState = DiscourseVerificationState.unverified
    notes: Optional[str] = None


# Origins that, by themselves, cannot satisfy a high-risk proof requirement.
# Must be paired with an independent evidence/human_attested/external_signed
# support reference before passing `can_satisfy_high_risk_proof`.
HIGH_RISK_INSUFFICIENT_ORIGINS: frozenset[ClaimOrigin] = frozenset(
    {
        ClaimOrigin.model_derived,
        ClaimOrigin.discourse_derived,
        ClaimOrigin.unsupported_assertion,
        ClaimOrigin.unknown,
        ClaimOrigin.disputed,
        ClaimOrigin.assertion,
        ClaimOrigin.inference,
    }
)


# Bridge to Builder A's runtime/evidence/shared_envelope.EvidenceOrigin.
# Values mirrored by string, not imported, until WQ-UNI-3332 lands.
EVIDENCE_ORIGIN_BRIDGE: dict[ClaimOrigin, str] = {
    ClaimOrigin.evidence: "evidence",
    ClaimOrigin.human_attested: "human_attested",
    ClaimOrigin.system_observed: "system_observed",
    ClaimOrigin.external_signed: "external_signed",
    ClaimOrigin.model_derived: "model_derived",
    ClaimOrigin.discourse_derived: "discourse_derived",
    ClaimOrigin.unknown: "unknown",
    ClaimOrigin.disputed: "disputed",
    # inference, assertion, unsupported_assertion have no direct evidence
    # envelope equivalent; envelope rejects them at insertion time.
}


# -- WQ-UNI-3374: Ingestion verification gate ---------------------------------

# Ingestion states sufficient for long-form source-backed claim support.
# Model self-attestation is never accepted as ingestion proof.
INGESTION_GATE_PASSING: frozenset[str] = frozenset({
    "checkpointed",
    "human_adjudicated",
    "verified",
})

# Ingestion states that explicitly block claim support.
INGESTION_GATE_BLOCKING: frozenset[str] = frozenset({
    "not_ingested",
    "partially_ingested",
    "stale",
    "invalid",
})


def is_long_form_source_backed(
    origin: ClaimOrigin,
    support_refs: tuple[str, ...],
) -> bool:
    """True if claim is long-form source-backed and needs ingestion gate.

    Only evidence, human_attested, system_observed, and external_signed
    origins carry source-backing that requires ingestion verification.
    Model-derived, discourse-derived, inference, assertion, and unknown
    claims are not source-backed by definition.
    """
    if not support_refs:
        return False
    return origin in (
        ClaimOrigin.evidence,
        ClaimOrigin.human_attested,
        ClaimOrigin.system_observed,
        ClaimOrigin.external_signed,
    )


def resolve_ingestion_gate(
    ingestion_verification: str,
    origin: ClaimOrigin,
    support_refs: tuple[str, ...],
    support_status: ClaimSupportStatus,
) -> ClaimSupportStatus:
    """Resolve support status against ingestion verification gate.

    Long-form source-backed claims (evidence/human_attested/system_observed/
    external_signed with support_refs) cannot be marked ``supported`` unless
    ``ingestion_verification`` is in ``INGESTION_GATE_PASSING``.

    Model self-attestation (``ingestion_verification="not_ingested"``) never
    passes the gate. Claims that already have a non-supported status are
    returned unchanged — the gate only downgrades ``supported`` to prevent
    false support claims from unverified sources.

    Returns the original ``support_status`` unchanged when the gate does not
    apply or passes, or ``ClaimSupportStatus.unsupported_due_to_unverified_ingestion``
    when the gate blocks.
    """
    if not is_long_form_source_backed(origin, support_refs):
        return support_status

    # Gate only applies to claims currently marked supported
    if support_status != ClaimSupportStatus.supported:
        return support_status

    if ingestion_verification in INGESTION_GATE_PASSING:
        return support_status

    return ClaimSupportStatus.unsupported_due_to_unverified_ingestion


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_claim_text(text: str) -> str:
    """Deterministic SHA-256 over normalized claim text."""
    normalized = " ".join(text.strip().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ClaimProvenanceRecord:
    """Frozen provenance record for a single claim.

    Identity is `claim_id`. `decision_id` links the claim to a governance
    decision so claim records can be exported alongside T/C/A companions
    without mutating the canonical decision artifact.
    """

    claim_id: str
    decision_id: str
    claim_text_hash: str
    origin: ClaimOrigin
    support_status: ClaimSupportStatus
    support_refs: tuple[str, ...]
    confidence: Optional[float]
    created_at: str
    notes: Optional[str] = None
    discourse_metadata: Optional[DiscourseSourceMetadata] = None
    # -- WQ-UNI-3374: ingestion verification linkage --
    ingestion_verified: bool = False
    ingestion_verification_ref: Optional[str] = None
    # -- WQ-UNI-3359: generation provenance --
    generation_provenance: Optional[GenerationProvenanceCategory] = None

    def __post_init__(self) -> None:
        if not self.claim_id:
            raise ValueError("claim_id required")
        if not self.decision_id:
            raise ValueError("decision_id required")
        if not self.claim_text_hash:
            raise ValueError("claim_text_hash required")
        if not isinstance(self.origin, ClaimOrigin):
            raise TypeError("origin must be ClaimOrigin")
        if not isinstance(self.support_status, ClaimSupportStatus):
            raise TypeError("support_status must be ClaimSupportStatus")
        if not isinstance(self.support_refs, tuple):
            raise TypeError("support_refs must be tuple")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be in [0,1] or None")

    def canonical_json(self) -> str:
        payload = {
            "claim_id": self.claim_id,
            "decision_id": self.decision_id,
            "claim_text_hash": self.claim_text_hash,
            "origin": self.origin.value,
            "support_status": self.support_status.value,
            "support_refs": list(self.support_refs),
            "confidence": self.confidence,
            "created_at": self.created_at,
            "notes": self.notes,
            "ingestion_verified": self.ingestion_verified,
            "ingestion_verification_ref": self.ingestion_verification_ref,
            "generation_provenance": self.generation_provenance.value if self.generation_provenance else None,
        }
        if self.discourse_metadata is not None:
            payload["discourse_metadata"] = {
                "source_type": self.discourse_metadata.source_type.value,
                "url": self.discourse_metadata.url,
                "capture_date": self.discourse_metadata.capture_date,
                "verification_state": self.discourse_metadata.verification_state.value,
                "notes": self.discourse_metadata.notes,
            }
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def export_hash(self) -> str:
        """Stable export hash over canonical JSON."""
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()

    def can_satisfy_high_risk_proof(self) -> bool:
        """Return True only if this record alone is acceptable for high-risk
        admissibility.

        High-risk requires:
          - origin not in HIGH_RISK_INSUFFICIENT_ORIGINS;
          - support_status == supported;
          - at least one support_ref;
          - ingestion gate passes for long-form source-backed claims.
        """
        if self.origin in HIGH_RISK_INSUFFICIENT_ORIGINS:
            return False
        if self.support_status != ClaimSupportStatus.supported:
            return False
        if not self.support_refs:
            return False
        # Ingestion gate check (WQ-UNI-3374): long-form source-backed claims
        # need verified ingestion to satisfy high-risk proof.
        if is_long_form_source_backed(self.origin, self.support_refs):
            if self.ingestion_verified is not True:
                return False
        return True

    def to_envelope_origin(self) -> Optional[str]:
        """String name to use on Builder A's EvidenceOrigin envelope, or None
        when this claim has no direct evidence-envelope counterpart."""
        return EVIDENCE_ORIGIN_BRIDGE.get(self.origin)


def make_claim_record(
    *,
    decision_id: str,
    claim_text: str,
    origin: ClaimOrigin,
    support_status: ClaimSupportStatus = ClaimSupportStatus.unknown,
    support_refs: Optional[list[str]] = None,
    confidence: Optional[float] = None,
    notes: Optional[str] = None,
    created_at: Optional[str] = None,
    ingestion_verified: bool = False,
    ingestion_verification_ref: Optional[str] = None,
    generation_provenance: Optional[GenerationProvenanceCategory] = None,
) -> ClaimProvenanceRecord:
    """Construct a ClaimProvenanceRecord with derived claim_id and hash."""
    text_hash = hash_claim_text(claim_text)
    # claim_id binds claim text to decision so two decisions referencing the
    # same text produce distinct records.
    claim_id = hashlib.sha256(
        f"{decision_id}:{text_hash}".encode("utf-8")
    ).hexdigest()
    return ClaimProvenanceRecord(
        claim_id=claim_id,
        decision_id=decision_id,
        claim_text_hash=text_hash,
        origin=origin,
        support_status=support_status,
        support_refs=tuple(support_refs or ()),
        confidence=confidence,
        created_at=created_at or _utc_now(),
        notes=notes,
        ingestion_verified=ingestion_verified,
        ingestion_verification_ref=ingestion_verification_ref,
        generation_provenance=generation_provenance,
    )
