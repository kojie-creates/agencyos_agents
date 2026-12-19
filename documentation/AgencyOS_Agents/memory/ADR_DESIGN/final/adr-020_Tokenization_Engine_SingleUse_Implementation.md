---
name: ADR-20
title: Tokenization_Engine_Singleuse_Implementation
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-020: Single-Use Token Engine Implementation

**Status:** Accepted
**Date:** 2026-12-13  
**Version:** 1.0  
**Author:** pi.gemma (P1 Authorization Layer)  
**Scope:** P1 Critical - VERITAS-style authorization capabilities  

---

## 📋 Executive Summary

This ADR documents the implementation of a **Single-Use Token Engine** for the OBEXGATE+AgencyOS hybrid platform, providing VERITAS-style authorization capabilities including:

- Bind-time single-use authorization tokens (prevents replay attacks)
- SHA256 hash binding to exact actions (prevents action substitution)
- 5-minute absolute token lifespan (limits exposure window)
- Immediate invalidation on consumption (single-use property)
- Revocation endpoint for compromised credentials

---

## 🎯 Problem Statement

### Context

The OBEXGATE+AgencyOS hybrid platform currently evaluates actions through multi-regulatory engines but lacks VERITAS OS's core differentiator: **bind-time single-use authorization tokens**.

**Current State (Pre-P1):**
- Multi-regulatory engines evaluate each action
- No single-use token model exists
- Actions can proceed through all 88 engines without consuming a unique authorization artifact
- Exception authority chain provides override capability but not single-use binding

### Gap Analysis

From `VERITAS_Gap_Analysis_OBEXGATE_AGENCYOS.md`:

| Capability | VERITAS OS | OBEXGATE+AgencyOS | Gap Status |
|------------|------------|-------------------|------------|
| Single-Use Execution Tokens | ✅ Bind-time single-use authorization tokens | ❌ No single-use token model | **MISSING** |
| Human Approval Gates | ✅ Explicit approval gate per action | ⚠️ Exception authority chain (4-role workflow) | **PARTIAL** |
| Authority Evidence Model | ✅ Separate WHY from WHAT ledgers | ❌ Merged evidence store | **MISSING** |
| Credential + Target Binding | ✅ Explicit credential/target binding | ❌ No credential binding layer | **MISSING** |

---

## 🎨 Architecture Decision

### Decision: Implement Single-Use Token Engine with Two-Ledger Evidence Store

**Rationale:**

1. **VERITAS Alignment** - Adopt VERITAS's single-use token model as core differentiator
2. **Minimal Impact** - Plugin architecture allows adding authorization layer without full redesign
3. **Compliance Clarity** - Two-separate ledgers enable clear "why was this authorized" queries
4. **Security-First** - SHA256 binding prevents replay and substitution attacks

### Design Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                      Single-Use Token Engine                     │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │                   SingleUseTokenEngine                      │ │
│  ├────────────────────────────────────────────────────────────┤ │
│  │ + create_single_use_token(token_request)                   │ │
│  │ - validate_and_consume(token, action)                      │ │
│  │ - revoke_token(token)                                       │ │
│  │ - get_active_tokens_by_scope(scope)                        │ │
│  └────────────────────────────────────────────────────────────┘ │
│                          │                                       │
│          ┌───────────────┴───────────────┐                      │
│          │                                │                      │
│          ▼                                ▼                      │
│  ┌──────────────────────────────┐  ┌──────────────────────────┐  │
│  │   authority_tokens (WHY)     │  │   authority_decisions    │  │
│  │   - SHA256 hash binding      │  │   - Authorization        │  │
│  │   - 5-min expiry             │  │     reasoning            │  │
│  │   - Single-use flag          │  └──────────────────────────┘  │
│  └──────────────────────────────┘                                 │
│                                                                 │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │              TwoLedgerEvidenceStore                         │ │
│  ├────────────────────────────────────────────────────────────┤ │
│  │ + record_authority_decision(decision)                       │ │
│  │ + record_audit_event(event)                                 │ │
│  │ - get_authority_by_token(token_id)                          │ │
│  │ - get_events_for_action(action_hash)                        │ │
│  │ - get_authority_audit_chain(action_id)                      │ │
│  └────────────────────────────────────────────────────────────┘ │
│                                                                 │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │         IntakeGatewayService (Entry Point)                 │ │
│  ├────────────────────────────────────────────────────────────┤ │
│  │ + create_authorization_token(request)                      │ │
│  │ + consume_authorization_token(request)                      │ │
│  │ + revoke_authorization_token(request)                       │ │
│  │ + record_authority_decision(decision)                       │ │
│  │ + record_audit_event(event)                                 │ │
│  └────────────────────────────────────────────────────────────┘ │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## 🔑 Key Mandates (P1 Authorization Layer Specs)

### Mandate 1: Cryptographically Strong Hash (SHA256)

**Requirement:** Token must bind to EXACT action via SHA256 hash.

**Implementation:**
```python
hash_input = f"{actor_id}:{action_path}:{json.dumps(scope_definition, sort_keys=True)}"
action_hash = hashlib.sha256(hash_input.encode()).hexdigest()
```

