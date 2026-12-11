"""continuity.provenance.ai_generation -- re-export of runtime.decision_artifact.claim_provenance (WQ-UNI-3359).

AI-generation + claim provenance surface: origin/support/discourse/
generation-category enums + prompt + claim provenance records +
ingestion-gate resolver + claim-text hashing + record factory. Surface
re-exported verbatim; no behavior duplication.

Source:
- ``runtime/decision_artifact/claim_provenance.py``
"""
from __future__ import annotations

from src.protocols.runtime.decision_artifact.claim_provenance import (  # noqa: F401
    ClaimOrigin,
    ClaimSupportStatus,
    DiscourseSourceType,
    DiscourseVerificationState,
    GenerationProvenanceCategory,
    PromptProvenanceRecord,
    DiscourseSourceMetadata,
    ClaimProvenanceRecord,
    HIGH_RISK_INSUFFICIENT_ORIGINS,
    EVIDENCE_ORIGIN_BRIDGE,
    INGESTION_GATE_PASSING,
    INGESTION_GATE_BLOCKING,
    is_long_form_source_backed,
    resolve_ingestion_gate,
    hash_claim_text,
    make_claim_record,
)

__all__ = [
    "ClaimOrigin",
    "ClaimSupportStatus",
    "DiscourseSourceType",
    "DiscourseVerificationState",
    "GenerationProvenanceCategory",
    "PromptProvenanceRecord",
    "DiscourseSourceMetadata",
    "ClaimProvenanceRecord",
    "HIGH_RISK_INSUFFICIENT_ORIGINS",
    "EVIDENCE_ORIGIN_BRIDGE",
    "INGESTION_GATE_PASSING",
    "INGESTION_GATE_BLOCKING",
    "is_long_form_source_backed",
    "resolve_ingestion_gate",
    "hash_claim_text",
    "make_claim_record",
]
