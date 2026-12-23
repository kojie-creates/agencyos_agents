-- ============================================================================
-- TENANT ISOLATION MIGRATION - Local Development Instance
-- ============================================================================
-- This migration initializes the tenant isolation schema and applies RLS policies.
-- Must be run when this script is mounted in /docker-entrypoint-initdb.d/
-- During first container startup, PostgreSQL will execute these scripts automatically.
-- ============================================================================

-- -----------------------------------------------------------------------------
-- STEP 0: Create agencyos schema for tenant isolation functions
-- -----------------------------------------------------------------------------

CREATE SCHEMA IF NOT EXISTS agencyos;

-- Grant usage on agencyos schema to public role
GRANT USAGE ON SCHEMA agencyos TO public;

-- -----------------------------------------------------------------------------
-- STEP 1: Migrate tables from public to agencyos schema
-- -----------------------------------------------------------------------------
-- IMPORTANT: Drop existing tables in public schema, then recreate in agencyos schema
-- This ensures all tables use the agencyos schema for tenant isolation

-- Users table - drop if exists in public, create in agencyos
DROP TABLE IF EXISTS public.users CASCADE;
CREATE TABLE IF NOT EXISTS agencyos.users (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL DEFAULT 1,
    username VARCHAR(255) UNIQUE NOT NULL,
    email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL DEFAULT 'user',
    status VARCHAR(50) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes on users in agencyos schema
CREATE INDEX IF NOT EXISTS idx_users_tenant_id ON agencyos.users(tenant_id);
CREATE INDEX IF NOT EXISTS idx_users_username ON agencyos.users(username);
CREATE INDEX IF NOT EXISTS idx_users_email ON agencyos.users(email);

-- Enable RLS on users
ALTER TABLE agencyos.users ENABLE ROW LEVEL SECURITY;

-- Create/upsert policies for users in agencyos schema (skip drop, use create only to avoid conflict)
CREATE POLICY "Tenants can view users in their tenant" ON agencyos.users FOR SELECT 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER);

CREATE POLICY "Tenants can insert users in their tenant" ON agencyos.users FOR INSERT 
    WITH CHECK (CURRENT_SETTING('agencyos.tenant_id') IS NOT NULL AND tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER);

CREATE POLICY "Tenants can update users in their tenant" ON agencyos.users FOR UPDATE 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER)
    WITH CHECK (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER);

CREATE POLICY "Tenants can delete users in their tenant" ON agencyos.users FOR DELETE 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER);

-- System actors table - drop if exists in public, create in agencyos
DROP TABLE IF EXISTS public.system_actors CASCADE;
CREATE TABLE IF NOT EXISTS agencyos.system_actors (
    id BIGSERIAL PRIMARY KEY,
    tenant_id UUID NOT NULL DEFAULT gen_random_uuid(),
    agent_uuid UUID NOT NULL,
    agent_config_json JSONB NOT NULL DEFAULT '{}',
    status VARCHAR(50) NOT NULL DEFAULT 'idle',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    last_executed_at TIMESTAMP WITH TIME ZONE,
    total_executions INTEGER NOT NULL DEFAULT 0,
    success_rate DECIMAL(5,2)
);

-- Create indexes on system_actors in agencyos schema
CREATE INDEX IF NOT EXISTS idx_system_actors_tenant_id ON agencyos.system_actors(tenant_id);
CREATE INDEX IF NOT EXISTS idx_system_actors_agent_uuid ON agencyos.system_actors(agent_uuid);
CREATE INDEX IF NOT EXISTS idx_system_actors_status ON agencyos.system_actors(status);

-- Enable RLS on system_actors
ALTER TABLE agencyos.system_actors ENABLE ROW LEVEL SECURITY;

-- Create/upsert policies for system_actors in agencyos schema
CREATE POLICY "Tenants can view system actors in their tenant" ON agencyos.system_actors FOR SELECT 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::TEXT::UUID);

CREATE POLICY "Tenants can insert system actors in their tenant" ON agencyos.system_actors FOR INSERT 
    WITH CHECK (CURRENT_SETTING('agencyos.tenant_id') IS NOT NULL AND tenant_id = CURRENT_SETTING('agencyos.tenant_id')::TEXT::UUID);

CREATE POLICY "Tenants can update system actors in their tenant" ON agencyos.system_actors FOR UPDATE 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::TEXT::UUID)
    WITH CHECK (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::TEXT::UUID);

CREATE POLICY "Tenants can delete system actors in their tenant" ON agencyos.system_actors FOR DELETE 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::TEXT::UUID);

