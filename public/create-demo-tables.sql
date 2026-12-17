-- AgencyOS Compliance Dashboard - Demo Table Creation Script
-- Run this in Supabase SQL Editor first

-- ============================================
-- 1. USERS TABLE (Demo Users)
-- ============================================
CREATE TABLE IF NOT EXISTS users (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    username VARCHAR(255) UNIQUE NOT NULL,
    email VARCHAR(255),
    role VARCHAR(50) NOT NULL DEFAULT 'developer',
    department VARCHAR(100),
    status VARCHAR(20) DEFAULT 'active'
);

-- ============================================
-- 2. PENDING_REQUESTS TABLE (Approval Queue)
-- ============================================
CREATE TABLE IF NOT EXISTS pending_requests (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    request_type VARCHAR(100) NOT NULL,
    action_hash VARCHAR(64) UNIQUE NOT NULL,
    actor_id VARCHAR(255) NOT NULL,
    scope JSONB NOT NULL DEFAULT '{}',
    risk_level INTEGER CHECK (risk_level >= 0 AND risk_level <= 5),
    submitted_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
    description TEXT
);

-- ============================================
-- 3. EVIDENCE_ITEMS TABLE (Evidence Files)
-- ============================================
CREATE TABLE IF NOT EXISTS evidence_items (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    action_hash VARCHAR(64) NOT NULL,
    evidence_type VARCHAR(100) NOT NULL,
    file_path TEXT NOT NULL,
    created_by VARCHAR(255),
    submitted_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    size_bytes INTEGER,
    checksum VARCHAR(64),
    status VARCHAR(50) DEFAULT 'pending' CHECK (status IN ('pending','verified','pending_review'))
);

-- ============================================
-- 4. Create Indexes for Performance
-- ============================================
CREATE INDEX IF NOT EXISTS idx_pending_requests_action_hash ON pending_requests(action_hash);
CREATE INDEX IF NOT EXISTS idx_pending_requests_status ON pending_requests(status);
CREATE INDEX IF NOT EXISTS idx_evidence_items_action_hash ON evidence_items(action_hash);
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);

-- ============================================
-- 5. Grant Permissions for Scoped Agents
-- ============================================
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO "authenticated";
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL PRIVILEGES ON TABLES TO "authenticated";

SELECT '✅ Demo tables created successfully!' AS status;
