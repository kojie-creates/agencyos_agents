-- ============================================================================
-- TENANT ISOLATION MIGRATION - Apply to Live Supabase Instance
-- ============================================================================
-- Run this in Supabase Dashboard SQL Editor:
-- https://app.supabase.com/project/upqbjkgdiohyfoqzamkh/sql
--
-- IMPORTANT: This migration adds tenant_id columns and RLS policies to
-- existing users and system_actors tables. It will NOT modify data you've
-- already committed - you may need to update existing user records manually.
-- ============================================================================

-- -----------------------------------------------------------------------------
-- STEP 0: Create agencyos schema for tenant isolation functions
-- -----------------------------------------------------------------------------

CREATE SCHEMA IF NOT EXISTS agencyos;

-- -----------------------------------------------------------------------------
-- STEP 1: Add tenant_id column to users table
-- -----------------------------------------------------------------------------

ALTER TABLE users ADD COLUMN IF NOT EXISTS tenant_id INTEGER NOT NULL DEFAULT 1;
CREATE INDEX IF NOT EXISTS idx_users_tenant_id ON users(tenant_id);

-- -----------------------------------------------------------------------------
-- STEP 2: Add tenant_id column to system_actors table
-- -----------------------------------------------------------------------------

ALTER TABLE system_actors ADD COLUMN IF NOT EXISTS tenant_id UUID NOT NULL DEFAULT gen_random_uuid();
CREATE INDEX IF NOT EXISTS idx_system_actors_tenant_id ON system_actors(tenant_id);

-- -----------------------------------------------------------------------------
-- STEP 3: Drop and recreate RLS policies for users table
-- -----------------------------------------------------------------------------

DROP POLICY IF EXISTS "Tenants can view users in their tenant" ON users;
CREATE POLICY "Tenants can view users in their tenant" ON users FOR SELECT 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER);

DROP POLICY IF EXISTS "Tenants can insert users in their tenant" ON users;
CREATE POLICY "Tenants can insert users in their tenant" ON users FOR INSERT 
    WITH CHECK (tenant_id = COALESCE((CURRENT_SETTING('agencyos.tenant_id')::TEXT)::INTEGER, 1));

DROP POLICY IF EXISTS "Tenants can update users in their tenant" ON users;
CREATE POLICY "Tenants can update users in their tenant" ON users FOR UPDATE 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER)
    WITH CHECK (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER);

DROP POLICY IF EXISTS "Tenants can delete users in their tenant" ON users;
CREATE POLICY "Tenants can delete users in their tenant" ON users FOR DELETE 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER);

ALTER TABLE users ENABLE ROW LEVEL SECURITY;

-- -----------------------------------------------------------------------------
-- STEP 4: Drop and recreate RLS policies for system_actors table
-- -----------------------------------------------------------------------------

DROP POLICY IF EXISTS "Tenants can view system actors in their tenant" ON system_actors;
CREATE POLICY "Tenants can view system actors in their tenant" ON system_actors FOR SELECT 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::TEXT::UUID);

DROP POLICY IF EXISTS "Tenants can insert system actors in their tenant" ON system_actors;
CREATE POLICY "Tenants can insert system actors in their tenant" ON system_actors FOR INSERT 
    WITH CHECK (tenant_id = COALESCE(CURRENT_SETTING('agencyos.tenant_id')::TEXT::UUID, '00000000-0000-0000-0000-000000000001'::UUID));

DROP POLICY IF EXISTS "Tenants can update system actors in their tenant" ON system_actors;
CREATE POLICY "Tenants can update system actors in their tenant" ON system_actors FOR UPDATE 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::TEXT::UUID)
    WITH CHECK (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::TEXT::UUID);

DROP POLICY IF EXISTS "Tenants can delete system actors in their tenant" ON system_actors;
CREATE POLICY "Tenants can delete system actors in their tenant" ON system_actors FOR DELETE 
    USING (tenant_id = CURRENT_SETTING('agencyos.tenant_id')::TEXT::UUID);

ALTER TABLE system_actors ENABLE ROW LEVEL SECURITY;

-- -----------------------------------------------------------------------------
-- STEP 5: Migrate existing users to default tenant (ID = 1)
-- This assigns all existing records to the primary/default tenant
-- -----------------------------------------------------------------------------

UPDATE users 
SET tenant_id = COALESCE(tenant_id, 1);

-- -----------------------------------------------------------------------------
-- STEP 6: Create dedicated admin user for default tenant
-- -----------------------------------------------------------------------------

-- STEP 6: Create dedicated admin user for default tenant
-- First delete any existing admin, then insert fresh copy (allows re-running migration)
DELETE FROM users WHERE username = 'agencyos_admin';

INSERT INTO users (tenant_id, username, email, role, status)
VALUES (1, 'agencyos_admin', 'admin@agencyos.com', 'super_admin', 'active');

-- Note: To use tenant isolation in your application, set this context BEFORE each query:
--   SET "agencyos.tenant_id" = 'your-tenant-uuid-here';