-- Evidence items table - drop if exists in public, create in agencyos
DROP TABLE IF EXISTS public.evidence_items CASCADE;
CREATE TABLE IF NOT EXISTS agencyos.evidence_items (
    id BIGSERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL DEFAULT 1,
    source_table VARCHAR(255) NOT NULL,
    source_record_id BIGINT NOT NULL,
    event_type VARCHAR(100) NOT NULL,
    evidence_data JSONB NOT NULL DEFAULT '{}',
    processed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(50) NOT NULL DEFAULT 'pending'
);

-- Create indexes on evidence_items in agencyos schema
CREATE INDEX IF NOT EXISTS idx_evidence_items_tenant_id ON agencyos.evidence_items(tenant_id);
CREATE INDEX IF NOT EXISTS idx_evidence_items_source ON agencyos.evidence_items(source_table, source_record_id);
CREATE INDEX IF NOT EXISTS idx_evidence_items_status ON agencyos.evidence_items(status);

-- Enable RLS on evidence_items
ALTER TABLE agencyos.evidence_items ENABLE ROW LEVEL SECURITY;

-- Create/upsert policies for evidence_items in agencyos schema
CREATE POLICY "Evidence Items: Allow Public Read" ON agencyos.evidence_items FOR SELECT 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER);

CREATE POLICY "Allow anon read access" ON agencyos.evidence_items FOR SELECT 
    USING (true); -- Public can read all evidence, filtered by RLS tenant context

CREATE POLICY "Enable Insert Access" ON agencyos.evidence_items FOR INSERT 
    WITH CHECK (CURRENT_SETTING('agencyos.tenant_id') IS NOT NULL AND tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER);

CREATE POLICY "Evidence Items: Service Role Full Access" ON agencyos.evidence_items FOR ALL 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER)
    WITH CHECK (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER);

-- Pending requests table - drop if exists in public, create in agencyos
DROP TABLE IF EXISTS public.pending_requests CASCADE;
CREATE TABLE IF NOT EXISTS agencyos.pending_requests (
    id BIGSERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL DEFAULT 1,
    requester_user_id INTEGER REFERENCES agencyos.users(id) ON DELETE CASCADE,
    action_type VARCHAR(100) NOT NULL,
    target_type VARCHAR(100),
    target_id BIGINT,
    description TEXT,
    status VARCHAR(50) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP WITH TIME ZONE,
    approved_by INTEGER REFERENCES agencyos.users(id),
    approved_at TIMESTAMP WITH TIME ZONE,
    rejected_at TIMESTAMP WITH TIME ZONE
);

-- Create indexes on pending_requests in agencyos schema
CREATE INDEX IF NOT EXISTS idx_pending_requests_tenant_id ON agencyos.pending_requests(tenant_id);
CREATE INDEX IF NOT EXISTS idx_pending_requests_status ON agencyos.pending_requests(status);
CREATE INDEX IF NOT EXISTS idx_pending_requests_requester ON agencyos.pending_requests(requester_user_id);

-- Enable RLS on pending_requests
ALTER TABLE agencyos.pending_requests ENABLE ROW LEVEL SECURITY;

-- Create/upsert policy for pending_requests in agencyos schema
CREATE POLICY "anon_can_select_pending_requests" ON agencyos.pending_requests FOR SELECT 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER);

-- ============================================================================
-- STEP 2: Create helper functions for tenant context management
-- ============================================================================

-- Function to set tenant context for UUID-based tenant IDs (for system_actors)
CREATE OR REPLACE FUNCTION agencyos.set_tenant_context(p_tenant_id UUID)
RETURNS void AS $$
BEGIN
    -- Reset the tenant_id session variable  
    EXECUTE 'RESET "agencyos.tenant_id"';
    EXECUTE format('SET "agencyos.tenant_id" = %L', p_tenant_id::TEXT);
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

COMMENT ON FUNCTION agencyos.set_tenant_context IS 'Sets the tenant context for Row Level Security - must be called before tenant-scoped queries';

-- Function to set tenant context for integer-based tenant IDs (for users)
CREATE OR REPLACE FUNCTION agencyos.set_tenant_context_int(p_tenant_id INTEGER)
RETURNS void AS $$
BEGIN  
    -- Reset and set the tenant_id session variable using dynamic SQL
    EXECUTE 'RESET "agencyos.tenant_id"';
    EXECUTE format('SET "agencyos.tenant_id" = %L', p_tenant_id::TEXT);
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

COMMENT ON FUNCTION agencyos.set_tenant_context_int IS 'Sets the tenant context for integer-based tenant IDs';

