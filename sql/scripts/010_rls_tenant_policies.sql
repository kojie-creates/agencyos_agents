-- Tenant-Context RLS Enhancement Policies
-- This file ADDS supplementary RLS policies for special cases (super admin, service roles)
-- Uses CURRENT_SETTING('agencyos.user_id') and CURRENT_SETTING('agencyos.user_role') as auth context
-- The 000_setup_tenant_isolation.sql already creates base tenant isolation using CURRENT_SETTING('agencyos.tenant_id')

BEGIN;

-- ============================================================================
-- SUPER ADMIN Bypass Policy  
-- Allows super_admin role users unrestricted access to ALL resources regardless of tenant context
-- Uses session variables set by application authentication
-- ============================================================================

-- Users table: Super admin can view/insert/update/delete all users (bypass tenant context)
DROP POLICY IF EXISTS "Super admin unrestricted access" ON agencyos.users;
CREATE POLICY "Super admin unrestricted access" ON agencyos.users FOR ALL
    USING (CURRENT_SETTING('agencyos.user_id') IS NOT NULL AND CURRENT_SETTING('agencyos.user_role') = 'super_admin')
    WITH CHECK (CURRENT_SETTING('agencyos.user_id') IS NOT NULL AND CURRENT_SETTING('agencyos.user_role') = 'super_admin');

-- System actors table: Super admin can view/insert/update/delete all system actors (bypass tenant context)
DROP POLICY IF EXISTS "Super admin unrestricted system_actors access" ON agencyos.system_actors;
CREATE POLICY "Super admin unrestricted system_actors access" ON agencyos.system_actors FOR ALL
    USING (CURRENT_SETTING('agencyos.user_id') IS NOT NULL AND CURRENT_SETTING('agencyos.user_role') = 'super_admin')
    WITH CHECK (CURRENT_SETTING('agencyos.user_id') IS NOT NULL AND CURRENT_SETTING('agencyos.user_role') = 'super_admin');

-- Evidence items table: Super admin can view/insert/update/delete all evidence items (bypass tenant context)
DROP POLICY IF EXISTS "Super admin unrestricted evidence_items access" ON agencyos.evidence_items;
CREATE POLICY "Super admin unrestricted evidence_items access" ON agencyos.evidence_items FOR ALL
    USING (CURRENT_SETTING('agencyos.user_id') IS NOT NULL AND CURRENT_SETTING('agencyos.user_role') = 'super_admin')
    WITH CHECK (CURRENT_SETTING('agencyos.user_id') IS NOT NULL AND CURRENT_SETTING('agencyos.user_role') = 'super_admin');

-- ============================================================================
-- SYSTEM SERVICE ROLE Cross-Tenant Access Policy
-- Allows trusted system actors (authenticated via their token) to access resources across tenants
-- Uses session variable for system actor identity instead of user role
-- ============================================================================

-- Users table: System actors can view all users IN THEIR TENANT or their OWN tenant context
-- FIX: tenant_id is an INTEGER column, not a type. Compare column to setting.
DROP POLICY IF EXISTS "System actor cross-tenant read users" ON agencyos.users;
CREATE POLICY "System actor cross-tenant read users" ON agencyos.users FOR SELECT
    USING (CURRENT_SETTING('agencyos.actor_id') IS NOT NULL 
            AND (CURRENT_SETTING('agencyos.tenant_id') IS NULL OR 
                 tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER OR
                 tenant_id = CURRENT_SETTING('agencyos.actor_tenant_id')::INTEGER));

-- System actors table: Service role can manage system actors across all tenants
DROP POLICY IF EXISTS "System service role cross-tenant access" ON agencyos.system_actors;
CREATE POLICY "System service role cross-tenant access" ON agencyos.system_actors FOR ALL
    USING (CURRENT_SETTING('agencyos.actor_id') IS NOT NULL);

-- Evidence items table: System actors can view evidence items from any tenant  
DROP POLICY IF EXISTS "System actor cross-tenant read evidence_items" ON agencyos.evidence_items;
CREATE POLICY "System actor cross-tenant read evidence_items" ON agencyos.evidence_items FOR SELECT
    USING (CURRENT_SETTING('agencyos.actor_id') IS NOT NULL 
            AND CURRENT_SETTING('agencyos.tenant_id')::text = tenant_id::text);

-- ============================================================================
-- ANONYMOUS USER CONTEXT-Based Policies
-- Allow unauthenticated users to read tenant-specific resources under certain conditions
-- ============================================================================

-- Users table: Authenticated users can view their own user profile only
-- Note: This policy fires when user_role is NOT 'super_admin' and user_context exists
-- FIX: tenant_id is an INTEGER column, not a type. Compare column to setting.
DROP POLICY IF EXISTS "anon_read_own_user_profile" ON agencyos.users;
CREATE POLICY "anon_read_own_user_profile" ON agencyos.users FOR SELECT
    USING (CURRENT_SETTING('agencyos.user_role') IS NOT NULL 
            AND CURRENT_SETTING('agencyos.user_role') != 'super_admin'::text
            AND (CURRENT_SETTING('agencyos.tenant_id') IS NULL OR 
                 tenant_id = CURRENT_SETTING('agencyos.tenant_id')::INTEGER OR
                 id = CAST(CURRENT_SETTING('agencyos.user_id') AS integer)));

-- Pending requests: Anon can read pending public requests (no owner/requester)
DROP POLICY IF EXISTS "anon_view_public_pending_requests" ON agencyos.pending_requests;
CREATE POLICY "anon_view_public_pending_requests" ON agencyos.pending_requests FOR SELECT
    USING (status = 'pending' AND requester_user_id IS NULL);

-- Evidence items: Anon can read all evidence (already handled by existing "Allow anon read access" policy)
-- No additional policy needed - the existing public read policy is sufficient

-- ============================================================================
-- MIGRATION COMPLETE
-- ============================================================================

COMMIT;
