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
from src.services.tools.AgencyOSMessageEnvelope import (
    AgencyOSMessageEnvelope,
    AgencyOSPayload,
    MessageEnvelope,
)

from src.core.db_gateway import DatabaseGateway
from src.contracts.agencyos_contracts import AgencyOSMessageEnvelope
from src.services.tools.AgencyOSMessageEnvelope import MessageEnvelope, AgencyOSPayload
from src.services.compliance_validator.ComplianceValidator import ComplianceValidator
from src.services.evidence_store.EvidenceStore import EvidenceStore

from src.core.exceptions import StateMachineError


class StateService:
    """
    Service responsible for atomic state transitions following ADR-009 RPC contract.
    Implements the transactional pattern for state mutation with full audit trail.
    """

    def __init__(self, db_gateway: DatabaseGateway, validator=None, evidence_store=None):
        """Initialize StateService with database gateway and optional dependency injection."""
        self.db = db_gateway
        self.validator = validator
        self.evidence_store = evidence_store

    def inject_validator(self, validator):
        """Wire in ComplianceValidator dependency."""
        self.validator = validator

    def inject_evidence(self, evidence_store):
        """Wire in EvidenceStore dependency."""
        self.evidence_store = evidence_store

    async def process_message(
        self, message_envelope: MessageEnvelope, raw_payload: Dict[str, Any]
    ) -> Dict[str, Any]:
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
        if (
            not hasattr(message_envelope.envelope, "from_service")
            or not hasattr(message_envelope.envelope, "correlation_id")
            or not hasattr(message_envelope.envelope, "message_id")
        ):
            raise StateMachineError(
                "Missing envelope metadata",
                details={"required": ["from_service", "correlation_id", "message_id"]},
                message="Envelope must contain from_service, correlation_id, and message_id",
            )

        # STEP 1: Validation Gate (ADR-003)
        print("[STEP 1] Running Compliance Validator...")

        if self.validator:
            try:
                validation_report = await self.validator.validate_message(
                    message_envelope, raw_payload
                )
                if not validation_report.is_compliant:
                    raise StateMachineError(
                        "Compliance validation failed",
                        details={"violations": validation_report.violations},
                        message="Message rejected by compliance rules",
                    )
            except Exception as e:
                raise StateMachineError(
                    "Validator execution failed",
                    details={"error": str(e)},
                    message=f"Validation exception: {e}",
                )

        # STEP 2: Capture Evidence (ADR-004)
        print("[STEP 2] Capturing proof receipt for state transition...")

        if not self.evidence_store:
            raise StateMachineError(
                "EvidenceStore not wired",
                details={"reason": "Service dependency missing"},
                message="StateService must be initialized with EvidenceStore",
            )

        try:
            # Build state diff for evidence capture
            current_state = raw_payload.get("current_state", {})
            proposed_state = raw_payload.get("proposed_state", {})
            state_diff = {
                "entity_type": raw_payload.get("entity_type", "unknown"),
                "entity_id": raw_payload.get("entity_id", "unknown"),
                "current_state_snapshot": current_state,
                "proposed_state_snapshot": proposed_state,
                "correlation_id": message_envelope.envelope.correlation_id,
            }

            placeholder_attachments: List[Any] = []
            proof_receipt = await self.evidence_store.store_evidence(
                source_message_id=message_envelope.envelope.message_id,
                state_diff=state_diff,
                evidence_attachments=placeholder_attachments,
                justification="State transition authorized by successful compliance validation",
            )

        except Exception as e:
            raise StateMachineError(
                "Evidence capture failed",
                details={"error": str(e)},
                message=f"Evidence store error: {e}",
            )

        # STEP 3: State Commitment (CMSM Write & Log)
        print("[STEP 3] Committing new state for entity...")

        new_state = raw_payload.get("proposed_state", {})
        await self._commit_state(message_envelope, new_state, proof_receipt)

        # STEP 4: Finalization
        commit = getattr(self.db, "commit", None)
        if commit is not None:
            commit_result = commit()
            if asyncio.iscoroutine(commit_result):
                await commit_result
        print("\n[SUCCESS] Transaction committed successfully.")
        return {
            "status": "COMPLETED",
            "new_state": new_state,
            "proof_receipt_uuid": proof_receipt.receipt_uuid,
        }

    async def _commit_state(
        self,
        envelope: MessageEnvelope,
        new_state: Dict[str, Any],
        proof_receipt: "ProofReceipt",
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
        payload_data = envelope.payload.payload_data
        entity_id = payload_data.get("entity_id") or "unknown"

        # SQL for UPSERT into canonical_state_machine table
        sql = """
            INSERT INTO canonical_state_machine (entity_type, entity_id, current_state, last_updated,
                triggering_correlation_id, triggering_source_uuid)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (entity_type, entity_id) DO UPDATE SET
                current_state = EXCLUDED.current_state,
                last_updated = EXCLUDED.last_updated,

            RETURNING record_uuid;
        """

        # Execute the UPSERT with parameters (PostgreSQL format)
        await self.db.execute(
            sql,
            entity_type,
            entity_id,
            json.dumps(new_state),
            json.dumps(new_state).get("timestamp", datetime.utcnow().isoformat()),
            envelope.envelope.correlation_id,
            proof_receipt.receipt_uuid,
        )

        # 2. Write to Interaction Log (The Audit Trail)
        log_sql = """
            INSERT INTO interaction_log (
                correlation_id, message_id, from_service, to_service,
                envelope_version, message_content, service_actor, raw_payload
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """
        await self.db.execute(
            log_sql,
            envelope.envelope.correlation_id,
            envelope.envelope.message_id,
            envelope.envelope.from_service,
            envelope.envelope.to_service,
            str(envelope.envelope.envelope_version),
            json.dumps(payload_data),
            "StateService",
            json.dumps({"envelope": str(envelope), "payload": payload_data}),
        )


# ==================================================
# End of StateService.py - ADR-009 Implementation
# ==================================================
