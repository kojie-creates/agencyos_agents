"""
Shared evidence envelope — WQ-UNI-3274 / WQ-UNI-3320.

Frozen dataclass for cross-layer evidence events used by Local, LAN,
Enterprise, and Regulatory Discovery Gate layers.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class ReferenceTimeSource(str, Enum):
    enterprise_anchor = "enterprise_anchor"
    ntp = "ntp"
    signed_attestation = "signed_attestation"
    frozen_estimate = "frozen_estimate"
    no_reference = "no_reference"


class IngestionVerificationState(str, Enum):
    """WQ-UNI-3374: verification state for source material ingestion.

    Tracks whether source material was actually processed before being
    cited, summarised, or relied upon. Model self-attestation is never
    accepted as ingestion proof.
    """
    not_ingested = "not_ingested"                         # Source never ingested
    partially_ingested = "partially_ingested"             # Source partially processed
    checkpointed = "checkpointed"                         # Validated at intermediate stage
    human_adjudicated = "human_adjudicated"               # Human verified ingestion
    verified = "verified"                                 # Fully ingested + verified
    stale = "stale"                                       # Previously verified, now stale
    invalid = "invalid"                                   # Source found invalid/corrupt


class UncertaintyState(str, Enum):
    """WQ-UNI-3369: uncertainty state for evidence provenance.

    Ensures unknown/disputed/stale/degraded states remain visible and
    cannot be laundered into a green/compliant state.
    """
    unknown = "unknown"
    disputed = "disputed"
    stale = "stale"
    degraded = "degraded"
    partial = "partial"
    superseded = "superseded"
    corrected = "corrected"


class EvidenceOrigin(str, Enum):
    human_attested = "human_attested"
    system_observed = "system_observed"
    model_derived = "model_derived"
    external_signed = "external_signed"
    unknown = "unknown"
    disputed = "disputed"


class EvidenceType(str, Enum):
    decision = "decision"
    sync_acknowledgement = "sync_acknowledgement"
    escalation = "escalation"
    conflict_report = "conflict_report"
    regulatory_discovery = "regulatory_discovery"
    bypass_detected = "bypass_detected"
    override = "override"
    clock_skew_dispute = "clock_skew_dispute"
    integrity_check_failure = "integrity_check_failure"
    gap_investigation = "gap_investigation"
    re_attestation = "re_attestation"
    coverage_change = "coverage_change"
    storage_exhaustion = "storage_exhaustion"


class SyncStatus(str, Enum):
    local = "local"
    relayed_to_lan = "relayed_to_lan"
    relayed_to_enterprise = "relayed_to_enterprise"
    enterprise_received = "enterprise_received"
    enterprise_reconciled = "enterprise_reconciled"
    permanent_failure = "permanent_failure"


SHARED_FIELD_NAMES: frozenset[str] = frozenset({
    "evidence_id",
    "receipt_id",
    "layer_id",
    "tenant_id",
    "org_id",
    "sequence_number",
    "timestamp",
    "clock_skew_estimate_ms",
    "reference_time_source",
    "evidence_origin",
    "evidence_type",
    "action_hash",
    "policy_version",
    "policy_hash",
    "regulatory_attention",
    "regulatory_domains",
    "data_class",
    "jurisdiction",
    "sync_status",
    "ingestion_verification",
    "uncertainty_state",
    "generation_provenance",
    "integrity_hash",
    "previous_evidence_hash",
    "signature",
    "layer_payload",
})


def is_shared_field(name: str) -> bool:
    """True if *name* is a top-level shared envelope field."""
    return name in SHARED_FIELD_NAMES


def create_envelope(
    evidence_id: str,
    receipt_id: str,
    layer_id: str,
    sequence_number: int,
    timestamp: str,
    evidence_origin: str | None = None,
    **kwargs: Any,
) -> SharedEvidenceEnvelope:
    """
    Create a SharedEvidenceEnvelope with explicit origin handling.

    When *evidence_origin* is None (origin missing or ambiguous), defaults
    to ``"unknown"``, preserving epistemic honesty.

    All remaining keyword arguments are forwarded to the dataclass constructor.
    """
    return SharedEvidenceEnvelope(
        evidence_id=evidence_id,
        receipt_id=receipt_id,
        layer_id=layer_id,
        sequence_number=sequence_number,
        timestamp=timestamp,
        evidence_origin=evidence_origin or "unknown",
        **kwargs,
    )


# ---------------------------------------------------------------------------
# Shared evidence envelope
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SharedEvidenceEnvelope:
    """
    Cross-layer evidence envelope shared by all OBEXGATE layers.

    Layer-specific data lives in *layer_payload* and must never override
    shared fields.
    """

    # -- Identity (required) --
    evidence_id: str                          # UUID4 string
    receipt_id: str                           # UUID4 string
    layer_id: str                             # "local:<device_id>" | "lan:<site_id>" | "enterprise:<tenant_id>"

    # -- Ordering (required) --
    sequence_number: int                      # Monotonic per (layer_id, tenant_id)
    timestamp: str                            # RFC 3339 nanosecond format

    # -- Identity (optional) --
    tenant_id: str | None = None              # Multi-tenant isolation key
    org_id: str | None = None                 # Org unit identifier

    # -- Ordering (optional) --
    clock_skew_estimate_ms: int | None = None  # Estimated offset from reference clock
    reference_time_source: str = "no_reference"

    # -- Provenance --
    # Default is "unknown" per WQ-UNI-3332 resolution. Direct dataclass
    # construction with missing/ambiguous origin now produces "unknown"
    # instead of silently upgrading to "system_observed". Callers that know
    # the origin set it explicitly; those that don't get "unknown".
    evidence_origin: str = "unknown"
    evidence_type: str = "decision"
    action_hash: str = ""                     # SHA-256(action + params + context)
    policy_version: str | None = None
    policy_hash: str | None = None

    # -- Regulatory --
    regulatory_attention: bool | None = None
    regulatory_domains: tuple[str, ...] = ()
    data_class: tuple[str, ...] = ()
    jurisdiction: tuple[str, ...] = ()

    # -- Status --
    sync_status: str = "local"
    # -- WQ-UNI-3374: Ingestion verification gate --
    ingestion_verification: str = "not_ingested"   # IngestionVerificationState value
    # -- WQ-UNI-3369: Uncertainty state --
    uncertainty_state: str = "unknown"              # UncertaintyState value
    # -- WQ-UNI-3359: Generation provenance category --
    generation_provenance: str = "unknown"           # "human_authored" | "model_assisted" | "model_generated" | "source_backed" | "unsupported" | "disputed" | "unknown"

    # -- Integrity --
    integrity_hash: str = ""                  # SHA-256 of preceding fields + previous hash
    previous_evidence_hash: str = ""          # SHA-256 of preceding evidence (empty if first)
    signature: str | None = None              # Layer signing key sig (optional)

    # -- Layer-specific extension --
    layer_payload: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        raw: dict[str, Any] = {
            "evidence_id": self.evidence_id,
            "receipt_id": self.receipt_id,
            "layer_id": self.layer_id,
            "tenant_id": self.tenant_id,
            "org_id": self.org_id,
            "sequence_number": self.sequence_number,
            "timestamp": self.timestamp,
            "clock_skew_estimate_ms": self.clock_skew_estimate_ms,
            "reference_time_source": self.reference_time_source,
            "evidence_origin": self.evidence_origin,
            "evidence_type": self.evidence_type,
            "action_hash": self.action_hash,
            "policy_version": self.policy_version,
            "policy_hash": self.policy_hash,
            "regulatory_attention": self.regulatory_attention,
            "regulatory_domains": list(self.regulatory_domains),
            "data_class": list(self.data_class),
            "jurisdiction": list(self.jurisdiction),
            "sync_status": self.sync_status,
            "ingestion_verification": self.ingestion_verification,
            "uncertainty_state": self.uncertainty_state,
            "generation_provenance": self.generation_provenance,
            "integrity_hash": self.integrity_hash,
            "previous_evidence_hash": self.previous_evidence_hash,
            "signature": self.signature,
        }
        if self.layer_payload is not None:
            raw["layer_payload"] = self.layer_payload
        return raw
