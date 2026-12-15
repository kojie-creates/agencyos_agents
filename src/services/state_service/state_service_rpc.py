#!/usr/bin/env python3
"""
StateService RPC Interface (ADR-009 Transactional Contract)
Per ADR-015: Fail-Closed Security & Dependency Injection

This module provides the canonical RPC interface for all state transitions:
- update_state: Atomic field updates with evidence capture
- transition_state: Execute pre-defined state machine transitions  
- get_state: Read current state value

Follows ADR-009: State transitions must be atomic and versioned.
"""

import os
import sys
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
import uuid
import json

# Import structured logging configuration
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from src.core.logging_config import get_logger
logger = get_logger("state_service_rpc")


@dataclass
class StateTransitionInput:
    """Strict schema for all incoming state transition requests."""
    
    entity_type: str  # e.g., 'ComplianceRecord', 'AssemblyPlan'
    entity_uuid: str  # The unique ID of the entity instance (string format)
    source_module: str  # Which component triggered the action
    current_state: str  # State before this transition attempt
    proposed_event: str  # The event that occurred
    payload: Optional[Dict[str, Any]] = None  # Data payload associated with transition


@dataclass
class StateTransitionResult:
    """Result of a state transition operation."""
    
    success: bool
    correlation_id: str
    new_state: Optional[str] = None
    version: int = 0
    evidence: List[Dict[str, Any]] = field(default_factory=list)
    error: Optional[str] = None


