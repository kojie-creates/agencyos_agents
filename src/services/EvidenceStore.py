# ==================================================
# src/services/EvidenceStore.py
# MANDATE: Implements the mechanism for capturing immutable proof (ADR-004).
# This service is responsible for generating a cryptographically verifiable receipt 
# that justifies any proposed state transition before it can be committed.
# ==================================================

import sys
sys.path.insert(0, '.')
from src.core.db_gateway import DatabaseGateway # Import the necessary interface
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
import json
import hashlib
import uuid

# Assuming existence of a contract module containing these definitions:
# from contracts import AgencyOSMessageEnvelope 


# --- CONTRACT DEFINITIONS (Simplified for file structure) ---

@dataclass(frozen=True)
class ProofAttachment:
    """Represents an external piece of evidence attached to the proof chain."""
    source_name: str # e.g., 'ExternalAuditReport', 'ManualAttestation'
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

# --- SERVICE CLASS ---

class EvidenceStore:
    """
    Manages the creation of ProofReceipts, ensuring that every state change 
    is backed by a verifiable chain of evidence.
    """
    def __init__(self, db_gateway: DatabaseGateway):
        """Initializes with a database gateway to interact with the dedicated ledger."""
        self.db = db_gateway # Use the injected gateway dependency

    async def store_evidence(self, source_message_id: str, state_diff: Dict[str, Any], evidence_attachments: List[ProofAttachment], justification: str) -> ProofReceipt:
        """
        Performs the core function: hashing and storing the proof chain.
        ... (docstring content unchanged) ...

        Returns:
            A ProofReceipt object containing the immutable hash.
        """
        # 1. Generate a unique receipt UUID
        receipt_uuid = str(uuid.uuid4())
        
        # 2. Build the raw data payload for hashing (critical step)
        hashing_data = {
            "source_message_id": source_message_id,
            "state_diff": state_diff,
            "evidence_count": len(evidence_attachments),
            "justification": justification
        }

        # 3. Calculate the cryptographic proof chain hash (THE IMMUTABILITY GATE)
        hash_input = json.dumps(hashing_data, sort_keys=True).encode('utf-8') + b"".join([att.hash_sha256.encode('utf-8') for att in evidence_attachments])
        proof_chain_hash = hashlib.sha256(hash_input).hexdigest()

        # 4. Store the record in the Evidence Ledger (DB Write Operation)
        await self._persist_evidence_receipt(receipt_uuid, source_message_id, proof_chain_hash, evidence_attachments, justification)
        
        return ProofReceipt(
            receipt_uuid=receipt_uuid, 
            source_message_id=source_message_id, 
            proof_chain_hash=proof_chain_hash, 
            justification=justification, 
            evidence_attachments=evidence_attachments
        )

    async def _persist_evidence_receipt(self, receipt_uuid: str, source_message_id: str, proof_chain_hash: str, attachments: List[ProofAttachment], justification: str):
        """DB Write placeholder for persisting the Evidence Receipt and its dependencies."""
        print("DEBUG: Persisting evidence receipt to the dedicated Evidence Ledger.")
        # TODO: Use the gateway's persistence method here instead of direct DB calls.
        await self.db.log_violation(receipt_uuid, source_message_id, "N/A", proof_chain_hash, "Proof chain created successfully.")

# ==================================================
# End of EvidenceStore.py
# ==================================================