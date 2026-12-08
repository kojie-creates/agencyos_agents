-- WQ-UNI-3380: Human Guardrails Knowledge Assessment
-- Migration 005: knowledge_state table (multi-tenant knowledge tracking)
--
-- Apply via: psql $DATABASE_URL -f 005_knowledge_state.sql

-- ---------------------------------------------------------------------------
-- Table: knowledge_state
-- Per-user, per-role, per-policy knowledge tracking.
-- Tenant-scoped. Unique on (tenant_id, user_operator_id, role_id, policy_id).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS knowledge_state (
    id                              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                       UUID NOT NULL,
    user_operator_id                UUID NOT NULL,
    role_id                         UUID NOT NULL,
    policy_id                       UUID NOT NULL,
    required_for_action_class       TEXT NULL,
    required_for_authority          TEXT NULL
                                    CHECK (required_for_authority IN (
                                        'approve', 'release', 'override',
                                        'unblock', 'accept_risk'
                                    )),
    acknowledged_at                 TIMESTAMPTZ NULL,
    training_completed_at           TIMESTAMPTZ NULL,
    assessment_passed_at            TIMESTAMPTZ NULL,
    state                           TEXT NOT NULL DEFAULT 'valid'
                                    CHECK (state IN (
                                        'valid', 'stale', 'expired', 'revoked'
                                    )),
    state_reason                    TEXT NULL,
    next_recalibration_due          TIMESTAMPTZ NULL,

    CONSTRAINT uq_knowledge_state_tenant_user_role_policy
        UNIQUE (tenant_id, user_operator_id, role_id, policy_id)
);

-- Index for tenant-scoped queries by operator
CREATE INDEX IF NOT EXISTS idx_knowledge_state_tenant_operator
    ON knowledge_state (tenant_id, user_operator_id);

-- Index for tenant-scoped queries by role
CREATE INDEX IF NOT EXISTS idx_knowledge_state_tenant_role
    ON knowledge_state (tenant_id, role_id);

-- Index for tenant-scoped queries by policy (recalibration on policy revision)
CREATE INDEX IF NOT EXISTS idx_knowledge_state_tenant_policy
    ON knowledge_state (tenant_id, policy_id);
