# Phase 2: Proving Transaction Path — Requirements

**Date:** December 10, 2026 @ 15:04 UTC  
**Session ID:** m00001-m00256  
**Status:** ⏳ In Progress

---

## Executive Summary

Phase 2 focuses on **proving the transaction path** — validating that every message results in exactly one durable state change, with complete audit trails and atomicity guarantees.

### Phase 2 Objectives (per Independent Reviews)

Per consolidated NO-GO decision (`ADR_INDEPENDENT_REVIEWS_CONSOLIDATED.md`), we must:

1. ✅ Define canonical envelope/payload schema + versioning policy
2. ✅ Require validator/evidence store at construction (fail closed)
3. ✅ Implement durable evidence storage + real transaction/outbox boundary
4. ✅ Define idempotency, retry/backoff, poison-message handling, DLQ routing
5. ✅ Prove: One message in → one durable state change

---

## Current Implementation Review

### StateService (src/services/state_service/StateService.py)

| Component | Status | Notes |
|-----------|--------|-------|
| Transactional pattern | ✅ Implemented | Uses `begin_transaction`/`commit_transaction`/`rollback` |
| Validation gate | ✅ Present | Calls `ComplianceValidator.validate_message()` |
| Evidence store | ⚠️ Partial | Uses EvidenceStore but needs durable storage |
| Audit logging | ✅ Present | Writes to `interaction_log` table |

### EvidenceStore (src/services/evidence_store/EvidenceStore.py)

| Component | Status | Notes |
|-----------|--------|-------|
| Proof chain hash | ✅ Implemented | SHA256 over hashing_data + attachments |
| Persistence | ⚠️ Placeholder | Uses `log_violation` stub instead of durable storage |
| Ledger table | ❌ Missing | No dedicated Evidence Ledger table defined |

---

## Phase 2 Requirements

### R1: Durable Evidence Storage

**Requirement:** Evidence receipts must be stored in a dedicated ledger table.

**Current State:**
```python
# EvidenceStore._persist_evidence_receipt() uses log_violation stub
log_violation = getattr(self.db, "log_violation", None)
if callable(log_violation):
    result = log_violation(...)  # Placeholder!
```

**Fix Required:**
1. Define `evidence_ledger` table schema in database migration
2. Implement durable storage using `execute()` or gateway's persistence method

---

### R2: Canonical Envelope/Payload Schema

**Requirement:** All messages must conform to a canonical schema with versioning.

**Current State:** Uses `AgencyOSMessageEnvelope` but needs formal versioning.

**Fix Required:**
1. Define schema version field in envelope metadata
2. Create migration path for existing messages
3. Add schema validation layer before processing

---

### R3: Idempotency & Retry Patterns

**Requirement:** System must handle retries without duplicate state changes.

**Current State:** No idempotency tracking visible.

**Fix Required:**
1. Add `processing_state` column to transaction log table (pending/committed/rejected)
2. Check `processing_state` before reprocessing message
3. Implement backoff strategy for transient failures

---

### R4: Dead Letter Queue (DLQ) Routing

**Requirement:** Failed messages must be routed to DLQ after N retries.

**Current State:** No DLQ routing logic visible.

**Fix Required:**
1. Define `dead_letter_queue` table or queue channel
2. Add retry counter and max-retry threshold
3. Implement poison-message detection

---

### R5: Transaction Proof Path (Core)

**Requirement:** Prove atomicity of the full transaction path.

**Current State:** Uses database transactions but not verified end-to-end.

**Fix Required:** Integration tests validating:
- One message → one state change
- Rollback on any failure (validation, evidence store, or state write)
- Idempotency key prevents duplicate processing

---

## Test Strategy (Phase 2)

### Test Cases to Implement

| Test Case | Description | Priority |
|-----------|-------------|----------|
| **TC1: Successful Transaction Path** | Message → Validation → Evidence Store → State Commit → Success | 🔴 Critical |
| **TC2: Validation Failure Rollback** | Invalid message → Rejection → No state change | 🟠 High |
| **TC3: Evidence Store Failure Rollback** | Validation passes → Evidence store fails → Rollback | 🟠 High |
| **TC4: State Write Failure Rollback** | First two succeed → State write fails → Full rollback | 🔴 Critical |
| **TC5: Idempotency Prevention** | Re-send same message → No duplicate state change | 🟡 Medium |
| **TC6: DLQ Routing** | Message exceeds retry threshold → Routes to DLQ | 🟡 Medium |

---

## Implementation Priority

### Phase 2A (Current Focus): Transaction Atomicity Tests

1. Define `evidence_ledger` table migration script
2. Create integration test environment with PostgreSQL + RabbitMQ
3. Implement TC1-TC4 (core atomicity tests)
4. Validate rollback behavior for each failure mode

### Phase 2B: Supporting Features

1. Add idempotency tracking (`processing_state` column)
2. Implement DLQ routing logic
3. Define canonical envelope schema with versioning

---

## Database Schema Updates Required

### Evidence Ledger Table

```sql
CREATE TABLE evidence_ledger (
    receipt_uuid       VARCHAR(64) PRIMARY KEY,
    source_message_id  VARCHAR(255) NOT NULL,
    state_diff         JSONB NOT NULL,
    proof_chain_hash   CHAR(64) NOT NULL,
    justification      TEXT NOT NULL,
    created_at         TIMESTAMPTZ DEFAULT NOW(),
    version            INTEGER DEFAULT 1
);

CREATE INDEX idx_evidence_ledger_source ON evidence_ledger(source_message_id);
CREATE INDEX idx_evidence_ledger_hash ON evidence_ledger(proof_chain_hash);
```

### Transaction Log Table (for Idempotency)

```sql
ALTER TABLE interaction_log ADD COLUMN processing_state VARCHAR(32) DEFAULT NULL;
ALTER TABLE interaction_log ADD COLUMN retry_count INTEGER DEFAULT 0;
-- Add unique constraint for idempotency key if needed
CREATE UNIQUE INDEX idx_interaction_idempotent ON interaction_log(correlation_id, message_id, processing_state);
```

---

## References

- ADR-009: `memory/ADR_DESIGN/ADR-009-state-service-transactional-pattern-final.md`
- ADR-003: Validation gate requirements
- ADR-004: Evidence store interface
- Independent review: `independent_review/ADR_INDEPENDENT_REVIEWS_CONSOLIDATED.md`

---

**Status:** Phase 2 Requirements Document Created. Proceeding to implementation and testing.