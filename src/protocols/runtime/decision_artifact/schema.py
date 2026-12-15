"""
Canonical Decision Artifact schema — WQ-291.

Frozen dataclass representing a self-contained, cryptographically verifiable
decision artifact generated at the moment of governance decision.

Design authority: WQ-291 architect structural design.

Extends: WQ-UNI-T14 — EU AI Act article registry via
``register_eu_ai_act_articles()`` for populating ``rule_set`` and
``framework_mapping_reference`` fields.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


# ---------------------------------------------------------------------------
# Trust constants (WQ-293)
# ---------------------------------------------------------------------------

ALGORITHM = "Ed25519"
SIGNING_AUTHORITY = "orin-system"
CURRENT_KEY_ID = "orin-decision-artifact-key-2026"


# ---------------------------------------------------------------------------
# CanonicalDecisionArtifact
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CanonicalDecisionArtifact:
    """
    Self-contained integrity boundary for a single governance decision.

    Produced at the moment of governance decision. Contains full decision
    context and cryptographic integrity proof. Tampering invalidates signature.

    Fields (per WQ-291 architect design):
        decision_id:        UUID4 string, globally unique per decision
        timestamp:           ISO8601 UTC, set at artifact generation time
        input_hash:          SHA-256 hex of raw inputs (inputs never stored raw)
        rule_set:            Snapshot of active rule versions at decision time
        trace_hash:          SHA-256 hex of the causal trace for this decision
        decision:            Final decision outcome (pass | block | error | degrade)
        execution_metadata:  Runtime context at decision time (host, git_sha, etc.)
        artifact_metadata:    Extra metadata (artifact version, generator info, key_id)
        issuer_id:           Identifier of the signing authority (WQ-293)
        key_id:              Identifier of the signing key used for this artifact (WQ-293)
        algorithm:           Signing algorithm ("Ed25519")
        signature:           Hex-encoded Ed25519 signature over canonical bytes

    Non-design constraints (per WQ-291 constraints):
        - Raw sensitive inputs are never stored (only their hash)
        - Artifacts are not reconstructed from logs
        - No external systems required for verification
        - Backward compatible with existing event log schema
    """

    decision_id: str
    timestamp: str
    input_hash: str
    rule_set: tuple[dict[str, str], ...]   # (rule_id, version) pairs
    trace_hash: str
    decision: str
    execution_metadata: dict[str, Any]
    artifact_metadata: dict[str, Any]
    issuer_id: str
    key_id: str
    algorithm: str
    signature: str
    # WQ-304: optional framework mapping reference — populated at artifact
    # generation time from FrameworkMappingValidationStore APPROVED records.
    # Enables auditor to trace: framework -> policy -> rule -> decision.
    # None when no mapping has been validated for any rule in rule_set.
    framework_mapping_reference: dict[str, Any] | None = None
    # WQ-UNI-492: optional document references for client evidence documents.
    # Key: field_id (EVF field the document was bound to).
    # Value: {object_key, sha256, content_type, size, filename}.
    # None when no documents are associated with this decision.
    # Included in canonical bytes for tamper-evident document references.
    document_refs: dict[str, Any] | None = None
    # WQ-319: optional tip hash of the per-rule evaluation chain for this
    # decision. None when no chain was captured. When populated, enables
    # step-by-step reconstruction of rule evaluation order and outcomes.
    evaluation_chain_tip: str | None = None
    # WQ-323: artifact schema version. NOT part of canonical bytes — existing
    # Ed25519 signatures remain valid across migrations.
    # WQ-UNI-492: bumped to "1.1" with addition of document_refs field.
    schema_version: str = "1.1"

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        d = {
            "decision_id": self.decision_id,
            "timestamp": self.timestamp,
            "input_hash": self.input_hash,
            "rule_set": list(self.rule_set),
            "trace_hash": self.trace_hash,
            "decision": self.decision,
            "execution_metadata": dict(self.execution_metadata),
            "artifact_metadata": dict(self.artifact_metadata),
            "issuer_id": self.issuer_id,
            "key_id": self.key_id,
            "algorithm": self.algorithm,
            "signature": self.signature,
            "framework_mapping_reference": self.framework_mapping_reference,
            "document_refs": self.document_refs,
            "evaluation_chain_tip": self.evaluation_chain_tip,
            "schema_version": self.schema_version,
        }
        return d

    @property
    def is_signed(self) -> bool:
        """True when signature is present and non-empty."""
        return bool(self.signature)

    def for_export(self) -> dict[str, Any]:
        """
        Return an export-ready dict with computed integrity fields.

        Includes a content_hash for external verification without signature check.
        """
        d = self.to_dict()
        d["content_hash"] = compute_artifact_content_hash(self.to_dict())
        return d


# ---------------------------------------------------------------------------
# Canonical bytes construction (for signing)
# ---------------------------------------------------------------------------

def build_canonical_artifact_bytes(
    decision_id: str,
    timestamp: str,
    input_hash: str,
    rule_set: tuple[dict[str, str], ...],
    trace_hash: str,
    decision: str,
    execution_metadata: dict[str, Any],
    artifact_metadata: dict[str, Any],
    issuer_id: str,
    key_id: str,
    algorithm: str,
    evaluation_chain_tip: str | None = None,
    document_refs: dict[str, Any] | None = None,
) -> bytes:
    """
    Compute the canonical byte string over which Ed25519 signature is computed.

    Per WQ-291 architect design §canonical-bytes:
      - Fields appear in declaration order (matching WQ-239 §2.3 for consistency)
      - Each field terminated by a single newline
      - rule_set serialized as JSON-sorted array of {rule_id, version} objects
      - execution_metadata and artifact_metadata sorted by JSON canonicalization

    Args:
        decision_id:          UUID4 string
        timestamp:            ISO8601 UTC string
        input_hash:            SHA-256 hex of hashed inputs
        rule_set:              Tuple of {rule_id, version} dicts
        trace_hash:            SHA-256 hex of causal trace
        decision:              Decision outcome string
        execution_metadata:    Arbitrary dict
        artifact_metadata:     Arbitrary dict (must contain generator field)
        issuer_id:             Signing authority identifier (WQ-293)
        key_id:                Signing key identifier (WQ-293)
        algorithm:             Signing algorithm string
        evaluation_chain_tip:  Optional tip hash of evaluation chain (WQ-319)
        document_refs:         Optional dict of document references (WQ-UNI-492)

    Returns:
        UTF-8 encoded canonical byte string.
    """
    rule_set_json = json.dumps(list(rule_set), sort_keys=True, ensure_ascii=True)
    exec_meta = json.dumps(execution_metadata, sort_keys=True, ensure_ascii=True)
    art_meta = json.dumps(artifact_metadata, sort_keys=True, ensure_ascii=True)
    doc_refs_str = json.dumps(document_refs, sort_keys=True, ensure_ascii=True) if document_refs else ""

    parts = [
        f"{decision_id}\n",
        f"{timestamp}\n",
        f"{input_hash}\n",
        f"{rule_set_json}\n",
        f"{trace_hash}\n",
        f"{decision}\n",
        f"{exec_meta}\n",
        f"{art_meta}\n",
        f"{issuer_id}\n",
        f"{key_id}\n",
        f"{algorithm}\n",
        f"{evaluation_chain_tip or ''}\n",
    ]
    if doc_refs_str:
        parts.append(f"{doc_refs_str}\n")
    return "".join(parts).encode("utf-8")


# ---------------------------------------------------------------------------
# Content hash computation
# ---------------------------------------------------------------------------

def compute_artifact_content_hash(artifact_dict: dict[str, Any]) -> str:
    """
    Compute SHA-256 content hash over an artifact dict.

    Used for external verification where signature may not be available.

    Args:
        artifact_dict: Dict representation of CanonicalDecisionArtifact.

    Returns:
        Lowercase hex SHA-256 digest.
    """
    # Remove signature for content hash computation (signature is integrity
    # proof, not content — computing hash including signature would be circular)
    content = {k: v for k, v in artifact_dict.items() if k != "signature"}
    canonical = json.dumps(content, sort_keys=True, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def compute_input_hash(raw_inputs: dict[str, Any]) -> str:
    """
    Compute SHA-256 hash of raw inputs.

    Per WQ-291 constraint: raw sensitive inputs are never stored — only their hash.

    Args:
        raw_inputs: Arbitrary input dict.

    Returns:
        Lowercase hex SHA-256 digest.
    """
    canonical = json.dumps(raw_inputs, sort_keys=True, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def compute_trace_hash(trace_records: list[dict[str, Any]]) -> str:
    """
    Compute SHA-256 hash of causal trace records.

    Per WQ-291: trace_hash links the artifact to the causal trace without
    storing raw trace data.

    Args:
        trace_records: List of trace event dicts.

    Returns:
        Lowercase hex SHA-256 digest.
    """
    canonical_records = [
        json.dumps(rec, sort_keys=True, ensure_ascii=True).encode("utf-8")
        for rec in trace_records
    ]
    separator = b"\x00"
    return hashlib.sha256(separator.join(canonical_records)).hexdigest()


def generate_decision_id() -> str:
    """Generate a new UUID v4 for a decision artifact."""
    return str(uuid.uuid4())


def generate_timestamp() -> str:
    """Return current UTC timestamp in ISO8601 format."""
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# EU AI Act article registry (WQ-UNI-T14)
# ---------------------------------------------------------------------------

EU_AI_ACT_RULES: dict[str, dict[str, str]] = {
    "art4": {
        "name": "AI Literacy",
        "version": "1.0",
        "jurisdiction": "EU",
    },
    "art10": {
        "name": "Training Data and Data Governance",
        "version": "1.0",
        "jurisdiction": "EU",
    },
    "art11": {
        "name": "Technical Documentation",
        "version": "1.0",
        "jurisdiction": "EU",
    },
    "art12": {
        "name": "Record Keeping and Logging",
        "version": "1.0",
        "jurisdiction": "EU",
    },
    "art13": {
        "name": "Transparency and Provision of Information",
        "version": "1.0",
        "jurisdiction": "EU",
    },
    "art15": {
        "name": "Accuracy, Robustness and Cybersecurity",
        "version": "1.0",
        "jurisdiction": "EU",
    },
    "art26": {
        "name": "Deployer Obligations",
        "version": "1.0",
        "jurisdiction": "EU",
    },
}


def register_eu_ai_act_articles() -> tuple[list[dict[str, str]], dict[str, dict[str, str]]]:
    """
    Register EU AI Act article rules for decision artifact consumption.

    Returns a (rule_set, framework_mapping_reference) tuple suitable for
    populating CanonicalDecisionArtifact fields.

    rule_set entries are ``{"rule_id": ..., "version": ...}`` dicts.
    framework_mapping_reference maps article_id to ``{name, version, jurisdiction}``.

    The returned rule_set may be concatenated with existing rule tuples::

        existing_rules = artifact.rule_set
        eu_rules, mapping = register_eu_ai_act_articles()
        combined = existing_rules + tuple({"rule_id": r["rule_id"], "version": r["version"]}
                                          for r in eu_rules)
    """
    rule_set: list[dict[str, str]] = []
    for article_id, meta in EU_AI_ACT_RULES.items():
        rule_set.append({"rule_id": article_id, "version": meta["version"]})

    framework_mapping_reference: dict[str, dict[str, str]] = {
        article_id: {
            "name": meta["name"],
            "version": meta["version"],
            "jurisdiction": meta["jurisdiction"],
        }
        for article_id, meta in EU_AI_ACT_RULES.items()
    }

    return rule_set, framework_mapping_reference