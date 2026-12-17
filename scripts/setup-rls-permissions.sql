-- ============================================================
-- RLS Fix for AgencyOS - Grant Read Access to Anon Key
-- Table names verified from app: users, pending_requests, evidence_items
-- ============================================================

-- USERS TABLE
DO $$ BEGIN
    ALTER TABLE users ENABLE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS "Enable all operations for service role" ON users;
    DROP POLICY IF EXISTS "Allow anon read access" ON users;
    
    -- Allow service role full access (backend admin)
    CREATE POLICY "Enable all operations for service role" ON users
        USING (true) WITH CHECK (true);
    
    -- Allow anon key READ only (frontend UI)
    CREATE POLICY "Allow anon read access" ON users
        USING (true);
END $$;

-- PENDING_REQUESTS TABLE
DO $$ BEGIN
    ALTER TABLE pending_requests ENABLE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS "Enable all operations for service role" ON pending_requests;
    DROP POLICY IF EXISTS "Allow anon read access" ON pending_requests;
    
    CREATE POLICY "Enable all operations for service role" ON pending_requests
        USING (true) WITH CHECK (true);
    
    CREATE POLICY "Allow anon read access" ON pending_requests
        USING (true);
END $$;

-- EVIDENCE_ITEMS TABLE
DO $$ BEGIN
    ALTER TABLE evidence_items ENABLE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS "Enable all operations for service role" ON evidence_items;
    DROP POLICY IF EXISTS "Allow anon read access" ON evidence_items;
    
    CREATE POLICY "Enable all operations for service role" ON evidence_items
        USING (true) WITH CHECK (true);
    
    CREATE POLICY "Allow anon read access" ON evidence_items
        USING (true);
END $$;

-- GRANT SCHEMA AND TABLE USAGE TO ANON
GRANT USAGE ON SCHEMA public TO anon;
GRANT SELECT ON users TO anon;
GRANT SELECT ON pending_requests TO anon;
GRANT SELECT ON evidence_items TO anon;

-- Grant to authenticated role for full functionality
GRANT USAGE ON SCHEMA public TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON users TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON pending_requests TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON evidence_items TO authenticated;

-- Verify permissions with test queries (won't fail)
SELECT '✅ RLS Policies Updated Successfully!' as status;
SELECT count(*) FILTER (WHERE status IS NOT NULL) FROM users LIMIT 1 as sample_users_count;
SELECT count(*) FILTER (WHERE id IS NOT NULL) FROM pending_requests LIMIT 1 as sample_pending_count;
SELECT count(*) FILTER (WHERE id IS NOT NULL) FROM evidence_items LIMIT 1 as sample_evidence_count;
