
-- Create retention policy configuration table
CREATE TABLE IF NOT EXISTS retention_policies (
    policy_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    table_name VARCHAR(255) NOT NULL UNIQUE,
    authority_days SMALLINT NOT NULL,  -- How long to keep active decisions
    audit_days SMALLINT NOT NULL,      -- How long to keep audit logs
    anonymize BOOLEAN DEFAULT TRUE,    -- Whether to anonymize before deletion
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Insert retention policies per ADR-020
INSERT INTO retention_policies (table_name, authority_days, audit_days) VALUES
('auth_decision_store', 2555, 365),   -- Authority decisions: 7 years, 1 year audit
('token_logs', 730, 365),              -- Token logs: 2 years, 1 year audit
('credential_bindings', 2555, 365);   -- Credential bindings: 7 years, 1 year audit

-- Create indexes for retention cleanup operations
CREATE INDEX idx_retention_table_name ON retention_policies(table_name);
CREATE INDEX idx_token_logs_created_for_cleanup ON token_logs(created_at);
CREATE INDEX idx_auth_decision_created_for_cleanup ON auth_decision_store(created_at);

-- Add comments
COMMENT ON TABLE retention_policies IS 'Retention policy configuration per ADR-020';
COMMENT ON COLUMN retention_policies.authority_days IS 'Days to retain active authorization decisions';
COMMENT ON COLUMN retention_policies.audit_days IS 'Days to retain audit trail (longer)';

-- ==================================================
-- Migration metadata
-- ==================================================
COMMENT ON TABLE auth_decision_store IS 'Stores authorization decisions with risk level and approver tracking (Phase 2C, ADR-020)';
COMMENT ON TABLE approvers IS 'List of authorized human reviewers for approval workflows (Phase 2C, ADR-020)';
COMMENT ON TABLE credential_bindings IS 'Stores active credential bindings with TTL for fail-closed security (Phase 2C, ADR-020)';
COMMENT ON TABLE token_logs IS 'Audit trail for all authorization events and token lifecycle (Phase 2C, ADR-020)';
COMMENT ON TABLE approval_requests IS 'Tracks high-risk authorization decisions requiring human approval (Phase 2C, ADR-020)';
COMMENT ON TABLE retention_policies IS 'Retention policy configuration per ADR-020 (Phase 2C, ADR-020)';
