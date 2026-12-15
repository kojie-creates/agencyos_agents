"""Canonical receipt envelope per WQ-UNI-3274 design §2 + §4.

Layer-discriminated payloads. Pure-Python dataclasses; no transport, no
storage. Hash helpers are deterministic via canonical JSON serialisation.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Optional, Union


class Layer(str, Enum):
    LOCAL = "local"
    LAN = "lan"
    ENTERPRISE = "enterprise"
    REGULATORY_DISCOVERY = "regulatory_discovery"


class EventKind(str, Enum):
    GOVERNANCE = "governance"
    DECISION = "decision"
    EXCEPTION = "exception"
    ATTESTATION = "attestation"
    REMEDIATION = "remediation"
    CONFLICT = "conflict"
    ACK = "ack"


class RegulatoryAttention(str, Enum):
    NONE = "none"
    WATCH = "watch"
    FLAGGED = "flagged"
    ESCALATED = "escalated"


class GapMarker(str, Enum):
    NONE = "none"
    MISSING = "missing"
    LATE = "late"
    PARTIAL = "partial"


class FetchPolicy(str, Enum):
    EAGER = "eager"
    LAZY = "lazy"
    SEALED = "sealed"


@dataclass(frozen=True)
class SubjectRef:
    """§2.1 typed pointer to the subject of the envelope."""
    type: str  # model_run | deed | decision | data_asset | actor
    id: str
    uri: str
    integrity_algo: str = "sha256"
    integrity_hash: str = ""

    def __post_init__(self) -> None:
        allowed = {"model_run", "deed", "decision", "data_asset", "actor"}
        if self.type not in allowed:
            raise ValueError(f"subject_ref.type must be one of {allowed}")
        if not self.id or not self.uri:
            raise ValueError("subject_ref requires id and uri")


@dataclass(frozen=True)
class EvidenceRef:
    """§2.2 typed pointer to evidence with integrity hash."""
    kind: str  # log | trace | artifact | receipt | external
    uri: str
    hash: str
    size_bytes: int
    retrieval_layer: Layer
    fetch_policy: FetchPolicy
    algo: str = "sha256"

    def __post_init__(self) -> None:
        allowed = {"log", "trace", "artifact", "receipt", "external"}
        if self.kind not in allowed:
            raise ValueError(f"evidence_ref.kind must be one of {allowed}")
        if self.size_bytes < 0:
            raise ValueError("size_bytes must be >= 0")


# --- Layer-specific payloads (§4) -------------------------------------------


@dataclass(frozen=True)
class LocalPayload:
    """§4.1 Local-layer payload."""
    device_fingerprint: str
    capture_mode: str  # passive | instrumented
    local_policy_decision: str  # allow | warn | block | hold
    sealed_evidence: bool
    user_ack: Optional[dict] = None
    layer: Layer = Layer.LOCAL

    def __post_init__(self) -> None:
        if self.capture_mode not in {"passive", "instrumented"}:
            raise ValueError("capture_mode invalid")
        if self.local_policy_decision not in {"allow", "warn", "block", "hold"}:
            raise ValueError("local_policy_decision invalid")
        if self.local_policy_decision == "hold" and self.user_ack is None:
            raise ValueError("user_ack required when local_policy_decision=hold")


@dataclass(frozen=True)
class LanPayload:
    """§4.2 LAN-layer payload."""
    segment_id: str
    device_set: tuple[str, ...]
    correlation_window_start: str
    correlation_window_end: str
    aggregation_kind: str  # count | sequence | conflict
    upstream_filter: dict
    layer: Layer = Layer.LAN

    def __post_init__(self) -> None:
        if self.aggregation_kind not in {"count", "sequence", "conflict"}:
            raise ValueError("aggregation_kind invalid")


@dataclass(frozen=True)
class EnterprisePayload:
    """§4.3 Enterprise-layer payload — signatures mandatory at this layer."""
    policy_ref: dict
    decision: str  # allow | warn | block | hold | defer
    invariant_refs: tuple[str, ...]
    signer_id: str
    escalation_target: str  # none | regulatory_discovery | human
    attribution: dict
    layer: Layer = Layer.ENTERPRISE

    def __post_init__(self) -> None:
        if self.decision not in {"allow", "warn", "block", "hold", "defer"}:
            raise ValueError("decision invalid")
        if self.escalation_target not in {"none", "regulatory_discovery", "human"}:
            raise ValueError("escalation_target invalid")


@dataclass(frozen=True)
class RegulatoryDiscoveryPayload:
    """§4.4 Regulatory Discovery projection payload."""
    jurisdiction: str
    framework_refs: tuple[str, ...]
    disclosure_class: str  # public | regulator_only | sealed
    retention_policy_ref: str
    projection_of: tuple[str, ...]
    redaction_manifest: dict
    layer: Layer = Layer.REGULATORY_DISCOVERY

    def __post_init__(self) -> None:
        if self.disclosure_class not in {"public", "regulator_only", "sealed"}:
            raise ValueError("disclosure_class invalid")


PayloadType = Union[
    LocalPayload, LanPayload, EnterprisePayload, RegulatoryDiscoveryPayload
]


# --- Envelope ---------------------------------------------------------------


def canonical_json(obj: Any) -> str:
    """Deterministic JSON for hashing. Sorted keys, no whitespace."""
    return json.dumps(_normalise(obj), sort_keys=True, separators=(",", ":"))


def _normalise(obj: Any) -> Any:
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, dict):
        return {k: _normalise(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_normalise(x) for x in obj]
    if hasattr(obj, "__dataclass_fields__"):
        return _normalise(asdict(obj))
    return obj


def compute_payload_hash(payload: PayloadType) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


_PAYLOAD_LAYER_MAP: dict[type, Layer] = {
    LocalPayload: Layer.LOCAL,
    LanPayload: Layer.LAN,
    EnterprisePayload: Layer.ENTERPRISE,
    RegulatoryDiscoveryPayload: Layer.REGULATORY_DISCOVERY,
}


@dataclass
class Envelope:
    """Canonical receipt envelope (§2). Custody is mutable-by-append per §3;
    every other field is treated as immutable post-emission (enforced by
    consumer code, not by this dataclass)."""
    envelope_id: str
    envelope_version: str
    tenant_id: str
    layer: Layer
    emitter_id: str
    emitted_at: str  # RFC3339 UTC
    received_at: str  # RFC3339 UTC (set by upstream receiver)
    event_kind: EventKind
    subject_ref: SubjectRef
    evidence_refs: list[EvidenceRef]
    payload: PayloadType
    payload_hash: str
    envelope_hash: str
    regulatory_attention: RegulatoryAttention
    correlation_id: str
    gap_marker: GapMarker
    chain_of_custody: list[dict] = field(default_factory=list)
    signatures: list[dict] = field(default_factory=list)
    supersedes: Optional[str] = None

    def __post_init__(self) -> None:
        # Required field non-empty checks
        for f_name in ("envelope_id", "envelope_version", "tenant_id",
                       "emitter_id", "emitted_at", "received_at",
                       "correlation_id", "payload_hash", "envelope_hash"):
            v = getattr(self, f_name)
            if not v:
                raise ValueError(f"envelope field '{f_name}' required")
        # Payload/layer discriminator (§4)
        expected_layer = _PAYLOAD_LAYER_MAP.get(type(self.payload))
        if expected_layer is None:
            raise ValueError(
                f"payload type {type(self.payload).__name__} not registered"
            )
        if expected_layer != self.layer:
            raise ValueError(
                f"layer={self.layer.value} does not match payload type "
                f"{type(self.payload).__name__} (expected {expected_layer.value})"
            )

    # --- Serialisation -----------------------------------------------------

    def to_dict(self) -> dict:
        return _normalise(self)

    @staticmethod
    def envelope_hash_for(envelope_dict: dict) -> str:
        """Hash the canonical envelope minus the envelope_hash field (§2)."""
        clone = {k: v for k, v in envelope_dict.items() if k != "envelope_hash"}
        return hashlib.sha256(canonical_json(clone).encode("utf-8")).hexdigest()


def compute_envelope_hash(env: Envelope) -> str:
    return Envelope.envelope_hash_for(env.to_dict())
