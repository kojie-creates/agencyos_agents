# Phase 2 Implementation Plan — Proving Transaction Path

**Date:** December 10, 2026 @ 15:05 UTC  
**Session ID:** m00001-m00268  
**Status:** ⏳ Starting Implementation

---

## Overview

Phase 2 implements the missing pieces for transactional atomicity and creates integration tests to prove:
- One message → one durable state change
- Rollback on any failure (validation, evidence, or state write)
- Complete audit trail with proof receipts

---

## Implementation Tasks

### Task 2.1: Database Schema Updates (Phase 2A)

**File:** `src/migrations/002_add_evidence_ledger_and_transaction_log.py`

**Tasks:**
1. Create `evidence_ledger` table for durable evidence storage
2. Add `processing_state`, `retry_count` columns to `interaction_log` for idempotency
3. Create indexes for query performance
4. Write migration script with rollback capability

**Status:** ⏳ Pending

---

### Task 2.2: Evidence Store Implementation (Phase 2A)

**File:** `src/services/evidence_store/EvidenceStore.py`

**Tasks:**
1. Replace `log_violation` stub with durable storage using database gateway
2. Add transaction support to evidence store operations
3. Ensure proof receipt is written atomically within main transaction

**Status:** ⏳ Pending

---

### Task 2.3: Integration Test Environment (Phase 2A)

**File:** `tests/integration/test_transactional_atomicity.py`

**Tasks:**
1. Setup test fixtures with RabbitMQ + PostgreSQL containers
2. Implement test cases TC1-TC4 (core atomicity tests)
3. Create mock gateway that supports transaction boundaries

**Status:** ⏳ Pending

---

### Task 2.4: Idempotency & DLQ Support (Phase 2B)

**Tasks:**
1. Add `processing_state` column with unique index for idempotency
2. Implement retry logic in message processing pipeline
3. Define dead letter queue routing (RabbitMQ DLQ exchange/channel)
4. Add poison-message detection thresholds

**Status:** 🟢 Phase 3 (after core atomicity verified)

---

## Database Schema Definition

### Evidence Ledger Table

```sql
CREATE TABLE IF NOT EXISTS evidence_ledger (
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
CREATE INDEX idx_evidence_ledger_created ON evidence_ledger(created_at DESC);
```

### Transaction Log Enhancements

```sql
-- Add idempotency tracking to existing interaction_log table
ALTER TABLE interaction_log 
    ADD COLUMN IF NOT EXISTS processing_state VARCHAR(32) DEFAULT NULL;
    
ALTER TABLE interaction_log
    ADD COLUMN IF NOT EXISTS retry_count INTEGER DEFAULT 0;
    
-- Unique index for idempotency key (correlation_id + message_id + state)
CREATE UNIQUE INDEX idx_interaction_idempotent 
    ON interaction_log(correlation_id, processing_state);

-- Index for query optimization
CREATE INDEX idx_interaction_retry_count ON interaction_log(retry_count DESC);
```

---

## Test Cases (Core Atomicity)

| Test Case | Description | Expected Behavior |
|-----------|-------------|-------------------|
| **TC1: Full Success Path** | Valid message → validation passes → evidence stored → state updated | SUCCESS with proof_receipt_uuid and new_state |
| **TC2: Validation Failure Rollback** | Invalid payload → validation fails | TRANSACTION_ROLLED_BACK, no state change, no evidence |
| **TC3: Evidence Store Failure Rollback** | Validation passes → evidence store fails | TRANSACTION_ROLLED_BACK, no state change |
| **TC4: State Write Failure Rollback** | First two succeed → state write fails | TRANSACTION_ROLLED_BACK, no partial writes |

---

## Execution Order

1. **Step 1:** Create database migration script (Task 2.1)
2. **Step 2:** Update EvidenceStore to use durable storage (Task 2.2)  
3. **Step 3:** Create integration test environment with fixtures (Task 2.3)
4. **Step 4:** Run tests and verify atomicity guarantees
5. **Step 5:** Document findings and update Phase 2 report

---

## References

- Phase 2 requirements: `PHASE2_TRANSACTION_PATH_REQUIREMENTS.md`
- Independent review consolidated: `ADR_INDEPENDENT_REVIEWS_CONSOLIDATED.md`
- ADR-009 state service: `memory/ADR_DESIGN/ADR-009-completion-summary.md`

---

**Status:** Phase 2 Implementation Plan Created. Proceeding to Task 2.1 (Database Schema).
