"""
AgencyOS Compliance Engine System - Evidence Store Implementation (ADR-004)
Handles immutable proof receipts for state transitions with cryptographic hashing.
"""

import sys
import json
import hashlib
import uuid
from datetime import datetime
from typing import List, Dict, Optional, Any

sys.path.insert(0, ".")

from src.core.db_gateway import DatabaseGateway
from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class ProofAttachment:
    """Represents an external piece of evidence attached to the proof chain."""
    source_name: str  # e.g., 'ExternalAuditReport', 'ManualAttestation'
    raw_content: str
    hash_sha256: str  # Hash calculated upon ingest


@dataclass(frozen=True)
class ProofReceipt:
    """The immutable output confirming the successful justification of a state change."""
    receipt_uuid: str  # Unique ID for this set of proofs.
    source_message_id: str  # Links back to the original initiating message (interaction_log).
    proof_chain_hash: str  # The cryptographic hash over all inputs, making it immutable.
    justification: str  # Human-readable rationale linking evidence to law/ADR.
    evidence_attachments: List[ProofAttachment]  # All attached proofs and their hashes.


class EvidenceStore:
    """
    Manages the creation of ProofReceipts, ensuring that every state change
    is backed by a verifiable chain of evidence (ADR-004).
    """

    def __init__(self, db_gateway: DatabaseGateway):
        """Initializes with a database gateway to interact with the dedicated Evidence Ledger."""
        self.db = db_gateway  # Use the injected gateway dependency

    async def store_evidence(
        self,
        source_message_id: str,
        state_diff: Dict[str, Any],
        evidence_attachments: List[ProofAttachment],
        justification: str,
    ) -> ProofReceipt:
        """
        Performs the core function: hashing and storing the proof chain.

        Args:
            source_message_id: ID of the original message that triggered this state change
            state_diff: The proposed state transition (current -> proposed)
            evidence_attachments: Optional additional proof attachments
            justification: Human-readable rationale for the state transition

        Returns:
            A ProofReceipt object containing the immutable hash and metadata.

        Raises:
            StateMachineError: If evidence cannot be persisted or validation fails
        """
        try:
            # 1. Generate a unique receipt UUID
            receipt_uuid = str(uuid.uuid4())

            # 2. Build the raw data payload for hashing (critical step)
            hashing_data = {
                "source_message_id": source_message_id,
                "state_diff": state_diff,
                "evidence_count": len(evidence_attachments),
                "justification": justification,
            }

            # 3. Calculate the cryptographic proof chain hash (THE IMMUTABILITY GATE)
            hash_input = json.dumps(hashing_data, sort_keys=True).encode("utf-8")
            for attachment in evidence_attachments:
                hash_input += attachment.hash_sha256.encode("utf-8")
            proof_chain_hash = hashlib.sha256(hash_input).hexdigest()

            # 4. Store the record in the Evidence Ledger (DB Write Operation)
            await self._persist_evidence_receipt(
                receipt_uuid,
                source_message_id,
                state_diff,
                proof_chain_hash,
                evidence_attachments,
                justification,
            )

            return ProofReceipt(
                receipt_uuid=receipt_uuid,
                source_message_id=source_message_id,
                proof_chain_hash=proof_chain_hash,
                justification=justification,
                evidence_attachments=evidence_attachments,
            )

        except Exception as e:
            from src.core.exceptions import StateMachineError
            raise StateMachineError(
                "Evidence store persistence failed",
                details={
                    "reason": str(e),
                    "source_message_id": source_message_id,
                },
                message="Cannot persist evidence receipt without compromising ACID guarantees",
            )

    async def _persist_evidence_receipt(
        self,
        receipt_uuid: str,
        source_message_id: str,
        state_diff: Dict[str, Any],
        proof_chain_hash: str,
        attachments: List[ProofAttachment],
        justification: str,
    ):
        """DB Write for persisting the Evidence Receipt in the dedicated ledger."""
        print(f"DEBUG: Persisting evidence receipt to Evidence Ledger: {receipt_uuid}")

        # 5. Store the evidence record in database
        insert_sql = """
            INSERT INTO evidence_ledger (
                receipt_uuid, source_message_id, state_diff, proof_chain_hash,
                justification, created_at, version
            ) VALUES (%s, %s, %s, %s, %s, NOW(), %s)
            ON CONFLICT (receipt_uuid) DO UPDATE SET
                proof_chain_hash = EXCLUDED.proof_chain_hash,
                state_diff = EXCLUDED.state_diff,
                justification = COALESCE(EXCLUDED.justification, evidence_ledger.justification)
            RETURNING record_uuid;
        """

        # Build JSON for state_diff (handle nested structures if needed)
        state_diff_json = json.dumps(state_diff, default=str)

        # Execute the insert/update
        await self.db.execute(
            insert_sql,
            receipt_uuid,
            source_message_id,
            state_diff_json,
            proof_chain_hash,
            justification,
            1,  # version
        )

        print(f"✅ Evidence receipt persisted: {receipt_uuid}")


# ==================================================
# End of EvidenceStore.py - ADR-004 Implementation
# ==================================================
