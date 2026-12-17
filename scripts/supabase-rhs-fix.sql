-- ============================================================
-- COMPREHENSIVE RLS FIX FOR AGENCYOS
-- Reset ALL policies and grants to enable publishable key access
-- Run this in Supabase Dashboard SQL Editor once
-- ============================================================

-- ============================================================
-- STEP 1: GRANT SCHEMA USAGE FIRST
-- ============================================================
GRANT USAGE ON SCHEMA public TO anon;
GRANT USAGE ON SCHEMA public TO authenticated;

-- ============================================================
-- STEP 2: USERS TABLE - Drop ALL old policies, create fresh ones
-- ============================================================
DROP POLICY IF EXISTS "Users: Allow Publishable Read" ON users;
DROP POLICY IF EXISTS "Users: Service Role Full Access" ON users;
DROP POLICY IF EXISTS "Enable anon read" ON users;
DROP POLICY IF EXISTS "Enable all operations for service role" ON users;
DROP POLICY IF EXISTS "Users: Allow Public Read" ON users;

-- Create permissive policy for publishable key (anon)
CREATE POLICY "Users: Allow Publishable Key Read" ON users USING (true);

-- Create policy for authenticated (service_role bypass)  
CREATE POLICY "Users: Service Role Bypass" ON users WITH CHECK (true);

GRANT SELECT ON users TO anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON users TO authenticated;

-- ============================================================
-- STEP 3: PENDING_REQUESTS TABLE - Drop ALL old policies
-- ============================================================
DROP POLICY IF EXISTS "Pending Requests: Allow Publishable Read" ON pending_requests;
DROP POLICY IF EXISTS "Pending Requests: Service Role Full Access" ON pending_requests;
DROP POLICY IF EXISTS "Pending Requests: Enable View Data" ON pending_requests;

CREATE POLICY "Pending Requests: Allow Publishable Key Read" ON pending_requests USING (true);
CREATE POLICY "Pending Requests: Service Role Bypass" ON pending_requests WITH CHECK (true);

GRANT SELECT ON pending_requests TO anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON pending_requests TO authenticated;

-- ============================================================
-- STEP 4: EVIDENCE_ITEMS TABLE - Drop ALL old policies  
-- ============================================================
DROP POLICY IF EXISTS "Evidence Items: Allow Publishable Read" ON evidence_items;
DROP POLICY IF EXISTS "Evidence Items: Service Role Full Access" ON evidence_items;
DROP POLICY IF EXISTS "Evidence Items: Enable View Data" ON evidence_items;

CREATE POLICY "Evidence Items: Allow Publishable Key Read" ON evidence_items USING (true);
CREATE POLICY "Evidence Items: Service Role Bypass" ON evidence_items WITH CHECK (true);

GRANT SELECT ON evidence_items TO anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON evidence_items TO authenticated;

-- ============================================================
-- STEP 5: APPROVALS TABLE (if exists) - Handle gracefully
-- ============================================================
DROP POLICY IF EXISTS "Approvals: Allow Publishable Read" ON approvals;
DROP POLICY IF EXISTS "Approvals: Service Role Bypass" ON approvals;
DROP POLICY IF EXISTS "Enable all operations for service role" ON approvals;

DO $$ 
BEGIN 
    IF EXISTS (SELECT FROM pg_tables WHERE tablename = 'approvals') THEN
        CREATE POLICY "Approvals: Allow Publishable Key Read" ON approvals USING (true);
        CREATE POLICY "Approvals: Service Role Bypass" ON approvals WITH CHECK (true);
        GRANT SELECT ON approvals TO anon;
    END IF;
END $$;

-- ============================================================
-- STEP 6: APPROVAL_REQUESTS VIEW - Grant access
-- ============================================================
DROP VIEW IF EXISTS approval_requests CASCADE;
CREATE OR REPLACE VIEW approval_requests AS
SELECT id, action_hash, request_type::text as request_type, actor_id, scope_resource::jsonb, 
       submitted_at, status, risk_level, description FROM pending_requests;

GRANT SELECT ON approval_requests TO anon;
GRANT SELECT ON approval_requests TO authenticated;

-- ============================================================
-- STEP 7: VERIFICATION
-- ============================================================
SELECT '✅ RLS Policies reset complete!' as step, 'All policies configured for publishable key' as status;
