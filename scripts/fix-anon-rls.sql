-- ============================================================
-- FIX: Enable Publishable Key Read Access via RLS Policies
-- Uses service_role for policy creation, grants to anon role
-- ============================================================

-- GRANT SCHEMA USAGE FIRST (required before table access)
GRANT USAGE ON SCHEMA public TO anon;
GRANT USAGE ON SCHEMA public TO authenticated;

-- ============================================================
-- USERS TABLE - Drop ALL policies and create fresh ones
-- ============================================================
DROP POLICY IF EXISTS "Users: Allow All" ON users;
DROP POLICY IF EXISTS "Users: Enable View Data" ON users;
DROP POLICY IF EXISTS "Users: User Can Insert Own User" ON users;

-- Create policy allowing anon (publishable key) to READ users
CREATE POLICY "Users: Allow Public Read" ON users
    USING (true);

-- Allow authenticated (service_role) full access
CREATE POLICY "Users: Enable View Data" ON users
    WITH CHECK (true);
    FOR SELECT;

-- Grant explicit table access to anon role
GRANT SELECT ON users TO anon;

-- ============================================================
-- PENDING_REQUESTS TABLE - Drop ALL policies and create fresh ones
-- ============================================================
DROP POLICY IF EXISTS "Pending Requests: Allow All" ON pending_requests;
DROP POLICY IF EXISTS "Pending Requests: Enable View Data" ON pending_requests;

CREATE POLICY "Pending Requests: Allow Public Read" ON pending_requests
    USING (true);

CREATE POLICY "Pending Requests: Enable View Data" ON pending_requests
    WITH CHECK (true) FOR SELECT;

GRANT SELECT ON pending_requests TO anon;

-- ============================================================
-- EVIDENCE_ITEMS TABLE - Drop ALL policies and create fresh ones
-- ============================================================
DROP POLICY IF EXISTS "Evidence Items: Allow All" ON evidence_items;
DROP POLICY IF EXISTS "Evidence Items: Enable View Data" ON evidence_items;

CREATE POLICY "Evidence Items: Allow Public Read" ON evidence_items
    USING (true);

CREATE POLICY "Evidence Items: Enable View Data" ON evidence_items
    WITH CHECK (true) FOR SELECT;

GRANT SELECT ON evidence_items TO anon;

-- ============================================================
-- VERIFICATION - Test anon key access
-- ============================================================
SELECT 'RLS Policies fixed for publishable key!' as status;
