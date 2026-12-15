# ==================================================
# src/contracts/agencyos_contracts.py
# MANDATE: Single Source of Truth for all system data contracts (ADR-006).
# All core components must import structured types from here to ensure consistency.
# ==================================================

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
import uuid # Used for UUID generation in examples

@dataclass(frozen=True)
class AgencyOSMessageEnvelope:
    """
    The canonical, versioned message envelope contract. 
    Defines the mandatory metadata fields for all inter-service communication.
    """
    envelope_version: str = "v1.0"
    message_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    correlation_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    from_service: str = "" # The service/agent sending the message (The 'Who').
    to_service: str = ""   # The intended recipient service.
    created_at: str = field(default_factory=lambda: "NOW()")

@dataclass(frozen=True)
class ValidationReport:
    """The mandatory structured output of the validator."""
    is_compliant: bool
    violations: List[Dict[str, Any]] = field(default_factory=list)
    warnings: List[Dict[str, Any]] = field(default_factory=list)

@dataclass(frozen=True)
class ProofAttachment:
    """Represents an external piece of evidence attached to the proof chain."""
    source_name: str 
    raw_content: str 
    hash_sha256: str # Hash calculated upon ingest

@dataclass(frozen=True)
class ProofReceipt:
    """The immutable output confirming the successful justification of a state change."""
    receipt_uuid: str           # Unique ID for this set of proofs.
    source_message_id: str      # Links back to the original initiating message (interaction_log).
    proof_chain_hash: str       # The cryptographic hash over all inputs, making it immutable.
    justification: str          # Human-readable rationale linking evidence to the law/ADR.
    evidence_attachments: List[ProofAttachment] # All attached proofs and their hashes.

# Add other contracts here (e.g., StateDiffContract, UserIDSchema) as needed.