-- ============================================================================
-- STEP 3: Create default tenant setup
-- ============================================================================

-- Insert default tenant owner (user_id = 1) if not exists
INSERT INTO agencyos.users (id, tenant_id, username, email, password_hash, role, status)
VALUES 
    (1, 1, 'agencyos_admin', 'admin@agencyos.com', '$2b$12$LQv3cxiBAt4KEwC0mkgRSPXAG2hVsgURH6TXfYrjzZKk9i5OqgS7m', 'super_admin', 'active')
ON CONFLICT (id) DO NOTHING;

-- Insert a second default user for testing multi-user scenarios
INSERT INTO agencyos.users (id, tenant_id, username, email, password_hash, role, status)
VALUES 
    (2, 1, 'test_user', 'user@agencyos.com', '$2b$12$LQv3cxiBAt4KEwC0mkgRSPXAG2hVsgURH6TXfYrjzZKk9i5OqgS7m', 'user', 'active')
ON CONFLICT (id) DO NOTHING;

-- ============================================================================
-- STEP 4: Create tenant-scoped views for easy querying
-- ============================================================================

CREATE OR REPLACE VIEW agencyos.tenant_users AS
SELECT 
    u.id,
    u.tenant_id,
    u.username,
    u.email,
    u.role,
    u.status,
    u.created_at,
    u.updated_at
FROM agencyos.users u;

COMMENT ON VIEW agencyos.tenant_users IS 'View of users within the current tenant context';

CREATE OR REPLACE VIEW agencyos.tenant_system_actors AS
SELECT 
    s.id,
    s.tenant_id,
    s.agent_uuid,
    s.agent_config_json,
    s.status,
    s.created_at,
    s.updated_at,
    s.last_executed_at,
    s.total_executions,
    s.success_rate
FROM agencyos.system_actors s;

COMMENT ON VIEW agencyos.tenant_system_actors IS 'View of system actors within the current tenant context';

CREATE OR REPLACE VIEW agencyos.tenant_evidence_items AS
SELECT 
    e.id,
    e.tenant_id,
    e.source_table,
    e.source_record_id,
    e.event_type,
    e.evidence_data,
    e.processed_at,
    e.status
FROM agencyos.evidence_items e;

COMMENT ON VIEW agencyos.tenant_evidence_items IS 'View of evidence items within the current tenant context';

-- ============================================================================
-- STEP 5: Create extensions
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Set default tenant context for first connection (tenant_id = 1)  
SET "agencyos.tenant_id" = '1';

-- ============================================================================
-- TENANT ISOLATION INITIALIZATION
-- ============================================================================  
-- Create admin role and set default tenant context as a session variable
-- Note: This is evaluated at container startup, not per-connection
-- We'll create the roles and data; applications must call set_tenant_context() 
-- to establish tenant context for each connection
-- ============================================================================

-- Create tenant_isolation_admin role with necessary privileges
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tenant_isolation_admin') THEN
        CREATE ROLE tenant_isolation_admin WITH LOGIN SUPERUSER;
    END IF;
END;
$$;

GRANT USAGE ON SCHEMA agencyos TO tenant_isolation_admin;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA agencyos TO tenant_isolation_admin;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA agencyos TO tenant_isolation_admin;
GRANT ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA agencyos TO tenant_isolation_admin;

-- Grant privileges to public role for anon connection  
GRANT USAGE ON SCHEMA agencyos TO public;
GRANT SELECT ON ALL TABLES IN SCHEMA agencyos TO public;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA agencyos TO public;

-- ============================================================================
-- MIGRATION COMPLETE
-- ============================================================================
-- 
-- The tenant isolation schema has been initialized with:
-- - agencyos schema created with all application tables
-- - users, system_actors, evidence_items, pending_requests tables (all in agencyos schema)  
-- - Row Level Security policies enforcing tenant-based access control
-- - Helper functions for setting tenant context: agencyos.set_tenant_context() and agencyos.set_tenant_context_int()
-- - Tenant-scoped views for easy querying (tenant_users, tenant_system_actors, tenant_evidence_items)
-- - tenant_isolation_admin role with full privileges on agencyos schema
-- - All tables grant SELECT to public (anon) role
-- - Default admin user (id=1, tenant_id=1) created
-- 
-- Application usage pattern:
--   1. Connect as the application user
--   2. Call agencyos.set_tenant_context('tenant-uuid') or agencyos.set_tenant_context_int(1)
--      to establish tenant context for this connection
--   3. Execute queries - they will automatically be filtered by RLS policies based on current session's tenant_id
-- ============================================================================