**Security Property:** Prevents action substitution attacks - token bound to exact action path.

### Mandate 2: Token Lifespan (5 Minutes Absolute)

**Requirement:** Tokens expire after absolute 5-minute window from creation.

**Implementation:**
```python
expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)
```

**Security Property:** Limits exposure window even if token is intercepted.

### Mandate 3: Single-Use Property (Immediate Invalidation)

**Requirement:** Token must be immediately invalidated after successful consumption.

**Implementation:**
```python
# Mark as consumed immediately
self._update_token_status(token, TokenStatus.CONSUMED)
```

**Security Property:** Prevents replay attacks - token can only be used once.

### Mandate 4: Revocation Endpoint (Immediate Deactivation)

**Requirement:** Support immediate revocation for compromised credentials.

**Implementation:**
```python
def revoke_token(self, token: SingleUseAuthToken) -> RevokeResult:
    # Mark as revoked immediately
    self._update_token_status(token, TokenStatus.REVOKED)
```

**Security Property:** Enables proactive revocation when actor is compromised.

---

## 📊 Database Schema

### authority_tokens Table

```sql
CREATE TABLE authority_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    action_hash VARCHAR(64) NOT NULL,  -- SHA256 of action (Mandate 1)
    actor_id VARCHAR(255) NOT NULL,
    scope JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,  -- MANDATE 2: 5 min from creation
    status VARCHAR(32) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'consumed', 'revoked', 'expired'))
);

CREATE INDEX idx_authority_tokens_actor ON authority_tokens(actor_id);
CREATE INDEX idx_authority_tokens_expires ON authority_tokens(expires_at);
CREATE INDEX idx_authority_tokens_status ON authority_tokens(status);
```

### authority_decisions Table (WHY Ledger)

```sql
CREATE TABLE authority_decisions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    token_id UUID REFERENCES authority_tokens(id),
    service_origin VARCHAR(255),  -- e.g., "IntakeGateway", "OrinRegulatoryEngine"
    action_path VARCHAR(500),
    scope_definition JSONB,
    decision_result VARCHAR(32) CHECK (decision_result IN ('allowed', 'blocked')),
    reasoning TEXT,  -- Human-readable explanation
    approving_entity_id VARCHAR(255),
    approving_entity_type VARCHAR(50) CHECK (approving_entity_type IN ('user', 'role', 'system')),
    approving_entity_name VARCHAR(255),
    authority_rule_id VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_authority_decisions_token ON authority_decisions(token_id);
CREATE INDEX idx_authority_decisions_origin ON authority_decisions(service_origin);
```

### audit_events Table (WHAT Ledger)

```sql
CREATE TABLE audit_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_type VARCHAR(100),  -- "action_executed", "token_consumed", etc.
    payload JSONB,
    action_hash VARCHAR(64) REFERENCES authority_tokens(action_hash),
    decision_reference UUID REFERENCES authority_decisions(id),
    status VARCHAR(32),  -- "ALLOWED", "BLOCKED", "EMERGENCY_REVOKED"
    timestamp TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_audit_events_action ON audit_events(action_hash);
CREATE INDEX idx_audit_events_decision ON audit_events(decision_reference);
```

---

## 🔌 API Endpoints (IntakeGatewayService)

### 1. Create Authorization Token

**Endpoint:** `POST /v1/authorization/token`

**Request:**
```json
{
    "authorization": {
        "endpoint": "create",
        "actor_id": "pi.gemma@example.com",
        "action_path": "/api/v1/tools/invoke/customer-data",
        "scope": {
            "action_type": "tool.invoke",
            "resource_pattern": "*.customer.*",
            "permission_level": "write"
        }
    }
}
```

**Response:**
```json
{
    "status": "SUCCESS",
    "token_id": "12345678-abcd-1234-abcd-123456789abc",
    "token_string": "uuid:signature_hex",
    "expires_at": "2026-12-13T05:45:32.123Z",
    "action_hash": "a1b2c3d4e5f6...",
    "scope": {...}
}
```

### 2. Consume Authorization Token

**Endpoint:** `POST /v1/authorization/consume`

**Request:**
```json
{
    "authorization": {
        "endpoint": "consume",
        "token_string": "uuid:signature_hex",
        "actor_id": "pi.gemma@example.com",
        "action_path": "/api/v1/tools/invoke/customer-data",
        "scope": {...}
    }
}
```

**Response (Success):**
```json
{
    "status": "AUTHORIZED",
    "result": "Token successfully consumed and action authorized",
    "token_id": "12345678-abcd-1234-abcd-123456789abc",
    "expires_at": "2026-12-13T05:45:32.123Z"
}
```

**Response (Single-Use Violation):**
```json
{
    "status": "CONSUMED",
    "error_code": "TOKEN_CONSUMED",
    "details": "Token already consumed - single-use violated"
}
```

### 3. Revoke Authorization Token

**Endpoint:** `POST /v1/authorization/revoke`

**Request:**
```json
{
    "authorization": {
        "endpoint": "revoke",
        "token_string": "uuid:signature_hex"
    }
}
```

