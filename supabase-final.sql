-- ================================================================
-- SUPABASE INITIAL SCHEMA - Manual Execution Required
-- Execute this SQL in Supabase Dashboard: https://app.supabase.co/project/_/settings/database/sql
-- Creates tables and RLS policies for agencyos v4.0.1
-- ================================================================

-- Drop existing tables if they exist (for clean reinstall)
DROP TABLE IF EXISTS evidence_item CASCADE;
DROP TABLE IF EXISTS pending_request CASCADE;
DROP TABLE IF EXISTS user_account CASCADE;
DROP TABLE IF EXISTS approval_log CASCADE;
DROP TABLE IF EXISTS action_policy CASCADE;

-- ================================================================
-- SETUP TABLE (Audit Trail / Trace Consumer)
-- Stores setup messages for audit trail processing
-- ================================================================
CREATE TABLE setup (
    id SERIAL PRIMARY KEY,
    message_type VARCHAR(100) NOT NULL,
    payload JSONB,
    processed BOOLEAN DEFAULT FALSE,
    processed_at TIMESTAMP WITH TIME ZONE,
    error_message TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_setup_message_type ON setup(message_type);

-- ================================================================
-- USERS TABLE (Identity Management)
-- Stores user account information for dashboard display
-- ================================================================
CREATE TABLE user_account (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    full_name VARCHAR(255),
    role VARCHAR(100),  -- admin, operator, viewer
    organization JSONB DEFAULT '{"org": null}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_user_email ON user_account(email);
CREATE INDEX idx_user_role ON user_account(role);

-- ================================================================
-- PENDING_REQUESTS TABLE (Compliance Engine)
-- Stores requests awaiting human approval
-- ================================================================
CREATE TABLE pending_request (
    id SERIAL PRIMARY KEY,
    action_hash VARCHAR(64) NOT NULL,
    request_type VARCHAR(100) NOT NULL,  -- review, revoke, export, rotate
    actor_id VARCHAR(255),
    scope_resource JSONB NOT NULL,  -- {"org": "acme", "user": "jane"}
    submitted_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    expires_at TIMESTAMP WITH TIME ZONE,
    status VARCHAR(50) DEFAULT 'pending',  -- pending, approved, rejected, auto_approved
    risk_level INTEGER CHECK (risk_level >= 0 AND risk_level <= 10),
    description TEXT,
    metadata JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_pending_action_hash ON pending_request(action_hash);
CREATE INDEX idx_pending_status ON pending_request(status);
CREATE INDEX idx_pending_expires ON pending_request(expires_at) WHERE expires_at IS NOT NULL;

-- ================================================================
-- EVIDENCE_ITEM TABLE (Evidence Management)
-- Stores evidence items associated with requests
-- ================================================================
CREATE TABLE evidence_item (
    id SERIAL PRIMARY KEY,
    request_id INTEGER REFERENCES pending_request(id),
    source_type VARCHAR(100) NOT NULL,  -- file, log, screenshot, artifact
    source_path TEXT,
    checksum VARCHAR(64),
    size_bytes BIGINT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    expires_at TIMESTAMP WITH TIME ZONE,
    metadata JSONB
);

CREATE INDEX idx_evidence_request ON evidence_item(request_id);

-- ================================================================
-- APPROVAL_LOG TABLE (Audit Trail)
-- Records all approval/rejection actions
-- ================================================================
CREATE TABLE approval_log (
    id SERIAL PRIMARY KEY,
    request_id INTEGER REFERENCES pending_request(id),
    approver_email VARCHAR(255),
    decision VARCHAR(50) NOT NULL,  -- approved, rejected, auto_approved
    reason TEXT,
    approved_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_approval_request ON approval_log(request_id);
CREATE INDEX idx_approval_decision ON approval_log(decision);

-- ================================================================
-- ACTION_POLICY TABLE (Authorization Engine)
-- Stores action policies for authorization decisions
-- ================================================================
CREATE TABLE action_policy (
    id SERIAL PRIMARY KEY,
    action_name VARCHAR(100) UNIQUE NOT NULL,
    allowed_roles TEXT[],
    risk_level_threshold INTEGER DEFAULT 0,
    auto_approve BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Default policies for common actions
INSERT INTO action_policy (action_name, allowed_roles, risk_level_threshold, auto_approve) VALUES
    ('data.export', ARRAY['admin', 'operator'], 0, TRUE),
    ('credential.rotate', ARRAY['admin'], 2, FALSE),
    ('agent.handoff', ARRAY['admin', 'compliance_officer'], 5, FALSE);

-- ================================================================
-- ROW LEVEL SECURITY (RLS) - Enable Anonymous Read Access
-- ================================================================
ALTER TABLE setup ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_account ENABLE ROW LEVEL SECURITY;
ALTER TABLE pending_request ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence_item ENABLE ROW LEVEL SECURITY;
ALTER TABLE approval_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE action_policy ENABLE ROW LEVEL SECURITY;

-- Setup: Allow all reads (internal audit table)
DROP POLICY IF EXISTS setup_select ON setup;
CREATE POLICY setup_select ON setup FOR SELECT USING (true);

-- Users: Allow anonymous read for dashboard display
DROP POLICY IF EXISTS user_account_anon_read ON user_account;
CREATE POLICY user_account_anon_read ON user_account FOR SELECT USING (true);

-- Pending Requests: Allow anonymous read for dashboard display
DROP POLICY IF EXISTS pending_request_anon_read ON pending_request;
CREATE POLICY pending_request_anon_read ON pending_request FOR SELECT USING (true);

-- Evidence Items: Allow anonymous read for dashboard display
DROP POLICY IF EXISTS evidence_item_anon_read ON evidence_item;
CREATE POLICY evidence_item_anon_read ON evidence_item FOR SELECT USING (true);

-- Approval Log: Allow anonymous read for dashboard display
DROP POLICY IF EXISTS approval_log_anon_read ON approval_log;
CREATE POLICY approval_log_anon_read ON approval_log FOR SELECT USING (true);

-- Action Policies: Allow anonymous read for dashboard display
DROP POLICY IF EXISTS action_policy_anon_read ON action_policy;
CREATE POLICY action_policy_anon_read ON action_policy FOR SELECT USING (true);

SELECT 'Schema created successfully! Tables: setup, user_account, pending_request, evidence_item, approval_log, action_policy' AS status;
