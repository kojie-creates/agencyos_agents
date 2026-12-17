-- ==================================================
-- Migration: approvers table (ADR-020)
-- Purpose: Track authorized human reviewers for approval workflows
-- Date: December 17, 2026
-- ==================================================

CREATE TABLE IF NOT EXISTS approvers (
    approver_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL,
    name VARCHAR(255),
    role VARCHAR(100) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    notified_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for approvers
CREATE INDEX idx_approvers_email ON approvers(email);
CREATE INDEX idx_approvers_role ON approvers(role);
CREATE INDEX idx_approvers_active ON approvers(is_active);

COMMENT ON TABLE approvers IS 'List of authorized human reviewers for approval workflows (Phase 2C, ADR-020)';
