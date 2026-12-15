#!/usr/bin/env python3
"""
Two-Ledger Evidence Store (P1 Authorization Layer)

This module implements the Two-Ledger Evidence Store per P1_AUTHORIZATION_LAYER_SPECS.md.
Separates WHY (authority_decisions) from WHAT (audit_events) for compliance clarity.

ARCHITECTURE:
- authority_decisions table: Records WHY an action was authorized (approver, reason, evidence_hash)
- audit_events table: Records WHAT happened (execution events, status, payload)
- TwoLedgerQueryService: Joins authority evidence with audit events for compliance queries
"""

import json
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any
from enum import Enum


class EventStatus(Enum):
    """Event lifecycle states."""
    PROPOSED = "proposed"
    ALLOWED = "allowed"
    BLOCKED = "blocked"
    EMERGENCY_REVOKED = "emergency_revoked"


@dataclass(frozen=True)
class AuthorityDecision:
    """Records WHY an action was authorized (authority evidence)."""
    id: str  # Primary key
    token_id: str  # Links to authority_tokens table
    service_origin: str  # e.g., "IntakeGateway", "OrinRegulatoryEngine"
    action_path: str  # e.g., "/api/v1/tools/invoke"
    scope_definition: Dict[str, Any]  # Scope details
    decision_result: str  # "allowed" or "blocked"
    reasoning: str  # Human-readable explanation
    approving_entity_id: str  # Who approved (user/role/system)
    approving_entity_type: str  # "user", "role", "system"
    approving_entity_name: str  # Name of approver
    authority_rule_id: str  # Rule ID that was applied
    created_at: datetime
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AuditEvent:
    """Records WHAT happened (execution events)."""
    id: str  # Primary key
    event_type: str  # e.g., "action_executed", "token_consumed", "rule_violated"
    payload: Dict[str, Any]  # Event details
    action_hash: str  # Links to authority_tokens for traceability
    decision_reference: str  # References the authority decision
    status: EventStatus  # Execution status
    timestamp: datetime
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ============================================================
# Two-Ledger Evidence Store Implementation
# ============================================================

class TwoLedgerEvidenceStore:
    """
    Unified evidence store combining OBEXGATE and AgencyOS models.
    
    Implements two separate ledgers:
    1. authority_decisions (WHY) - Authority evidence ledger
    2. audit_events (WHAT) - Audit log ledger
    
    This separation enables clear compliance queries like "why was this authorized?"
    without mixing execution details.
    """
    
    def __init__(self, db_gateway: Any = None):
        """
        Initialize evidence store.
        
        Args:
            db_gateway: Database gateway for persistence (optional for in-memory testing)
        """
        self.db_gateway = db_gateway
        self._authority_decisions: List[AuthorityDecision] = []  # WHY ledger
        self._audit_events: List[AuditEvent] = []  # WHAT ledger
    
    def record_authority_decision(self, authority_decision: AuthorityDecision) -> str:
        """
        Record the authority decision (WHY this was authorized).
        
        This ledger captures the reasoning and approval details.
        
        Args:
            authority_decision: The authority decision to record
            
        Returns:
            The ID of the recorded decision
        """
        self._authority_decisions.append(authority_decision)
        
        if self.db_gateway:
            try:
                # Store in database (implementation depends on gateway)
                decision_data = asdict(authority_decision)
                self.db_gateway.execute(
                    "INSERT INTO authority_decisions "
                    "(token_id, service_origin, action_path, scope_definition, "
                    "decision_result, reasoning, approving_entity_id, "
                    "approving_entity_type, approving_entity_name, "
                    "authority_rule_id, created_at) "
                    "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)",
                    authority_decision.token_id,
                    authority_decision.service_origin,
                    authority_decision.action_path,
                    json.dumps(authority_decision.scope_definition),
                    authority_decision.decision_result,
                    authority_decision.reasoning,
                    authority_decision.approving_entity_id,
                    authority_decision.approving_entity_type,
                    authority_decision.approving_entity_name,
                    authority_decision.authority_rule_id,
                    authority_decision.created_at.isoformat()
                )
            except Exception as e:
                print(f"Failed to store authority decision in DB: {e}")
        
        return authority_decision.id
    
    def record_audit_event(self, audit_event: AuditEvent) -> str:
        """
        Record the execution event (WHAT happened).
        
        This ledger captures all execution events separately from authorization decisions.
        
        Args:
            audit_event: The audit event to record
            
        Returns:
            The ID of the recorded event
        """
        self._audit_events.append(audit_event)
        
        if self.db_gateway:
            try:
                # Store in database (implementation depends on gateway)
                event_data = asdict(audit_event)
                self.db_gateway.execute(
                    "INSERT INTO audit_events "
                    "(event_type, payload, action_hash, decision_reference, "
                    "status, timestamp) "
                    "VALUES ($1, $2, $3, $4, $5, $6)",
                    audit_event.event_type,
                    json.dumps(audit_event.payload),
                    audit_event.action_hash,
                    audit_event.decision_reference,
                    audit_event.status.value,
                    audit_event.timestamp.isoformat()
                )
            except Exception as e:
                print(f"Failed to store audit event in DB: {e}")
        
        return audit_event.id
    
    def get_authority_by_token(self, token_id: str) -> Optional[AuthorityDecision]:
        """
        Get the authority decision for a specific token.
        
        Args:
            token_id: The token ID to look up
            
        Returns:
            AuthorityDecision or None if not found
        """
        for decision in self._authority_decisions:
            if decision.token_id == token_id:
                return decision
        return None
    
    def get_events_for_action(self, action_hash: str) -> List[AuditEvent]:
        """
        Get all audit events for a specific action.
        
        Args:
            action_hash: The SHA256 hash of the action
            
        Returns:
            List of AuditEvent records
        """
        return [
            event for event in self._audit_events
            if event.action_hash == action_hash
        ]
    
    def get_authority_audit_chain(self, action_id: str) -> Dict[str, Any]:
        """
        Get both WHY (authority) and WHAT (audit) for an action.
        
        This enables compliance queries that need to see both the authorization
        reasoning and the execution details in a single query.
        
        Args:
            action_id: The action ID to look up
            
        Returns:
            Combined authority and audit data for the action
        """
        # Find authority decision
        authority_decision = self.get_authority_by_token(action_id)
        
        # Find related audit events
        audit_events = self.get_events_for_action(action_id)
        
        return {
            "authority_decision": asdict(authority_decision) if authority_decision else None,
            "audit_events": [asdict(e) for e in audit_events],
            "action_id": action_id
        }
    
    def mark_event_emergency_revoked(self, event_id: str, halt_event_id: str):
        """
        Mark an event as emergency revoked (kill switch propagation).
        
        Args:
            event_id: The event ID to revoke
            halt_event_id: The halt event that triggered the revocation
        """
        for event in self._audit_events:
            if event.id == event_id:
                event.status = EventStatus.EMERGENCY_REVOKED
                break
        
        if self.db_gateway:
            try:
                self.db_gateway.execute(
                    "UPDATE audit_events SET status = 'emergency_revoked' "
                    ", halt_event_id = $2 WHERE id = $1",
                    event_id, halt_event_id
                )
            except Exception as e:
                print(f"Failed to update emergency revocation in DB: {e}")


