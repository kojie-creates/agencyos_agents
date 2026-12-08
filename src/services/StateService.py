"""
AgencyOS Compliance Engine System - State Service Implementation (ADR-009)
Handles atomic state transitions with compliance validation and evidence capture.
"""

import asyncio
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

# Import the necessary interface
from src.core.db_gateway import DatabaseGateway
from src.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope, AgencyOSPayload, MessageEnvelope
from src.core.exceptions import StateMachineError, GatewayConnectionError, ComplianceValidationError


class StateService:
    """
    Service responsible for atomic state transitions following ADR-009 RPC contract.
    Implements the transactional pattern for state mutation with full audit trail.
    """

    def __init__(self, db_gateway: DatabaseGateway):
        """Initialize StateService with database gateway."""
        self.db = db_gateway
        self.validator = None
        self.evidence_store = None

    def inject_validator(self, validator):
        """Wire in ComplianceValidator dependency."""
        self.validator = validator

    def inject_evidence(self, evidence_store):
        """Wire in EvidenceStore dependency."""
        self.evidence_store = evidence_store

    async def process_message(self, message_envelope: MessageEnvelope, raw_payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main entry point for processing incoming messages per ADR-009 contract.
        
        Args:
            message_envelope: The complete message envelope from MessageBusClient
            raw_payload: The domain-specific payload data to process
            
        Returns:
            Processing result with status, new_state, and proof_receipt_uuid
            
        Raises:
            StateMachineError: If validation fails or transaction cannot be committed
        """
        # STEP 0: Validate message structure
        if not hasattr(message_envelope, 'from_service') or \
           not hasattr(message_envelope, 'correlation_id') or \
           not hasattr(message_envelope, 'message_id'):
            raise StateMachineError(
                "Missing envelope metadata",
                details={"required": ["from_service", "correlation_id", "message_id"]},
                message="Envelope must contain from_service, correlation_id, and message_id"
            )

        # Begin transaction for atomic operations (ADR-009)
        await self.db.begin_transaction()

        try:
            # STEP 1: Validation Gate (ADR-003)
            print("[STEP 1] Running Compliance Validator...")
            
            if self.validator:
                validation_report = await self.validator.validate_message(message_envelope, raw_payload)

            if not validation_report.is_compliant:
                violations_str = "; ".join(v["detail"] for v in validation_report.violations)
                warnings_str = f"; warn: {validation_report.warnings[0]}" if validation_report.warnings else ""
                raise ComplianceValidationError(f"Compliance check failed{warnings_str}: {violations_str}")

            # STEP 2: Capture Evidence (ADR-004)
            print("[STEP 2] Capturing proof receipt for state transition...")
            
            if not self.evidence_store:
                raise StateMachineError(
                    "EvidenceStore not wired",
                    details={"reason": "Service dependency missing"},
                    message="StateService must be initialized with EvidenceStore"
                )
            
            current_state = raw_payload.get("current_state", {})
            proposed_state = raw_payload.get("proposed_state", {})
            state_diff = {
                "entity_type": raw_payload.get("entity_type", "unknown"),
                "entity_id": raw_payload.get("entity_id", "unknown"),
                "current_state_snapshot": current_state,
                "proposed_state_snapshot": proposed_state,
                "correlation_id": message_envelope.correlation_id,
            }

            placeholder_attachments: List[Any] = []
            proof_receipt = await self.evidence_store.store_evidence(
                source_message_id=message_envelope.message_id,
                state_diff=state_diff,
                evidence_attachments=placeholder_attachments,
                justification="State transition authorized by successful compliance validation"
            )

            # STEP 3: State Commitment (CMSM Write & Log)
            print("[STEP 3] Committing new state for entity...")

            new_state = raw_payload.get("proposed_state", {})
            await self._commit_state(message_envelope, new_state, proof_receipt)

            # STEP 4: Finalization
            await self.db.commit_transaction()
            print("\n[SUCCESS] Transaction committed successfully.")
            return {
                "status": "COMPLETED",
                "new_state": new_state,
                "proof_receipt_uuid": proof_receipt.receipt_uuid
            }
        except Exception as e:
            # Rollback transaction on any error (ADR-009 ACID guarantee)
            print("\n[ERROR] Transaction rolled back due to exception")
            await self.db.rollback()
            raise

    async def _commit_state(
        self,
        envelope: MessageEnvelope,
        new_state: Dict[str, Any],
        proof_receipt: 'ProofReceipt'
    ):
        """
        Handles the atomic writes to CMSM and interaction_log.
        
        Args:
            envelope: The incoming message envelope with metadata
            new_state: The proposed state update from raw payload
            proof_receipt: Evidence store proof for this transition
        """
        print("--- DB WRITE: Updating canonical state and logging event ---")

        entity_type = "user"  # Default type; can be configured per message
        entity_id = envelope.message_content.get("entity_id") or "unknown"
        
        # SQL for UPSERT into canonical_state_machine table
        sql = """
            INSERT INTO canonical_state_machine (entity_type, entity_id, current_state, last_updated, 
                triggering_correlation_id, triggering_source_uuid)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (entity_type, entity_id) DO UPDATE SET
                current_state = EXCLUDED.current_state,
                last_updated = EXCLUDED.last_updated,
                triggering_correlation_id = COALESCE(EXCLUDED.triggering_correlation_id, canonical_state_machine.triggering_correlation_id),
                triggering_source_uuid = COALESCE(EXCLUDED.triggering_source_uuid, canonical_state_machine.triggering_source_uuid)
            RETURNING record_uuid;
        """

        # Execute the UPSERT with parameters (PostgreSQL format)
        await self.db.execute(sql,
            entity_type,
            entity_id,
            json.dumps(new_state),
            new_state.get("timestamp", datetime.utcnow().isoformat()),
            envelope.correlation_id,
            proof_receipt.receipt_uuid
        )

        # 2. Write to Interaction Log (The Audit Trail)
        log_sql = """
            INSERT INTO interaction_log (
                correlation_id, message_id, from_service, to_service, 
                envelope_version, message_content, service_actor, raw_payload
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """
        await self.db.execute(log_sql,
            envelope.correlation_id,
            envelope.message_id,
            envelope.from_service,
            envelope.to_service,
            envelope.envelope_version,
            json.dumps(envelope.message_content),
            "StateService",
            json.dumps(new_state)  # Use new_state instead of nested envelope object
        )


# ==================================================
# End of StateService.py - ADR-009 Implementation
# ==================================================
