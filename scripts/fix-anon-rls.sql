-- ============================================================
-- FIX: Enable Publishable Key Read Access via RLS Policies
-- Uses service_role for policy creation, grants to anon role
-- ============================================================

GRANT USAGE ON SCHEMA public TO anon;
GRANT USAGE ON SCHEMA public TO authenticated;

-- USERS TABLE
DROP POLICY IF EXISTS "Users: Allow Public Read" ON users;
CREATE POLICY "Users: Allow Public Read" ON users USING (true);
DROP POLICY IF EXISTS "Users: Enable View Data" ON users;
CREATE POLICY "Users: Enable View Data" ON users FOR SELECT;
GRANT SELECT ON users TO anon;

-- PENDING_REQUESTS TABLE
DROP POLICY IF EXISTS "Pending Requests: Allow All" ON pending_requests;
DROP POLICY IF EXISTS "Pending Requests: Enable View Data" ON pending_requests;
CREATE POLICY "Pending Requests: Allow Public Read" ON pending_requests USING (true);
CREATE POLICY "Pending Requests: Enable View Data" ON pending_requests FOR SELECT;
GRANT SELECT ON pending_requests TO anon;

-- EVIDENCE_ITEMS TABLE  
DROP POLICY IF EXISTS "Evidence Items: Allow All" ON evidence_items;
DROP POLICY IF EXISTS "Evidence Items: Enable View Data" ON evidence_items;
CREATE POLICY "Evidence Items: Allow Public Read" ON evidence_items USING (true);
CREATE POLICY "Evidence Items: Enable View Data" ON evidence_items FOR SELECT;
GRANT SELECT ON evidence_items TO anon;

SELECT 'RLS policies fixed for publishable key!' as status;
