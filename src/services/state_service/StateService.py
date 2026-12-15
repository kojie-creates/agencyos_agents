"""
AgencyOS Compliance Engine System - State Service Implementation (ADR-009)
Handles atomic state transitions with compliance validation and evidence capture.

Phase 3C: Canonical Envelope Versioning Added
"""

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

# Import the necessary interface
from src.core.db_gateway import DatabaseGateway
from src.services.tools.AgencyOSMessageEnvelope import (
    AgencyOSMessageEnvelope,
    AgencyOSPayload,
    MessageEnvelope,
)
from src.core.exceptions import (
    StateMachineError,
    GatewayConnectionError,
    ComplianceValidationError,
)


# ==================================================
# Envelope Schema Validation (Phase 3C - Implementation)
# ==================================================

class EnvelopeValidationError(Exception):
    """Raised when an envelope fails schema validation."""
    
    def __init__(self, version: str, errors: List[str]):
        self.version = version
        self.errors = errors
        super().__init__(f"Envelope {version} validation failed: {', '.join(errors)}")


class EnvelopeSchemaValidator:
    """Validates message envelopes against their canonical schema versions."""
    
    DEFAULT_VERSION = "v1"
    
    def __init__(self):
        self.validators: Dict[str, Any] = {
            "v1": EnvelopeSchemaV1(),
        }
    
    def validate(self, envelope: Dict[str, Any], version: str = None) -> tuple[bool, List[str]]:
        """Validate an envelope against its canonical schema."""
        if version is None:
            version = self.DEFAULT_VERSION
        
        if version not in self.validators:
            return False, [f"Unknown envelope version: {version}. Available versions: v1"]
        
        validator = self.validators[version]
        is_valid, errors = validator.validate(envelope)
        
        return is_valid, errors
    
    def validate_envelope_metadata(
        self,
        envelope: Dict[str, Any],
        version: str = None
    ) -> tuple[bool, List[str]]:
        """Validate core envelope metadata (always required across all versions)."""
        core_required = ["from_service", "correlation_id", "message_id"]
        
        missing = [field for field in core_required if field not in envelope]
        
        if missing:
            return False, [f"Missing core envelope fields: {', '.join(missing)}"]
        
        # Type checks
        if not isinstance(envelope.get("from_service", None), str):
            return False, ["'from_service' must be a string"]
        
        if not isinstance(envelope.get("correlation_id", None), str):
            return False, ["'correlation_id' must be a string"]
        
        if not isinstance(envelope.get("message_id", None), str):
            return False, ["'message_id' must be a string"]
        
        return True, []


class EnvelopeSchemaV1:
    """Version 1 Envelope Schema (Current Default)."""
    
    def __init__(self):
        self.required_fields = ["from_service", "correlation_id", "message_id"]
        self.optional_fields = [
            "entity_type", "entity_id", "message_content", "payload_type", 
            "envelope_version", "triggering_correlation_id", "timestamp"
        ]
    
    def validate(self, envelope: Dict[str, Any]) -> tuple[bool, List[str]]:
        errors = []
        
        for field in self.required_fields:
            if field not in envelope or envelope.get(field) is None:
                errors.append(f"Missing required field: {field}")
        
        if "message_content" in envelope and envelope.get("message_content") is not None:
            if not isinstance(envelope["message_content"], dict):
                errors.append("'message_content' must be a dictionary")
        
        return len(errors) == 0, errors


class EnvelopeSchemaV2:
    """Version 2 Envelope Schema (Future - backward compatible with v1)."""
    
    def __init__(self):
        self.required_fields = ["from_service", "correlation_id", "message_id"]
        # Inherited from v1
        self.optional_fields_v1 = [
            "entity_type", "entity_id", "message_content", "payload_type", 
            "envelope_version", "triggering_correlation_id", "timestamp"
        ]
        # New optional fields for v2
        self.new_optional_fields = ["retry_count", "source_channel", "processing_priority"]
    
    def validate(self, envelope: Dict[str, Any]) -> tuple[bool, List[str]]:
        """v2 is backward compatible with v1 - same validation."""
        return EnvelopeSchemaV1().validate(envelope)


# ==================================================
# StateService Implementation (Phases 1-3)
# ==================================================

