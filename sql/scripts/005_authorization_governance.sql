-- Migration 005: Authorization Governance Tables (ADR-020 follow-on pillars)
-- Extends the 5-table set from 004 with the three governance pillars + binding:
--   policy_rules        (Policy Administration Point - externalized rules)
--   identity_credentials (Identity Federation - authentication boundary)
--   retention_policies  (Data Governance - TTL / compliance mandates)
-- Style follows sql/scripts/create_initial_rules.sql (CHECK constraints, indexes,
--   UTC/ISO-8601 timestamps, fail-closed defaults).

BEGIN;

-- 1) policy_rules: PDP externalized authorization rules
CREATE TABLE IF NOT EXISTS policy_rules (
    rule_id            TEXT PRIMARY KEY,
    rule_code          TEXT NOT NULL UNIQUE CHECK (rule_code ~ '^AUTH-R[0-9]{4}$'),
    action_type        TEXT NOT NULL,
    permission_level   TEXT NOT NULL CHECK (permission_level IN ('read', 'write', 'admin')),
    resource_pattern   TEXT,
    decision           TEXT NOT NULL CHECK (decision IN ('allow', 'deny', 'require_approval')),
    is_active          BOOLEAN NOT NULL DEFAULT TRUE,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_policy_rules_active ON policy_rules (is_active);

-- 2) identity_credentials: IdP-issued short-lived credentials (15-min lifespan
--    > 5-min token lifespan per Mandate 2)
CREATE TABLE IF NOT EXISTS identity_credentials (
    credential_id      TEXT PRIMARY KEY,
    actor_id           TEXT NOT NULL,
    issued_at          TIMESTAMPTZ NOT NULL,
    expires_at         TIMESTAMPTZ NOT NULL CHECK (expires_at > issued_at),
    signature          TEXT NOT NULL,
    issuer             TEXT NOT NULL DEFAULT 'supabase_auth'
);
CREATE INDEX IF NOT EXISTS idx_identity_credentials_actor ON identity_credentials (actor_id);
CREATE INDEX IF NOT EXISTS idx_identity_credentials_expiry ON identity_credentials (expires_at);

-- 3) retention_policies: compliance-mandated retention lifespans
--    retention_days is HUMAN-SET (no code defaults for legal values).
CREATE TABLE IF NOT EXISTS retention_policies (
    policy_id              TEXT PRIMARY KEY,
    ledger                 TEXT NOT NULL CHECK (ledger IN ('authority_decisions', 'audit_events')),
    compliance_mandate     TEXT NOT NULL,
    retention_days         INTEGER NOT NULL CHECK (retention_days > 0),
    anonymization_required BOOLEAN NOT NULL DEFAULT FALSE,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_retention_policies_ledger ON retention_policies (ledger);

-- 4) credential_bindings: credential-to-target binding (prevents reuse attacks)
CREATE TABLE IF NOT EXISTS credential_bindings (
    binding_id       TEXT PRIMARY KEY,
    credential_id    TEXT NOT NULL,
    target_id        TEXT NOT NULL,
    scope            JSONB NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (credential_id, target_id)
);
CREATE INDEX IF NOT EXISTS idx_credential_bindings_target ON credential_bindings (target_id);

-- 5) approval_requests: Human Approval Gate queue (Step 2 completion)
CREATE TABLE IF NOT EXISTS approval_requests (
    request_id       TEXT PRIMARY KEY,
    action_id        TEXT NOT NULL,
    actor_id         TEXT NOT NULL,
    action_path      TEXT NOT NULL,
    scope            JSONB NOT NULL,
    status           TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED')),
    approver_id      TEXT,
    approver_type    TEXT CHECK (approver_type IN ('USER', 'ROLE', 'SYSTEM')),
    approver_name    TEXT,
    risk_score       INTEGER CHECK (risk_score BETWEEN 1 AND 4),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at       TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_approval_requests_status ON approval_requests (status);

-- 6) authority_tokens: single-use authorization tokens (5-min absolute lifespan)
CREATE TABLE IF NOT EXISTS authority_tokens (
    token_id        TEXT PRIMARY KEY,
    actor_id        TEXT NOT NULL,
    action_path     TEXT NOT NULL,
    scope           JSONB NOT NULL,
    token_hash      TEXT NOT NULL UNIQUE,  -- SHA256 over actor_id:action_path:scope(sorted)
    issued_at       TIMESTAMPTZ NOT NULL,
    expires_at      TIMESTAMPTZ NOT NULL CHECK (expires_at > issued_at),
    status          TEXT NOT NULL DEFAULT 'ISSUED' CHECK (status IN ('ISSUED', 'CONSUMED', 'REVOKED', 'EXPIRED')),
    consumed_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_authority_tokens_actor ON authority_tokens (actor_id);
CREATE INDEX IF NOT EXISTS idx_authority_tokens_status ON authority_tokens (status);

-- 7) authority_decisions: WHY ledger (mandatory audit trail, per agent_identity_manifest)
CREATE TABLE IF NOT EXISTS authority_decisions (
    decision_id     TEXT PRIMARY KEY,
    token_id        TEXT NOT NULL,
    actor_id        TEXT NOT NULL,
    action_path     TEXT NOT NULL,
    decision        TEXT NOT NULL CHECK (decision IN ('GRANT', 'DENY', 'CONSUMED', 'REVOKED')),
    rationale       TEXT NOT NULL,         -- why retained (retention service reads this)
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_authority_decisions_token ON authority_decisions (token_id);

-- 8) audit_events: WHAT ledger (every intake gateway interaction)
CREATE TABLE IF NOT EXISTS audit_events (
    event_id        TEXT PRIMARY KEY,
    endpoint        TEXT NOT NULL,         -- /v1/authorization/token|consume|revoke
    actor_id        TEXT NOT NULL,
    payload_hash    TEXT NOT NULL,
    outcome         TEXT NOT NULL CHECK (outcome IN ('GRANTED', 'DENIED', 'CONSUMED', 'REVOKED', 'PENDING_APPROVAL')),
    risk_score      INTEGER CHECK (risk_score BETWEEN 1 AND 4),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_audit_events_created ON audit_events (created_at);
CREATE INDEX IF NOT EXISTS idx_audit_events_actor ON audit_events (actor_id);

COMMIT;
