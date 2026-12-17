# P1 Authorization Layer: Formal Specifications

**Version:** 1.0  
**Date:** 2026-12-12  
**Scope:** Single-Use Token Engine, Human Approval Gates, Two-Ledger Evidence Store  
**Integration Point:** IntakeGatewayService entry point → New Authorization Layer → ORIN Regulatory Engine

---

## Executive Summary

This document defines the **P1 components** for the Hybrid Plugin Architecture that brings VERITAS-style authorization governance to OBEXGATE+AgencyOS. All specifications adhere strictly to auditability requirements and interface contracts defined below.

### Components Overview

| Component | Responsibility | Criticality |
|-----------|---------------|-------------|
| **Single-Use Token Engine** | Create, validate, consume, revoke single-use authorization tokens | P1 - CRITICAL |
| **Human Approval Gate Service** | Check authority level requirements, route to approval workflow | P1 - HIGH |
| **Two-Ledger Evidence Store** | Separate WHY (authority_decisions) from WHAT (audit_events) | P1 - HIGH |

---

## Component 1: Single-Use Token Engine

### Class Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                    IntakeGatewayService                          │
├─────────────────────────────────────────────────────────────────┤
│ + validate_envelope(envelope: AgencyOSMessageEnvelope)          │
│ + check_authority_level(service_origin, action_path, scope)     │
│ + create_governance_event(event_type: str)                      │
│ - gateway_config: GatewayConfiguration                           │
└───────────────────────────────┬─────────────────────────────────┘
                                 │
                    ┌────────────┴────────────┐
                    │                         │
                    ▼                         ▼
┌─────────────────────────────────────────┐  ┌─────────────────────────────────────────┐
│         SingleUseTokenEngine            │  │       HumanApprovalGateService          │
├─────────────────────────────────────────┤  ├─────────────────────────────────────────┤
│ + create_single_use_token(token_data)   │  │ + check_authority_level                │
│ - validate_and_consume(token, action)    │  │ - evaluate_risk_profile                │
│ - revoke_token(token_id)                 │  │ + requires_human_approval             │
│ + get_active_tokens_by_scope()           │  │ + create_pending_approval              │
│ - token_pool: Dict[TokenID, TokenData]   │  │ - authority_config: AuthorityConfig      │
└─────────────────────────────────────────┘  └─────────────────────────────────────────┘
                    │                                      │
                    ▼                                      ▼
┌─────────────────────────────────────────┐  ┌─────────────────────────────────────────┐
│          TwoLedgerEvidenceStore         │  │           ORIN Regulatory Engine        │
├─────────────────────────────────────────┤  ├─────────────────────────────────────────┤
│ + record_authority_decision(decision)   │  │ + assess_admissibility(action)         │
│ - authority_decisions: Table            │  │ + enforce_action(mode, payload)        │
│ + record_audit_event(event)              │  │ + generate_witness_testimony()         │
│ - audit_events: Table                    │  │ + generate_explain_decision()         │
└─────────────────────────────────────────┘  └─────────────────────────────────────────┘

