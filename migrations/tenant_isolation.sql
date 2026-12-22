-- Migration: Adapt to users/system_actors schema with tenant-isolated RLS
-- Run this after confirming current table structures match expectations

-- ============================================================================
-- TENANT CONFIGURATION TABLE
-- ============================================================================
CREATE TABLE IF NOT EXISTS tenants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL UNIQUE,
    region TEXT DEFAULT 'us-east-1',
    jurisdiction TEXT,
    compliance_frameworks JSONB DEFAULT '{}',
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- USERS TABLE WITH TENANT-SCOPEd RLS
-- ============================================================================
CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    tenant_id UUID REFERENCES tenants(id) ON DELETE CASCADE,
    email TEXT NOT NULL UNIQUE,
    full_name TEXT,
    password_hash TEXT NOT NULL,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Row Level Security: Users can only access their own tenant's data
-- Note: CURRENT_SETTING returns a text string, not uuid type
CREATE POLICY "Tenants can view users in their tenant" ON users FOR SELECT USING (tenant_id::text = current_setting('agencyos.tenant_id', TRUE)::text);
CREATE POLICY "Tenants can insert users in their tenant" ON users FOR INSERT WITH CHECK (tenant_id = COALESCE((current_setting('agencyos.tenant_id', TRUE)::uuid), inserted.tenant_id));
CREATE POLICY "Tenants can update users in their tenant" ON users FOR UPDATE USING (tenant_id::text = current_setting('agencyos.tenant_id', TRUE)::text);
CREATE POLICY "Tenants can delete users in their tenant" ON users FOR DELETE USING (tenant_id::text = current_setting('agencyos.tenant_id', TRUE)::text);

-- Enable RLS
ALTER TABLE users ENABLE ROW LEVEL SECURITY;

-- ============================================================================
-- SYSTEM ACTORS TABLE WITH TENANT-SCOPEd RLS  
-- ============================================================================
CREATE TABLE IF NOT EXISTS system_actors (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES tenants(id) ON DELETE CASCADE,
    agent_profile TEXT NOT NULL,
    api_endpoint TEXT NOT NULL,
    capabilities JSONB DEFAULT '[]',
    is_active BOOLEAN DEFAULT true,
    rate_limit_per_minute INTEGER DEFAULT 60,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Row Level Security: Agents can only access their assigned tenant's data
CREATE POLICY "Tenants can view system actors in their tenant" ON system_actors FOR SELECT USING (tenant_id::text = current_setting('agencyos.tenant_id', TRUE)::text);
CREATE POLICY "Tenants can insert system actors in their tenant" ON system_actors FOR INSERT WITH CHECK (tenant_id = COALESCE((current_setting('agencyos.tenant_id', TRUE)::uuid), inserted.tenant_id));
CREATE POLICY "Tenants can update system actors in their tenant" ON system_actors FOR UPDATE USING (tenant_id::text = current_setting('agencyos.tenant_id', TRUE)::text);
CREATE POLICY "Tenants can delete system actors in their tenant" ON system_actors FOR DELETE USING (tenant_id::text = current_setting('agencyos.tenant_id', TRUE)::text);

-- Enable RLS
ALTER TABLE system_actors ENABLE ROW LEVEL SECURITY;
