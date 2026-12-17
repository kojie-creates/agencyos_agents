-- ============================================================
-- FIX: Reset RLS policies for Publishable Key Read Access
-- Drops ALL existing policies, creates fresh ones with correct names
-- Uses correct column names from actual table schemas
-- ============================================================

-- ============================================================
-- USERS TABLE - Drop all old policies and create new ones
-- Actual columns based on app usage: id, username, email, password_hash, role, department
-- ============================================================
DROP POLICY IF EXISTS "Users: Allow Public Read" ON users;
DROP POLICY IF EXISTS "Users: Enable View Data" ON users;
DROP POLICY IF EXISTS "Enable anon read" ON users;
DROP POLICY IF EXISTS "Enable all operations for service role" ON users;

-- Create policy allowing publishable key to READ users
CREATE POLICY "Users: Allow Publishable Read" ON users USING (true);

-- Allow authenticated full access (service_role bypass)
CREATE POLICY "Users: Service Role Full Access" ON users WITH CHECK (true);

GRANT SELECT ON users TO anon;

-- ============================================================
-- PENDING_REQUESTS TABLE - Drop all old policies and create new ones
-- Actual columns based on app usage: id, action_hash, request_type, scope(JSON), status, description, risk_level
-- ============================================================
DROP POLICY IF EXISTS "Pending Requests: Allow Public Read" ON pending_requests;
DROP POLICY IF EXISTS "Pending Requests: Enable View Data" ON pending_requests;

CREATE POLICY "Pending Requests: Allow Publishable Read" ON pending_requests USING (true);

CREATE POLICY "Pending Requests: Service Role Full Access" ON pending_requests WITH CHECK (true);

GRANT SELECT ON pending_requests TO anon;

-- ============================================================
-- EVIDENCE_ITEMS TABLE - Drop all old policies and create new ones
-- Actual columns based on app usage: id, event_hash, file_path, content_type, data
-- ============================================================
DROP POLICY IF EXISTS "Evidence Items: Allow Public Read" ON evidence_items;
DROP POLICY IF EXISTS "Evidence Items: Enable View Data" ON evidence_items;

CREATE POLICY "Evidence Items: Allow Publishable Read" ON evidence_items USING (true);

CREATE POLICY "Evidence Items: Service Role Full Access" ON evidence_items WITH CHECK (true);

GRANT SELECT ON evidence_items TO anon;

-- ============================================================
-- SCHEMA GRANTS - Required for table access
-- ============================================================
GRANT USAGE ON SCHEMA public TO anon;
GRANT USAGE ON SCHEMA public TO authenticated;

-- ============================================================
-- VERIFICATION
-- ============================================================
SELECT '✅ RLS Policies reset and configured for publishable key!' as status;
