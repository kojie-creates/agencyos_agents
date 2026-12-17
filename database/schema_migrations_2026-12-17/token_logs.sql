-- ==================================================
-- Migration: token_logs table (ADR-020)
-- Purpose: Audit trail for authorization events and token lifecycle
-- Date: December 17, 2026
-- ==================================================

CREATE TABLE IF NOT EXISTS token_logs (
    log_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    principal VARCHAR(255) NOT NULL,
    token_hash VARCHAR(64),
    action VARCHAR(100) NOT NULL,
    result VARCHAR(50),
    details JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for token logs
CREATE INDEX idx_token_logs_principal ON token_logs(principal);
CREATE INDEX idx_token_logs_created ON token_logs(created_at);

COMMENT ON TABLE token_logs IS 'Audit trail for all authorization events and token lifecycle (Phase 2C, ADR-020)';
