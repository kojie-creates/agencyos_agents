-- 001_ai_activity_event.sql
-- WQ-UNI-3378 — AI User Scope and Activity Inventory: Table, indexes, CHECK constraints.
-- Run with: supabase migration up (or equivalent Alembic migration in CI).

CREATE TABLE IF NOT EXISTS ai_activity_event (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL,
    operator_id     UUID NOT NULL,
    machine_id      UUID NOT NULL,
    team_id         UUID NULL,
    department_id   UUID NULL,
    surface_kind    TEXT NOT NULL
                    CHECK (surface_kind IN ('system', 'tool', 'model_provider', 'workflow')),
    surface_id      TEXT NOT NULL,
    action_class    TEXT NOT NULL,
    data_class_id   UUID NULL,
    workflow_id     UUID NULL,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at        TIMESTAMPTZ NULL,
    outcome         TEXT NULL
                    CHECK (outcome IS NULL OR outcome IN ('success', 'denied', 'error', 'partial'))
);

-- Per §3.1: three composite indexes for common query patterns.
CREATE INDEX IF NOT EXISTS idx_ai_activity_event_tenant_operator_started
    ON ai_activity_event (tenant_id, operator_id, started_at);

CREATE INDEX IF NOT EXISTS idx_ai_activity_event_tenant_action_started
    ON ai_activity_event (tenant_id, action_class, started_at);

CREATE INDEX IF NOT EXISTS idx_ai_activity_event_tenant_workflow_started
    ON ai_activity_event (tenant_id, workflow_id, started_at);