class StateService:
    """
    Service responsible for atomic state transitions following ADR-009 RPC contract.
    Implements the transactional pattern for state mutation with full audit trail.

    Phase 3C: Canonical Envelope Versioning Support
    """

    def __init__(self, db_gateway: DatabaseGateway):
        """Initialize StateService with database gateway."""
        self.db = db_gateway
        self.validator = None
        self.evidence_store = None
        # Phase 3C: Envelope schema validator for versioning support
        self.envelope_validator = EnvelopeSchemaValidator()

    def inject_validator(self, validator):
        """Wire in ComplianceValidator dependency."""
        self.validator = validator

    @property
    def is_validator_wired(self) -> bool:
        """Check if compliance validator is wired (ADR-015 fail-closed)."""
        return self.validator is not None

    def inject_evidence(self, evidence_store):
        """Wire in EvidenceStore dependency."""
        self.evidence_store = evidence_store

    async def process_message(
        self, message_envelope: MessageEnvelope, raw_payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Main entry point for processing incoming messages per ADR-009 contract.
        
        Implements idempotency tracking (Phase 3) and envelope versioning (Phase 3C).
        """
        # STEP 0: Validate message structure (ADR-009 compliance)
        if (
            not hasattr(message_envelope, "from_service")
            or not hasattr(message_envelope, "correlation_id")
            or not hasattr(message_envelope, "message_id")
        ):
            raise ComplianceValidationError(
                ["Envelope missing required metadata: from_service, correlation_id, message_id"],
                source="structure_validation"
            )

        # Phase 3C: Envelope Schema Validation (New Layer)
        print("[STEP -SCHEMA-] Validating envelope schema...")
        
        # Get envelope version from metadata or default to v1
        envelope_version = getattr(message_envelope, "envelope_version", None) or self.envelope_validator.DEFAULT_VERSION
        
        # Validate core envelope metadata (all versions)
        is_valid, errors = self.envelope_validator.validate_envelope_metadata(
            message_envelope.__dict__,
            envelope_version
        )
        
        if not is_valid:
            raise ComplianceValidationError(errors, source="schema_validation")

        # Idempotency Check (Phase 3)
        idempotency_key = f"{getattr(message_envelope, 'correlation_id')}:{getattr(message_envelope, 'message_id')}"
        idempotency_status = await self._check_processing_state(
            message_envelope,
            idempotency_key,
            getattr(message_envelope, "from_service"),
        )

        # STEP 0.5: Handle already processed messages
        if idempotency_status == "completed":
            print(f"[IDEMPOTENCY] Message already completed for {idempotency_key}")
            return {
                "status": "ALREADY_COMPLETED",
                "message_id": getattr(message_envelope, "message_id"),
                "correlation_id": getattr(message_envelope, "correlation_id"),
            }
        elif idempotency_status == "processing":
            print(f"[IDEMPOTENCY] Message currently processing for {idempotency_key}")
            raise StateMachineError(
                "Message already being processed",
                details={"correlation_id": getattr(message_envelope, "correlation_id")},
                message="Preventing duplicate processing to maintain idempotency guarantees",
            )

        # Begin transaction for atomic operations (ADR-009)
        await getattr(self.db, "begin_transaction")()

        try:
            # STEP 1: Validation Gate (ADR-003)
            print("[STEP 1] Running Compliance Validator...")

            if not self.validator:
                # Fail-closed (ADR-015): no validator wired → state transition MUST FAIL.
                raise StateMachineError(
                    "Compliance validator not wired",
                    details={"reason": "Service dependency missing"},
                    message="StateService must be initialized with a ComplianceValidator",
                )
            validation_report = await self.validator.validate_message(
                message_envelope, raw_payload
            )

            if not validation_report.is_compliant:
                raise ComplianceValidationError(validation_report.violations)

            # STEP 2: Capture Evidence (ADR-004)
            print("[STEP 2] Capturing proof receipt for state transition...")

            if not self.evidence_store:
                raise StateMachineError(
                    "EvidenceStore not wired",
                    details={"reason": "Service dependency missing"},
                    message="StateService must be initialized with EvidenceStore",
                )

            current_state = raw_payload.get("current_state", {})
            proposed_state = raw_payload.get("proposed_state", {})
            state_diff = {
                "entity_type": raw_payload.get("entity_type", "unknown"),
                "entity_id": raw_payload.get("entity_id", "unknown"),
                "current_state_snapshot": current_state,
                "proposed_state_snapshot": proposed_state,
                "correlation_id": getattr(message_envelope, "correlation_id"),
            }

            placeholder_attachments: List[Any] = []
            proof_receipt = await self.evidence_store.store_evidence(
                source_message_id=getattr(message_envelope, "message_id"),
                state_diff=state_diff,
                evidence_attachments=placeholder_attachments,
                justification="State transition authorized by successful compliance validation",
            )

            # STEP 3: State Commitment (CMSM Write & Log)
            print("[STEP 3] Committing new state for entity...")

            new_state = raw_payload.get("proposed_state", {})
            await self._commit_state(message_envelope, new_state, proof_receipt)

            # STEP 4: Finalization
            print("[FINALIZATION] Committing transaction...")
            
            # Update idempotency state to completed
            await self._update_processing_state(
                message_envelope,
                idempotency_key,
                "completed",
            )
            
            await getattr(self.db, "commit_transaction")()
            print("[SUCCESS] Transaction committed successfully.")
            return {
                "status": "COMPLETED",
                "new_state": new_state,
                "proof_receipt_uuid": proof_receipt.receipt_uuid,
            }
        except Exception as e:
            # Rollback transaction on any error (ADR-009 ACID guarantee)
            print(f"\n[ERROR] Transaction failed: {type(e).__name__}")
            
            try:
                await getattr(self.db, "rollback")()
                
                # Update state to rejected
                await self._update_processing_state(
                    message_envelope,
                    idempotency_key,
                    "rejected",
                )
            except Exception as rollback_error:
                print(f"[ERROR] Failed to update processing state: {rollback_error}")
                raise
            
            raise

    async def _check_processing_state(
        self,
        message_envelope: MessageEnvelope,
        idempotency_key: str,
        from_service: str,
    ) -> str:
        """Check processing state for idempotency tracking (Phase 3)."""
        entity_type = getattr(message_envelope, "entity_type", "unknown")
        entity_id = getattr(message_envelope, "entity_id", None)
        if not entity_id:
            entity_id = getattr(message_envelope, "message_content", {}).get("entity_id", "unknown")

        check_sql = """
            SELECT 
                correlation_id, message_id, processing_state, retry_count,
                triggering_source_uuid as proof_receipt_uuid
            FROM interaction_log
            WHERE correlation_id = %s AND message_id = %s
            LIMIT 1
        """

        results = await getattr(self.db, "execute_one", lambda sql, *params: None)(
            check_sql,
            idempotency_key,
            getattr(message_envelope, "message_id"),
        )

        if not results:
            return "not_found"

        current_state = results.get("processing_state")
        retry_count = results.get("retry_count", 0)
        max_retries = 3

        print(f"[IDEMPOTENCY] Processing state for {idempotency_key}: {current_state} (retry: {retry_count})")

        if current_state == "pending":
            return "processing"
        elif current_state == "completed":
            return "completed"
        elif current_state == "rejected":
            if retry_count < max_retries:
                print(f"[IDEMPOTENCY] Retryable: {idempotency_key} at retry {retry_count}")
                return "can_retry"
            else:
                # Route to DLQ after max retries
                raise StateMachineError(
                    "Message routed to DLQ",
                    details={
                        "correlation_id": getattr(message_envelope, "correlation_id"),
                        "message_id": getattr(message_envelope, "message_id"),
                        "retry_count": retry_count,
                        "max_retries": max_retries,
                    },
                    message=f"Message {idempotency_key} exceeded max retries ({max_retries}), routing to Dead Letter Queue",
                )
        elif current_state == "not_found":
            return "not_found"

        return "unknown"

    async def _update_processing_state(
        self,
        message_envelope: MessageEnvelope,
        idempotency_key: str,
        new_state: str,
        retry_count: int = None,
    ):
        """Update processing state for idempotency tracking (Phase 3)."""
        entity_type = getattr(message_envelope, "entity_type", "unknown")
        entity_id = getattr(message_envelope, "message_content", {}).get("entity_id", "unknown")
        correlation_id = getattr(message_envelope, "correlation_id")
        message_id = getattr(message_envelope, "message_id")

        update_sql = """
            UPDATE interaction_log
            SET processing_state = %s,
                retry_count = COALESCE((SELECT MAX(retry_count) FROM interaction_log 
                                       WHERE correlation_id = %s AND message_id = %s), %s)
            WHERE correlation_id = %s AND message_id = %s
        """

        await getattr(self.db, "execute")(update_sql,
                                         new_state,
                                         correlation_id,
                                         message_id,
                                         retry_count or 0,
                                         correlation_id,
                                         message_id)

        print(f"[IDEMPOTENCY] Updated processing state to: {new_state}")

    async def _commit_state(
        self,
        envelope: MessageEnvelope,
        new_state: Dict[str, Any],
        proof_receipt: Any,
    ):
        """Handles the atomic writes to CMSM and interaction_log (Phase 2)."""
        print("--- DB WRITE: Updating canonical state and logging event ---")

        entity_type = "user"  # Default type; can be configured per message
        message_content = getattr(envelope, "message_content", {})
        entity_id = (
            message_content.get("entity_id")
            if isinstance(message_content, dict)
            else None
        )
        entity_id = entity_id or "unknown"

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

        await getattr(self.db, "execute")(
            sql,
            entity_type,
            entity_id,
            json.dumps(new_state),
            new_state.get("timestamp", datetime.now(timezone.utc).isoformat()),
            getattr(envelope, "correlation_id"),
            proof_receipt.receipt_uuid,
        )

        # 2. Write to Interaction Log (The Audit Trail)
        log_sql = """
            INSERT INTO interaction_log (
                correlation_id, message_id, from_service, to_service,
                envelope_version, message_content, service_actor, raw_payload
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """
        await getattr(self.db, "execute")(
            log_sql,
            getattr(envelope, "correlation_id"),
            getattr(envelope, "message_id"),
            getattr(envelope, "from_service", None),
            getattr(envelope, "to_service", None),
            getattr(envelope, "envelope_version", None) or "v1",
            json.dumps(message_content),
            "StateService",
            json.dumps(new_state),
        )


if __name__ == "__main__":
    # Test the schema validator
    envelope = {
        "from_service": "state-service",
        "correlation_id": "corr-001",
        "message_id": "msg-001"
    }
    
    is_valid, errors = EnvelopeSchemaValidator().validate(envelope)
    print(f"Envelope validation: {'PASSED' if is_valid else 'FAILED'}")
    if errors:
        print(f"Errors: {errors}")

