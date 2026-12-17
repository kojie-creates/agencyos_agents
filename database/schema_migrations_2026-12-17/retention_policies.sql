-- ==================================================
-- Migration: retention_policies table (ADR-020)
-- Purpose: Retention policy configuration per ADR-020
-- Date: December 17, 2026
-- ==================================================

CREATE TABLE IF NOT EXISTS retention_policies (
    policy_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    table_name VARCHAR(255) NOT NULL UNIQUE,
    authority_days SMALLINT NOT NULL,
    audit_days SMALLINT NOT NULL,
    anonymize BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Insert retention policies per ADR-020
INSERT INTO retention_policies (table_name, authority_days, audit_days) VALUES
('auth_decision_store', 2555, 365),
('token_logs', 730, 365),
('credential_bindings', 2555, 365);

-- Index for retention cleanup operations
CREATE INDEX idx_retention_table_name ON retention_policies(table_name);

COMMENT ON TABLE retention_policies IS 'Retention policy configuration per ADR-020 (Phase 2C, ADR-020)';
