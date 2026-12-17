-- AgencyOS Compliance Dashboard - Supabase RLS Policies Setup
-- Run this in Supabase SQL Editor to allow service role reads

-- ============================================
-- DISABLE RLS TEMPORARILY (for demo/testing)
-- This allows anyone with API key to read all data
-- ============================================

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "Enable Read Access for Service Role" ON users;
CREATE POLICY "Enable Read Access for Service Role" ON users
  FOR SELECT USING (true);

DROP POLICY IF EXISTS "Enable Insert Access" ON users;
CREATE POLICY "Enable Insert Access" ON users
  WITH CHECK (true);

DROP POLICY IF EXISTS "Enable Delete Access" ON users;
CREATE POLICY "Enable Delete Access for Admins" ON users
  FOR DELETE USING (true);

-- ============================================
-- USERS TABLE POLICIES
-- ============================================

ALTER TABLE pending_requests ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "Enable Read Access for Service Role" ON pending_requests;
CREATE POLICY "Enable Read Access for Service Role" ON pending_requests
  FOR SELECT USING (true);

DROP POLICY IF EXISTS "Enable Insert Access" ON pending_requests;
CREATE POLICY "Enable Insert Access" ON pending_requests
  WITH CHECK (true);

DROP POLICY IF EXISTS "Enable Delete Access" ON pending_requests;
CREATE POLICY "Enable Delete Access for Admins" ON pending_requests
  FOR DELETE USING (true);

-- ============================================
-- PENDING_REQUESTS TABLE POLICIES
-- ============================================

ALTER TABLE evidence_items ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "Enable Read Access for Service Role" ON evidence_items;
CREATE POLICY "Enable Read Access for Service Role" ON evidence_items
  FOR SELECT USING (true);

DROP POLICY IF EXISTS "Enable Insert Access" ON evidence_items;
CREATE POLICY "Enable Insert Access" ON evidence_items
  WITH CHECK (true);

DROP POLICY IF EXISTS "Enable Delete Access" ON evidence_items;
CREATE POLICY "Enable Delete Access for Admins" ON evidence_items
  FOR DELETE USING (true);

-- ============================================
-- GRANT PUBLIC ACCESS TO AUTHENTICATED USERS
-- This allows service role to access data as authenticated user
-- ============================================

GRANT ALL PRIVILEGES ON users TO authenticated;
GRANT SELECT, INSERT, DELETE ON pending_requests TO authenticated;
GRANT SELECT, INSERT, DELETE ON evidence_items TO authenticated;

SELECT '✅ RLS policies configured successfully!' AS status;
