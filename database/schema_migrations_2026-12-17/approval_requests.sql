-- ==================================================
-- Migration: approval_requests table (ADR-020)
-- Purpose: Track high-risk authorization decisions requiring human approval
-- Date: December 17, 2026
-- ==================================================

CREATE TABLE IF NOT EXISTS approval_requests (
    request_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    resource_type VARCHAR(100) NOT NULL,
    resource_id VARCHAR(255) NOT NULL,
    action VARCHAR(100) NOT NULL,
    risk_level SMALLINT CHECK (risk_level >= 3 AND risk_level <= 5),
    status VARCHAR(50) NOT NULL DEFAULT 'PENDING',
    requestor VARCHAR(255) NOT NULL,
    approver_email VARCHAR(255),
    approved_by UUID REFERENCES approvers(approver_id),
    requested_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    approved_at TIMESTAMP WITH TIME ZONE,
    expires_at TIMESTAMP WITH TIME ZONE,
    decision_reason TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for approval requests
CREATE INDEX idx_approval_requests_resource ON approval_requests(resource_type, resource_id);
CREATE INDEX idx_approval_requests_status ON approval_requests(status);
CREATE INDEX idx_approval_requests_expires ON approval_requests(expires_at);
CREATE INDEX idx_approval_requests_requestor ON approval_requests(requestor);

COMMENT ON TABLE approval_requests IS 'Tracks high-risk authorization decisions requiring human approval (Phase 2C, ADR-020)';
