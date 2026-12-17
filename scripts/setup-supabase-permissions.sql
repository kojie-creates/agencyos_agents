-- ================================================================
-- SUPABASE PERMISSION FIX SCRIPT
-- Purpose: Configure RLS policies to allow authenticated operations
-- Run this in Supabase SQL Editor or via pg_iserver
-- ================================================================

-- 1. Enable RLS on users table
ALTER TABLE users ENABLE ROW LEVEL SECURITY;

-- 2. Drop existing restrictive policies if they exist
DROP POLICY IF EXISTS "Enable public read access" ON users;
DROP POLICY IF EXISTS "Enable public insert access" ON users;
DROP POLICY IF EXISTS "Enable authenticated operations" ON users;

-- 3. Create permissive policies for development
-- Allow authenticated (service role) to do everything
CREATE POLICY "authenticated_full_access" ON users
    FOR ALL
    USING (true)
    WITH CHECK (true);

-- 4. Ensure schema permissions
GRANT USAGE ON SCHEMA public TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON users TO anon, authenticated;

-- 5. Same for pending_requests if it exists
DO $$ 
BEGIN
    IF EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'pending_requests') THEN
        ALTER TABLE pending_requests ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS "Enable public read access" ON pending_requests;
        DROP POLICY IF EXISTS "Enable authenticated operations" ON pending_requests;
        
        CREATE POLICY "authenticated_full_access" ON pending_requests
            FOR ALL
            USING (true)
            WITH CHECK (true);
            
        GRANT SELECT, INSERT, UPDATE, DELETE ON pending_requests TO anon, authenticated;
    END IF;
END $$;

-- 6. Same for approvals table if it exists  
DO $$ 
BEGIN
    IF EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'approvals') THEN
        ALTER TABLE approvals ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS "Enable public read access" ON approvals;
        DROP POLICY IF EXISTS "Enable authenticated operations" ON approvals;
        
        CREATE POLICY "authenticated_full_access" ON approvals
            FOR ALL
            USING (true)
            WITH CHECK (true);
            
        GRANT SELECT, INSERT, UPDATE, DELETE ON approvals TO anon, authenticated;
    END IF;
END $$;

SELECT 'RLS policies configured successfully' as status;
