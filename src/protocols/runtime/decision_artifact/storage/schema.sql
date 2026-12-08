-- Local trust receipt SQLite schema (WQ-UNI-3296 / 3272).
-- See docs/local-trust-receipt-storage-schema.md.

CREATE TABLE IF NOT EXISTS trust_receipts (
    receipt_id              TEXT PRIMARY KEY,
    layer_id                TEXT NOT NULL,
    sequence_number         INTEGER NOT NULL UNIQUE,
    parent_receipt_id       TEXT,
    action_hash             TEXT NOT NULL,
    action_type             TEXT NOT NULL,
    decision                TEXT NOT NULL CHECK (decision IN (
        'allow', 'hold', 'deny', 'escalate', 'cache_offline', 'unknown'
    )),
    decision_reason         TEXT,
    timestamp               TEXT NOT NULL,
    policy_version          TEXT NOT NULL,
    policy_hash             TEXT NOT NULL,
    consent_hash            TEXT,
    evidence_origin         TEXT NOT NULL CHECK (evidence_origin IN (
        'human_attested', 'system_observed', 'model_derived', 'external_signed'
    )),
    status                  TEXT NOT NULL DEFAULT 'local_provisional' CHECK (status IN (
        'draft', 'local_provisional', 'stale', 'voided', 'synced', 'rejected', 'conflicted'
    )),
    provisional             INTEGER NOT NULL DEFAULT 1,
    offline                 INTEGER NOT NULL DEFAULT 0,
    unsynced                INTEGER NOT NULL DEFAULT 1,
    sync_deadline           TEXT,
    user_override           INTEGER NOT NULL DEFAULT 0,
    evaluator_id            TEXT NOT NULL,
    device_site_id          TEXT NOT NULL,
    previous_receipt_hash   TEXT,
    receipt_hash            TEXT NOT NULL,
    created_at              TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_receipts_status ON trust_receipts(status);
CREATE INDEX IF NOT EXISTS idx_receipts_unsynced ON trust_receipts(unsynced, sequence_number);

CREATE TABLE IF NOT EXISTS evidence_queue (
    queue_entry_id          TEXT PRIMARY KEY,
    receipt_id              TEXT,
    event_type              TEXT NOT NULL CHECK (event_type IN (
        'decision', 'sync', 'escalation', 'conflict',
        'regulatory_attention', 'bypass_detected', 'authority_laundering',
        'storage_exhaustion_warning', 'storage_exhaustion_deny',
        'clock_skew_dispute', 'integrity_check_failure'
    )),
    payload                 TEXT NOT NULL,
    created_at              TEXT NOT NULL DEFAULT (datetime('now')),
    sync_status             TEXT NOT NULL DEFAULT 'pending' CHECK (sync_status IN (
        'pending', 'in_flight', 'synced', 'failed', 'permanent_failure'
    )),
    retry_count             INTEGER NOT NULL DEFAULT 0,
    priority                INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_queue_sync_status
    ON evidence_queue(sync_status, priority, created_at);

CREATE TABLE IF NOT EXISTS sequence_counters (
    counter_name            TEXT PRIMARY KEY,
    counter_value           INTEGER NOT NULL
);

-- Chain anchor (WQ-UNI-3403): records the high-water mark of evicted receipts
-- so verify_chain can re-anchor the live segment to the evicted history.
-- Single-row table (id = 1). Absent anchor == no eviction has occurred.
CREATE TABLE IF NOT EXISTS chain_anchor (
    id                       INTEGER PRIMARY KEY CHECK (id = 1),
    evicted_through_sequence INTEGER NOT NULL,
    anchor_hash              TEXT NOT NULL,
    evicted_count            INTEGER NOT NULL,
    last_eviction_at         TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Append-only triggers.
CREATE TRIGGER IF NOT EXISTS block_receipt_update
BEFORE UPDATE ON trust_receipts
WHEN OLD.status != 'draft'
BEGIN
    SELECT RAISE(ABORT, 'append-only: cannot update non-draft receipt');
END;

-- WQ-UNI-3403: deletion is permitted ONLY for fully-synced receipts (eviction
-- path). Draft/provisional/stale/voided/rejected/conflicted remain undeletable.
-- Redefined idempotently on every init (executescript) so existing DBs upgrade.
DROP TRIGGER IF EXISTS block_receipt_delete;
CREATE TRIGGER block_receipt_delete
BEFORE DELETE ON trust_receipts
WHEN OLD.status != 'synced'
BEGIN
    SELECT RAISE(ABORT, 'append-only: only fully-synced receipts may be evicted');
END;