Legend:
+ = Public methods (entry points)
- = Private/protected methods
[] = Database-backed state
```

### UML Class Diagram - Single-Use Token Engine

```mermaid
classDiagram
    class IntakeGatewayService {
        +validate_envelope(envelope: AgencyOSMessageEnvelope): ValidationResult
        +check_authority_level(service_origin: str, action_path: str, scope_definition: Scope): AuthorityCheckResult
        +create_governance_event(event_type: str): EventRecord
        -gateway_config: GatewayConfiguration
    }

    class SingleUseTokenEngine {
        +create_single_use_token(token_data: TokenRequest) -> SingleUseAuthToken
        +validate_and_consume(token: AuthToken, action: ActionRequest) -> ConsumeResult
        +revoke_token(token_id: str): RevokeResult
        +get_active_tokens_by_scope(scope: Scope) -> List[AuthToken]
        -token_pool: Dict[str, TokenData]
        -hash_algorithm: SHA256
    }

    class TwoLedgerEvidenceStore {
        +record_authority_decision(decision_record: AuthorityDecision): DecisionRecordID
        +record_audit_event(event_record: AuditEvent): EventRecordID
        +get_authority_by_token(token_id: str) -> Optional[AuthorityDecision]
        -authority_decisions: Table
        -audit_events: Table
    }

    class SingleUseAuthToken {
        +token_id: str
        +action_hash: str
        +service_origin: str
        +scope_definition: Scope
        +created_at: datetime
        +expires_at: datetime
        +status: TokenStatus (active/consumed/revoked)
    }

    class AuthorityDecision {
        +id: str
        +token_id: str
        +service_origin: str
        +action_path: str
        +scope_definition: Scope
        +decision_result: DecisionResult (allowed/blocked)
        +reasoning: str
        +approving_entity_id: str
        +approving_entity_type: EntityType (user/role/system)
        +approving_entity_name: str
        +authority_rule_id: str
        -created_at: timestamp
    }

    class AuditEvent {
        +id: str
        +event_type: EventCategory
        +payload: JSON
        +action_hash: str
        +decision_reference: str
        +status: EventStatus (proposed/allowed/blocked)
        +timestamp: timestamp
    }

    IntakeGatewayService --> SingleUseTokenEngine : "calls"
    IntakeGatewayService --> HumanApprovalGateService : "calls"
    IntakeGatewayService --> TwoLedgerEvidenceStore : "calls"
    
    SingleUseTokenEngine --|> SingleUseAuthToken : "creates"
    SingleUseTokenEngine --o AuthorityDecision : "records in authority_decisions table"
    TwoLedgerEvidenceStore --o AuditEvent : "records in audit_events table"

    note for SingleUseTokenEngine: "Mandate 1: Cryptographically strong hash (SHA256)"
    note for SingleUseTokenEngine: "Token lifespan: 5 minutes absolute"
    note for SingleUseTokenEngine: "Single-use: immediately invalidate on consume"
    note for SingleUseTokenEngine: "Revoke endpoint: immediate deactivation"
    
    note for TwoLedgerEvidenceStore: "Separates WHY (authority_decisions) from WHAT (audit_events)"
