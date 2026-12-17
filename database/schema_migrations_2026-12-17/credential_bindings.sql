-- ==================================================
-- Migration: credential_bindings table (ADR-020)
-- Purpose: Store credential bindings with TTL for fail-closed security
-- Date: December 17, 2026
-- ==================================================

CREATE TABLE IF NOT EXISTS credential_bindings (
    binding_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    principal VARCHAR(255) NOT NULL,
    token_hash VARCHAR(64) NOT NULL,
    bound_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    is_valid BOOLEAN DEFAULT TRUE,
    revoked_by UUID REFERENCES auth_decision_store(decision_id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for credential bindings
CREATE INDEX idx_credential_bindings_principal ON credential_bindings(principal);
CREATE INDEX idx_credential_bindings_token_hash ON credential_bindings(token_hash);
CREATE INDEX idx_credential_bindings_expires ON credential_bindings(expires_at);

COMMENT ON TABLE credential_bindings IS 'Stores active credential bindings with TTL for fail-closed security (Phase 2C, ADR-020)';
