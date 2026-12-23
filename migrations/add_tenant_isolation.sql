-- ========================================
-- Add Tenant ID Column and RLS Policies
-- This migration extends existing tables
-- to support multi-tenant isolation
-- ========================================

-- Set tenant context from request header during API calls
-- Must be set before any tenant-scoped queries
-- Use: set 'agencyos.tenant_id' = 'xxx-xxxx-xxxx';

-- ============================================================
-- USERS TABLE: Add tenant_id column and RLS policies
-- ============================================================

-- Add tenant_id column if not exists (for users, type is integer based on actual schema)
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT FROM information_schema.columns 
        WHERE table_name = 'users' 
        AND column_name = 'tenant_id'
    ) THEN
        ALTER TABLE users ADD COLUMN tenant_id INTEGER NOT NULL DEFAULT 1;
        CREATE INDEX idx_users_tenant_id ON users(tenant_id);
        
        RAISE NOTICE 'Added tenant_id column to users table';
    END IF;
END $$;

-- Row Level Security: Users can only view, insert, update, delete within their tenant
-- Note: We use a session-scoped config setting 'agencyos.tenant_id' that must be set via application logic
DROP POLICY IF EXISTS "Tenants can view users in their tenant" ON users;
CREATE POLICY "Tenants can view users in their tenant" ON users FOR SELECT 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER);

DROP POLICY IF EXISTS "Tenants can insert users in their tenant" ON users;
CREATE POLICY "Tenants can insert users in their tenant" ON users FOR INSERT 
    WITH CHECK (tenant_id = COALESCE((CURRENT_SETTING('agencyos.tenant_id')::INTEGER), 1));

DROP POLICY IF EXISTS "Tenants can update users in their tenant" ON users;
CREATE POLICY "Tenants can update users in their tenant" ON users FOR UPDATE 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER)
    WITH CHECK (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER);

DROP POLICY IF EXISTS "Tenants can delete users in their tenant" ON users;
CREATE POLICY "Tenants can delete users in their tenant" ON users FOR DELETE 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER);

-- Enable RLS on users table if not already enabled
ALTER TABLE users ENABLE ROW LEVEL SECURITY;

-- ============================================================
-- SYSTEM_ACTORS TABLE: Add tenant_id column and RLS policies  
-- ============================================================

-- Add tenant_id column if not exists (for system_actors, we'll add uuid type since agent IDs are typically unique identifiers)
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT FROM information_schema.columns 
        WHERE table_name = 'system_actors' 
        AND column_name = 'tenant_id'
    ) THEN
        ALTER TABLE system_actors ADD COLUMN tenant_id UUID NOT NULL DEFAULT gen_random_uuid();
        CREATE INDEX idx_system_actors_tenant_id ON system_actors(tenant_id);
        
        RAISE NOTICE 'Added tenant_id column to system_actors table';
    END IF;
END $$;

-- Row Level Security for system_actors  
DROP POLICY IF EXISTS "Tenants can view system actors in their tenant" ON system_actors;
CREATE POLICY "Tenants can view system actors in their tenant" ON system_actors FOR SELECT 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id'));

DROP POLICY IF EXISTS "Tenants can insert system actors in their tenant" ON system_actors;
CREATE POLICY "Tenants can insert system actors in their tenant" ON system_actors FOR INSERT 
    WITH CHECK (tenant_id = COALESCE((CURRENT_SETTING('agencyos.tenant_id')), '00000000-0000-0000-0000-000000000001'));

DROP POLICY IF EXISTS "Tenants can update system actors in their tenant" ON system_actors;
CREATE POLICY "Tenants can update system actors in their tenant" ON system_actors FOR UPDATE 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id'))
    WITH CHECK (tenant_id = CURRENT_SETTING('agencyos.tenant_id'));

DROP POLICY IF EXISTS "Tenants can delete system actors in their tenant" ON system_actors;
CREATE POLICY "Tenants can delete system actors in their tenant" ON system_actors FOR DELETE 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id'));

-- Enable RLS on system_actors table if not already enabled  
ALTER TABLE system_actors ENABLE ROW LEVEL SECURITY;

-- ============================================================
-- DEFAULT TENANT SETUP
-- ============================================================

-- Create default tenant (ID = 1) if it doesn't exist
-- This is a convention: tenant_id INTEGER, where 1 = primary/default tenant
INSERT INTO users (id, tenant_id, username, email, role, status, created_at)
SELECT 
    id,
    COALESCE(tenant_id, 1),
    username,
    email,
    role,
    status,
    created_at
FROM users
WHERE tenant_id IS NULL OR tenant_id = 1
ON CONFLICT (id) DO UPDATE SET 
    tenant_id = COALESCE(EXCLUDED.tenant_id, 1);

-- Create a dedicated "admin" user for the default tenant if they don't exist
INSERT INTO users (tenant_id, username, email, role, status)
VALUES (1, 'agencyos_admin', 'admin@agencyos.com', 'super_admin', 'active')
ON CONFLICT (username) DO NOTHING;

-- ============================================================
-- HELPER FUNCTION: Set Tenant Context
-- This function must be called BEFORE each tenant-scoped query
-- Called from application layer via: select agencyos.set_tenant_context('tenant-uuid')::text;
-- ============================================================

CREATE OR REPLACE FUNCTION agencyos.set_tenant_context(p_tenant_id UUID)
RETURNS void AS $$
BEGIN
    SET 'agencyos.tenant_id' = p_tenant_id::TEXT;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

COMMENT ON FUNCTION agencyos.set_tenant_context IS 'Sets the tenant context for Row Level Security - must be called before tenant-scoped queries';