**Response:**
```json
{
    "status": "SUCCESS",
    "token_id": "12345678-abcd-1234-abcd-123456789abc",
    "revoked_at": "2026-12-13T05:30:15.456Z",
    "reason": "Token immediately deactivated"
}
```

---

## 🧪 Testing Strategy

### Unit Tests Included in Implementation

Each implementation file includes comprehensive examples in the `if __name__ == "__main__":` block.

**Token Engine Tests:**
- [x] Token creation with SHA256 hash binding
- [x] Token consumption and immediate invalidation
- [x] Action mismatch detection (hash validation)
- [x] Token expiration handling
- [x] Token revocation functionality

**Evidence Store Tests:**
- [x] Authority decision recording (WHY)
- [x] Audit event recording (WHAT)
- [x] Combined authority+audit chain retrieval
- [x] Emergency halt propagation to events

### Integration Test Plan

1. **Token Lifecycle Test**
   - Create token → Consume once → Attempt reuse (fail) → Revoke → Verify status

2. **Action Hash Binding Test**
   - Create token for action A → Attempt with action B (mismatch error)

3. **Expiration Test**
   - Create token → Wait 6 minutes → Attempt consume (expired error)

4. **Revocation Test**
   - Create token → Revoke immediately → Attempt consume (revoked error)

---

## 🔒 Security Considerations

### Attack Vectors Mitigated

| Attack Type | Mitigation Mechanism | Location |
|-------------|---------------------|----------|
| **Replay Attack** | Single-use invalidation on consume | Mandate 3 |
| **Action Substitution** | SHA256 hash binding to exact action | Mandate 1 |
| **Credential Reuse** | Token binds to specific actor + action | Architecture |
| **Token Interception** | 5-minute absolute expiry | Mandate 2 |
| **Compromised Actor** | Immediate revocation endpoint | Mandate 4 |

### Threat Model

**Primary Threat:** Unauthorized replay of authorization tokens.

**Mitigation Strategy:**
1. SHA256 hash prevents action substitution
2. Single-use property prevents replay after consumption
3. Short lifespan limits exposure window
4. Revocation supports proactive response to compromise

---

## 📊 Performance Characteristics

| Operation | Complexity | Notes |
|-----------|-----------|-------|
| Token Creation | O(1) | In-memory hash map |
| Token Consumption | O(n) | n = active tokens (typically < 100) |
| Token Revocation | O(n) | Can be optimized with indexes |
| Evidence Queries | O(log n) | Indexed by token_id, action_hash |

**Scaling Considerations:**
- In-memory pool suitable for < 10,000 concurrent tokens
- Production deployment should use database-backed store (migration 004)
- Indexes on `expires_at` and `status` enable efficient cleanup

---

## 🔄 Migration Path

### Existing Evidence Store Handling

**Current State:** Single `evidence_store.jsonl` file containing all evidence.

**Post-Migration:** Two separate tables with clear separation:
- `authority_decisions` - WHY (authorization reasoning)
- `audit_events` - WHAT (execution events)

**Migration Script:** To be created in Step 3, converting existing JSONL data to two-table structure.

### Backward Compatibility

- Existing compliance validators continue to function
- New authorization layer is additive (not replacement)
- Migration can be performed incrementally

---

## 📝 Related Documents

| Document | Relationship |
|----------|-------------|
| `P1_AUTHORIZATION_LAYER_SPECS.md` | Original specifications |
| `VERITAS_Gap_Analysis_OBEXGATE_AGENCYOS.md` | Gap analysis motivating this ADR |
| `OBEXGATE_INTEGRATION_DESIGN.md` | Overall integration architecture |
| `deployment_summary_report_1422-12-11-2026.md` | Deployment context |

---

## ✅ Implementation Status

### Completed (Step 1):

- [x] Single-Use Token Engine module (`src/auth/token_engine.py`)
- [x] Two-Ledger Evidence Store module (`src/auth/two_ledger_evidence_store.py`)
- [x] Database migration script (`src/migrations/004_add_authorization_layer_tables.py`)
- [x] IntakeGatewayService integration (`src/services/intake_gateway/IntakeGatewayService.py`)
- [x] Unit tests in implementation files
- [x] Documentation (this ADR + implementation report)

### Remaining Steps:

- [ ] Step 2: Human Approval Gate Service
- [ ] Step 3: Production database migration and evidence store conversion
- [ ] Step 4: Credential Target Binding Layer
- [ ] Step 5: Deployment configuration updates

---

## 🚀 Next Actions

1. **Code Review** - Review implementation against this ADR before deployment
2. **Step 2 Implementation** - Human Approval Gate Service for privileged operations
3. **Database Migration** - Execute migration 004 on production Supabase
4. **Integration Testing** - End-to-end authorization flow tests
5. **Documentation Update** - Reflect new authorization layer in system docs

---

**Approved By:** pi.gemma (P1 Authorization Layer Team)  
**Date Approved:** 2026-12-13  
**Review Date:** 2027-01-13 (Quarterly security review)  

---

*Generated: 2026-12-13 | ADR-020 Single-Use Token Engine Implementation*