class StateServiceRPC:
    """
    Canonical State Machine Service (CSMM) RPC Interface.
    
    Acts as the single gatekeeper for all state transitions.
    Implements ADR-009: Transactional Atomicity, Fail-Closed Security.
    """
    
    def __init__(self, db_gateway=None):
        """Initialize StateServiceRPC with database gateway."""
        self.db_gateway = db_gateway
        
        # Transition history tracking
        self.transition_counter = 0
        
        # ADR-009: Version tracking for optimistic concurrency control
        self._version_cache = {}
    
    async def update_state(
        self,
        entity_type: str,
        entity_uuid: str,
        field_path: str,
        new_value: Any,
        correlation_id: Optional[str] = None,
        source_module: str = "unknown"
    ) -> StateTransitionResult:
        """
        Atomic state field update with evidence capture.
        
        Args:
            entity_type: Type of entity (e.g., 'ComplianceRecord')
            entity_uuid: Unique ID of the entity instance
            field_path: Dot-notation path to field (e.g., 'metadata.status')
            new_value: New value for the field
            correlation_id: Trace correlation ID for distributed tracing
            source_module: Component that triggered this update
            
        Returns:
            StateTransitionResult with success status and evidence
            
        Raises:
            ValueError: If entity_type or entity_uuid is missing
            ComplianceValidationError: If state validation fails
        """
        
        # ADR-015: Fail-closed - validate inputs first
        if not entity_type:
            raise ValueError("entity_type is required")
            
        if not entity_uuid:
            raise ValueError("entity_uuid is required")
            
        correlation_id = correlation_id or str(uuid.uuid4())
        
        logger.info(
            f"[UPDATE_STATE] Starting atomic update for {entity_type}/{entity_uuid}",
            extra={
                "correlation_id": correlation_id,
                "entity_type": entity_type,
                "field_path": field_path,
                "source_module": source_module
            }
        )
        
        # Step 1: Validate current state exists (optimistic lock)
        current_version = self._get_cached_version(entity_type, entity_uuid)
        
        if current_version == 0 and not await self.db_gateway.resource_exists(
            f"{entity_type}:{entity_uuid}"
        ):
            logger.warning(
                f"[UPDATE_STATE] Entity {entity_type}/{entity_uuid} does not exist",
                extra={"correlation_id": correlation_id}
            )
            return StateTransitionResult(
                success=False,
                correlation_id=correlation_id,
                error="Entity not found"
            )
        
        # Step 2: Capture evidence before update (ADR-009)
        evidence = await self._capture_evidence(
            entity_type, entity_uuid, field_path, new_value, correlation_id
        )
        
        # Step 3: Perform atomic update via RPC-style operation
        try:
            # Build the update query (using Supabase RPC pattern)
            update_query = f"""
                UPDATE {entity_type.lower()} 
                SET 
                    value = %s,
                    metadata = jsonb_set(metadata::jsonb, '{{"{field_path}"}}', %s),
                    updated_at = now(),
                    version = version + 1
                WHERE type = %s AND id = %s
            """
            
            # Execute update (wrapped in transaction for atomicity)
            result = await self.db_gateway.client.rpc(
                "csmm_update_state_atomic",
                {
                    "entity_type": entity_type,
                    "entity_id": entity_uuid,
                    "field_path": field_path,
                    "new_value": new_value,
                    "current_version": current_version
                }
            )
            
            # Step 4: Commit and return success
            if result.get("success"):
                new_version = result.get("version", current_version + 1)
                
                logger.info(
                    f"[UPDATE_STATE] Success - version {current_version} -> {new_version}",
                    extra={
                        "correlation_id": correlation_id,
                        "old_version": current_version,
                        "new_version": new_version
                    }
                )
                
                return StateTransitionResult(
                    success=True,
                    correlation_id=correlation_id,
                    new_state=result.get("state"),
                    version=new_version,
                    evidence=evidence
                )
            else:
                # Version mismatch - optimistic lock failed
                logger.warning(
                    f"[UPDATE_STATE] Version mismatch - concurrent update detected",
                    extra={
                        "correlation_id": correlation_id,
                        "current_version": current_version,
                        "expected_version": result.get("expected_version")
                    }
                )
                return StateTransitionResult(
                    success=False,
                    correlation_id=correlation_id,
                    error="Concurrent update detected (version mismatch)",
                    version=current_version
                )
                
        except Exception as e:
            logger.error(
                f"[UPDATE_STATE] Failed: {e}",
                extra={
                    "correlation_id": correlation_id,
                    "error": str(e)
                }
            )
            
            # ADR-015: Log violation before failing
            await self.db_gateway.log_violation(
                rule_id="state_update_atomicity",
                message_uuid=uuid.uuid4(),  # Placeholder
                field_name="field_path",
                value=field_path,
                reason=f"Update failed: {e}"
            )
            
            return StateTransitionResult(
                success=False,
                correlation_id=correlation_id,
                error=str(e)
            )
    
    async def transition_state(
        self,
        entity_type: str,
        entity_uuid: str,
        transition_name: str,
        event_payload: Optional[Dict[str, Any]] = None,
        correlation_id: Optional[str] = None,
        source_module: str = "unknown"
    ) -> StateTransitionResult:
        """
        Execute a pre-defined state machine transition.
        
        Args:
            entity_type: Type of entity
            entity_uuid: Unique ID of the entity instance
            transition_name: Name of transition (e.g., 'VALIDATED', 'FAILED_CHECK')
            event_payload: Additional data for the transition
            correlation_id: Trace correlation ID
            source_module: Component triggering transition
            
        Returns:
            StateTransitionResult with new state and evidence
        """
        
        correlation_id = correlation_id or str(uuid.uuid4())
        
        logger.info(
            f"[TRANSITION] Starting state transition {transition_name} for {entity_type}/{entity_uuid}",
            extra={
                "correlation_id": correlation_id,
                "transition_name": transition_name,
                "source_module": source_module
            }
        )
        
        # Get current state
        current_state = await self.get_state(entity_type, entity_uuid)
        
        if not current_state:
            return StateTransitionResult(
                success=False,
                correlation_id=correlation_id,
                error=f"No current state found for {entity_type}/{entity_uuid}"
            )
        
        # Get transition rules from database (ADR-006 governance)
        try:
            rules = await self.db_gateway.fetch_rules(source_module)
            
            # Find matching transition rule
            transition_rule = None
            for rule in rules:
                if rule.get("transition_name") == transition_name:
                    transition_rule = rule
                    break
            
            if not transition_rule:
                raise ValueError(f"No transition rule found for '{transition_name}'")
            
        except Exception as e:
            logger.error(
                f"[TRANSITION] Failed to fetch rules: {e}",
                extra={"correlation_id": correlation_id}
            )
            return StateTransitionResult(
                success=False,
                correlation_id=correlation_id,
                error=f"Rule lookup failed: {e}"
            )
        
        # Execute transition logic
        try:
            new_state = await self._execute_transition_logic(
                current_state=current_state,
                transition_rule=transition_rule,
                event_payload=event_payload
            )
            
            # Capture evidence for the transition
            evidence = await self._capture_evidence(
                entity_type, entity_uuid, "state", new_state, correlation_id
            )
            
            logger.info(
                f"[TRANSITION] Success - {transition_name}: {current_state} -> {new_state}",
                extra={
                    "correlation_id": correlation_id,
                    "from_state": current_state.get("value"),
                    "to_state": new_state
                }
            )
            
            return StateTransitionResult(
                success=True,
                correlation_id=correlation_id,
                new_state=new_state,
                version=current_state.get("version", 0) + 1,
                evidence=evidence
            )
            
        except Exception as e:
            logger.error(
                f"[TRANSITION] Failed to execute transition {transition_name}: {e}",
                extra={
                    "correlation_id": correlation_id,
                    "error": str(e)
                }
            )
            
            # ADR-015: Log violation
            await self.db_gateway.log_violation(
                rule_id=transition_rule.get("rule_id") if transition_rule else "unknown",
                message_uuid=uuid.uuid4(),
                field_name="transition_name",
                value=transition_name,
                reason=f"Transition failed: {e}"
            )
            
            return StateTransitionResult(
                success=False,
                correlation_id=correlation_id,
                error=str(e)
            )
    
    async def get_state(self, entity_type: str, entity_uuid: str) -> Optional[Dict[str, Any]]:
        """
        Read current state value for an entity.
        
        Args:
            entity_type: Type of entity
            entity_uuid: Unique ID of the entity instance
            
        Returns:
            State dict or None if not found
        """
        
        logger.debug(
            f"[GET_STATE] Reading state for {entity_type}/{entity_uuid}",
            extra={
                "entity_type": entity_type,
                "entity_uuid": entity_uuid
            }
        )
        
        try:
            # Build query to fetch state
            query = self.db_gateway.client.table(entity_type.lower()).select("*")
            
            result = await __import__('asyncio').to_thread(query.eq("type", entity_type).eq("id", entity_uuid).execute)
            
            if result.data and len(result.data) > 0:
                state_data = result.data[0]
                
                # Cache for optimistic locking
                self._version_cache[(entity_type, entity_uuid)] = state_data.get("version", 0)
                
                logger.debug(
                    f"[GET_STATE] Found state version {state_data.get('version')}",
                    extra={
                        "correlation_id": getattr(__import__('logging').currentLogger, 'extra', {}).get('correlation_id'),
                        "version": state_data.get("version")
                    }
                )
                
                return {
                    "value": state_data.get("value"),
                    "metadata": state_data.get("metadata", {}),
                    "version": state_data.get("version", 0),
                    "created_at": state_data.get("created_at"),
                    "updated_at": state_data.get("updated_at")
                }
                
        except Exception as e:
            logger.error(
                f"[GET_STATE] Failed to read state: {e}",
                extra={
                    "entity_type": entity_type,
                    "entity_uuid": entity_uuid,
                    "error": str(e)
                }
            )
            
            return None
    
    async def _capture_evidence(
        self,
        entity_type: str,
        entity_uuid: str,
        field_path: str,
        value: Any,
        correlation_id: str
    ) -> List[Dict[str, Any]]:
        """
        Capture evidence for state change (ADR-009 Evidence Store).
        
        Args:
            entity_type: Type of entity
            entity_uuid: Unique ID of the entity instance
            field_path: Field that changed
            value: New value
            correlation_id: Trace correlation ID
            
        Returns:
            List of evidence records
        """
        
        evidence_records = []
        
        try:
            # Create evidence record (ADR-015)
            evidence_record = {
                "entity_type": entity_type,
                "entity_id": entity_uuid,
                "field_path": field_path,
                "value": value,
                "correlation_id": correlation_id,
                "timestamp": datetime.utcnow().isoformat() + "Z"
            }
            
            evidence_records.append(evidence_record)
            
            # Log to database (ADR-009)
            await self.db_gateway.log_violation(  # Reuse log_violation for evidence
                rule_id="evidence_capture",
                message_uuid=uuid.uuid4(),
                field_name="field_path",
                value=field_path,
                reason=f"Evidence captured: {value}"
            )
            
        except Exception as e:
            logger.error(
                f"[EVIDENCE] Failed to capture evidence: {e}",
                extra={"correlation_id": correlation_id}
            )
        
        return evidence_records
    
    def _get_cached_version(self, entity_type: str, entity_uuid: str) -> int:
        """Get cached version for optimistic locking."""
        key = (entity_type, entity_uuid)
        return self._version_cache.get(key, 0)
    
    def invalidate_cache(self, entity_type: str = None, entity_uuid: str = None):
        """Invalidate version cache for an entity or all entities."""
        if entity_type and entity_uuid:
            key = (entity_type, entity_uuid)
            self._version_cache.pop(key, None)
        else:
            self._version_cache.clear()
    
    async def _execute_transition_logic(
        self,
        current_state: Dict[str, Any],
        transition_rule: Dict[str, Any],
        event_payload: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Execute the actual state transition logic.
        
        Args:
            current_state: Current state dict
            transition_rule: Database rule defining the transition
            event_payload: Additional event data
            
        Returns:
            New state value as string
        """
        
        from_state = current_state.get("value")
        transition_name = transition_rule.get("transition_name")
        
        # Simple state machine logic (can be extended with database rules)
        transitions = {
            "VALIDATED": "validated",
            "FAILED_CHECK": "failed",
            "RESTORE": "restored",
            "COMPLETED": "completed",
            "TERMINATED": "terminated"
        }
        
        new_state = transitions.get(transition_name, f"{transition_name.lower()}")
        
        return new_state


# ============================================================
# Entry Point for Container
# ============================================================

def main():
    """Main entry point for StateServiceRPC container."""
    
    import sys
    
    if len(sys.argv) > 1:
        command = sys.argv[1]
        
        if command == "health":
            # Health check endpoint
            print('{"status":"healthy","service":"state_service_rpc"}')
            
        elif command == "update-state":
            # Update state (for testing)
            entity_type = sys.argv[2] if len(sys.argv) > 2 else "ComplianceRecord"
            entity_uuid = sys.argv[3] if len(sys.argv) > 3 else str(uuid.uuid4())
            field_path = sys.argv[4] if len(sys.argv) > 4 else "metadata.status"
            new_value = sys.argv[5] if len(sys.argv) > 5 else "validated"
            
            rpc = StateServiceRPC()
            result = asyncio.run(rpc.update_state(
                entity_type=entity_type,
                entity_uuid=entity_uuid,
                field_path=field_path,
                new_value=new_value
            ))
            
            print(json.dumps({
                "success": result.success,
                "version": result.version,
                "error": result.error
            }))
            
        else:
            print("Usage: python state_service_rpc.py [health|update-state <args>]")
    
    else:
        # Default: health check
        print('{"status":"healthy","service":"state_service_rpc"}')


if __name__ == "__main__":
    import asyncio
    main()
