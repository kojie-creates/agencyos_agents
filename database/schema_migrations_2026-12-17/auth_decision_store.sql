-- ==================================================
-- Migration: auth_decision_store table (ADR-020)
-- Purpose: Store authorization decisions with risk level
-- Date: December 17, 2026
-- ==================================================

CREATE TABLE IF NOT EXISTS auth_decision_store (
    decision_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    principal VARCHAR(255) NOT NULL,
    resource_id VARCHAR(255) NOT NULL,
    action VARCHAR(100) NOT NULL,
    decision VARCHAR(50) NOT NULL CHECK (decision IN ('ALLOW', 'DENY', 'REVIEW')),
    risk_level SMALLINT CHECK (risk_level >= 1 AND risk_level <= 5),
    approvers_approved INTEGER DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    expires_at TIMESTAMP WITH TIME ZONE,
    revoked BOOLEAN DEFAULT FALSE,
    created_by VARCHAR(255)
);

-- Indexes for authorization decisions
CREATE INDEX idx_auth_decision_principal ON auth_decision_store(principal);
CREATE INDEX idx_auth_decision_resource ON auth_decision_store(resource_id);
CREATE INDEX idx_auth_decision_action ON auth_decision_store(action);
CREATE INDEX idx_auth_decision_expires ON auth_decision_store(expires_at);
CREATE INDEX idx_auth_decision_created ON auth_decision_store(created_at);

COMMENT ON TABLE auth_decision_store IS 'Stores authorization decisions with risk level and approver tracking (Phase 2C, ADR-020)';
