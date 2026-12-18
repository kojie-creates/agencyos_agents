-- ============================================================
-- APPLY ALL RLS POLICIES FOR DEMO ACCESS
-- ============================================================

GRANT USAGE ON SCHEMA public TO anon;
GRANT USAGE ON SCHEMA public TO authenticated;

-- USERS TABLE - Allow anonymous read
DROP POLICY IF EXISTS "Users: Allow Public Read" ON users;
CREATE POLICY "Users: Allow Public Read" ON users USING (true);
DROP POLICY IF EXISTS "Users: Enable View Data" ON users;
CREATE POLICY "Users: Enable View Data" ON users FOR SELECT;
GRANT SELECT ON users TO anon;

-- PENDING_REQUESTS TABLE - Allow anonymous read
DROP POLICY IF EXISTS "Pending Requests: Allow All" ON pending_requests;
DROP POLICY IF EXISTS "Pending Requests: Enable View Data" ON pending_requests;
CREATE POLICY "Pending Requests: Allow Public Read" ON pending_requests USING (true);
CREATE POLICY "Pending Requests: Enable View Data" ON pending_requests FOR SELECT;
GRANT SELECT ON pending_requests TO anon;

-- EVIDENCE_ITEMS TABLE - Allow anonymous read  
DROP POLICY IF EXISTS "Evidence Items: Allow All" ON evidence_items;
DROP POLICY IF EXISTS "Evidence Items: Enable View Data" ON evidence_items;
CREATE POLICY "Evidence Items: Allow Public Read" ON evidence_items USING (true);
CREATE POLICY "Evidence Items: Enable View Data" ON evidence_items FOR SELECT;
GRANT SELECT ON evidence_items TO anon;

-- Service role policies for pending_requests
DROP POLICY IF EXISTS "Enable Read Access for Service Role" ON pending_requests;
DROP POLICY IF EXISTS "Enable Insert Access" ON pending_requests;
DROP POLICY IF EXISTS "Enable Delete Access" ON pending_requests;

CREATE POLICY "Enable Read Access for Demo" ON pending_requests FOR SELECT;
CREATE POLICY "Enable Insert Access for Demo" ON pending_requests FOR INSERT WITH CHECK (true);

-- Skip view creation - column structure needs to match actual table
-- GRANT ALL ON approval_requests TO authenticated;
-- GRANT SELECT ON approval_requests TO service_role;

SELECT '✅ RLS policies applied successfully!' as status;