# ============================================================
# Example Usage and Testing
# ============================================================

if __name__ == "__main__":
    import json
    
    print("=" * 80)
    print("Two-Ledger Evidence Store - Quick Start Example")
    print("=" * 80)
    
    # Initialize evidence store (in-memory by default)
    store = TwoLedgerEvidenceStore()
    
    # Create and record authority decision (WHY)
    authority_decision = AuthorityDecision(
        id="auth_dec_001",
        token_id="token_12345678-1234-1234-1234-123456789abc",
        service_origin="IntakeGateway",
        action_path="/api/v1/tools/invoke/customer-data",
        scope_definition={
            "action_type": "tool.invoke",
            "resource_pattern": "*.customer.*",
            "permission_level": "write"
        },
        decision_result="allowed",
        reasoning="Action authorized by pi.gemma with write permission on customer data",
        approving_entity_id="user_001",
        approving_entity_type="user",
        approving_entity_name="pi.gemma@example.com",
        authority_rule_id="RULE-TOOL-INVOKE-001",
        created_at=datetime.now(timezone.utc)
    )
    
    print(f"\n1. Recording AUTHORITY DECISION (WHY):")
    print(f"   Token ID: {authority_decision.token_id[:8]}...")
    print(f"   Decision Result: {authority_decision.decision_result}")
    print(f"   Reasoning: {authority_decision.reasoning[:50]}...")
    
    # Record audit event (WHAT)
    audit_event = AuditEvent(
        id="audit_evt_001",
        event_type="action_executed",
        payload={
            "customer_id": "CUST-12345",
            "data_accessed": ["profile", "transactions"],
            "execution_time_ms": 45
        },
        action_hash="a1b2c3d4e5f6...",  # SHA256 of the action
        decision_reference="auth_dec_001",
        status=EventStatus.ALLOWED,
        timestamp=datetime.now(timezone.utc)
    )
    
    print(f"\n2. Recording AUDIT EVENT (WHAT):")
    print(f"   Event Type: {audit_event.event_type}")
    print(f"   Payload: {json.dumps(audit_event.payload, indent=4)[:100]}...")
    print(f"   Status: {audit_event.status.value}")
    
    # Get combined view (for compliance queries)
    print(f"\n3. Querying combined authority + audit chain:")
    chain = store.get_authority_audit_chain("token_12345678-1234-1234-1234-123456789abc")
    print(f"   Authority Decision: {chain['authority_decision']['decision_result'] if chain['authority_decision'] else 'None'}")
    print(f"   Audit Events Count: {len(chain['audit_events'])}")
    
    # Emergency revocation example
    print(f"\n4. Simulating emergency halt propagation...")
    store.mark_event_emergency_revoked("audit_evt_001", "halt_evt_999")
    updated_event = store.get_events_for_action("a1b2c3d4e5f6...")[0]
    print(f"   Event status after emergency halt: {updated_event.status.value}")
    
    print("\n" + "=" * 80)
    print("Two-Ledger Evidence Store demonstration complete!")
    print("=" * 80)