```

### Sequence Diagram - Token Creation & Consumption Flow

```mermaid
sequenceDiagram
    participant Client as AI Agent/External System
    participant IntakeGateway as IntakeGatewayService
    participant TokenEngine as SingleUseTokenEngine
    participant EvidenceStore as TwoLedgerEvidenceStore
    participant ORINRegulatory as ORIN Regulatory Engine
    participant DB as PostgreSQL

    Note over Client,ORINRegulatory: Action Proposal Phase

    Client->>IntakeGateway: POST /v1/admissibility/action {action_request}
    
    activate IntakeGateway
    
    IntakeGateway->>TokenEngine: create_single_use_token(TokenRequest)
    
    activate TokenEngine
    
    Note right of TokenEngine: Mandate 1 - SHA256 Hash Creation<br/>Hash = SHA256(service_origin + action_path + scope_definition)
    
    TokenEngine->>DB: INSERT INTO authority_tokens (action_hash, service_origin, scope_definition,<br/>&nbsp;&nbsp;expires_at, status)<br/>&nbsp;&nbsp;VALUES ($1, $2, $3, $4, 'active')
    
    DB-->>TokenEngine: token_record
    
    TokenEngine->>TokenEngine: generate_secure_token_string()
    
    activate ORINRegulatory
    
    ORINRegulatory->>ORINRegulatory: assess_admissibility(action)
    
    note right of ORINRegulatory: Multi-regulatory check (88 engines × 36 frameworks)
    
    ORINRegulatory-->>IntakeGateway: AssessmentResult(admitted=True)
    
    deactivate ORINRegulatory
    
    IntakeGateway->>EvidenceStore: record_authority_decision(AuthorityDecision)
    
    activate EvidenceStore
    
    evidence_store_note: authority_decisions table (WHY column)<br/>- action_hash, scope_definition<br/>- decision_result, reasoning<br/>- approving_entity_id/type/name
    
    EvidenceStore-->>IntakeGateway: decision_record_id
    
    deactivate EvidenceStore
    
    IntakeGateway->>TokenEngine: return SingleUseAuthToken(token_string)
    
    deactivate TokenEngine
    
    IntakeGateway-->>Client: 200 OK {admission_status: "ADMITTED",<br/>&nbsp;&nbsp;token: "eyJ0eXAiOiJKV1QiLCJhbGc...",<br/>&nbsp;&nbsp;expires_at: "2026-12-12T15:47:00Z"}
    
    deactivate IntakeGateway
    
    Note over Client: Action Execution Phase

    loop For Each Action Attempt
        Client->>IntakeGateway: Execute action with token
        
        activate IntakeGateway
        
        IntakeGateway->>TokenEngine: validate_and_consume(token, action)
        
        activate TokenEngine
        
        TokenEngine->>DB: SELECT * FROM authority_tokens WHERE id = $1
        
        DB-->>TokenEngine: token_record
        
        Note right of TokenEngine: Check expiration (Mandate 1)<br/>Absolute lifespan: 5 minutes
        
        if token_record.expires_at < now then
            TokenEngine->>IntakeGateway: ConsumeResult(status: "EXPIRED")
            
            activate EvidenceStore
            
            EvidenceStore->>EvidenceStore: record_audit_event(AuditEvent{<br/>&nbsp;&nbsp;status: "BLOCKED",<br/>&nbsp;&nbsp;reason: "token_expired"})
            
            deactivate EvidenceStore
            
            IntakeGateway-->>Client: 403 FORBIDDEN {error: "Authorization token expired"}
            
        else if token_record.action_hash != SHA256(action) then
            TokenEngine->>IntakeGateway: ConsumeResult(status: "MISMATCH")
            
            EvidenceStore->>EvidenceStore: record_audit_event(AuditEvent{<br/>&nbsp;&nbsp;status: "BLOCKED",<br/>&nbsp;&nbsp;reason: "action_hash_mismatch"})
            
            IntakeGateway-->>Client: 403 FORBIDDEN {error: "Token bound to different action"}
            
        else if token_record.status == "consumed" then
            TokenEngine->>IntakeGateway: ConsumeResult(status: "CONSUMED")
            
            EvidenceStore->>EvidenceStore: record_audit_event(AuditEvent{<br/>&nbsp;&nbsp;status: "BLOCKED",<br/>&nbsp;&nbsp;reason: "token_already_consumed"})
            
            IntakeGateway-->>Client: 403 FORBIDDEN {error: "Single-use token already used"}
            
        else if token_record.status == "revoked" then
            TokenEngine->>IntakeGateway: ConsumeResult(status: "REVOKED")
            
            EvidenceStore->>EvidenceStore: record_audit_event(AuditEvent{<br/>&nbsp;&nbsp;status: "BLOCKED",<br/>&nbsp;&nbsp;reason: "token_revoked"})
            
            IntakeGateway-->>Client: 403 FORBIDDEN {error: "Token has been revoked"}
            
        else
            TokenEngine->>DB: UPDATE authority_tokens SET status = 'consumed'<br/>&nbsp;&nbsp;WHERE id = $1
            
            DB-->>TokenEngine: update_complete
            
            activate EvidenceStore
            
            EvidenceStore->>EvidenceStore: record_authority_decision(AuthorityDecision{<br/>&nbsp;&nbsp;decision_result: "allowed"})
            
            EvidenceStore->>EvidenceStore: record_audit_event(AuditEvent{<br/>&nbsp;&nbsp;status: "ALLOWED",<br/>&nbsp;&nbsp;payload: action_results})
            
            deactivate EvidenceStore
            
            IntakeGateway-->>Client: 200 OK {action_result: {...}}
            
        end
    end
    
    Note over Client,IntakeGateway: Suspicious Activity Detection
