-- ============================================
-- FIX: Configure RLS Policies for Demo Access
-- ============================================

DROP POLICY IF EXISTS "Enable Read Access for Service Role" ON pending_requests;
DROP POLICY IF EXISTS "Enable Insert Access" ON pending_requests;
DROP POLICY IF EXISTS "Enable Delete Access" ON pending_requests;

-- Create permissive read policy for service role
CREATE POLICY "Enable Read Access for Demo" ON pending_requests FOR SELECT USING (true);

-- Enable insert for demo  
CREATE POLICY "Enable Insert Access for Demo" ON pending_requests FOR INSERT USING (true);

-- Enable delete for demo
CREATE POLICY "Enable Delete Access for Demo" ON pending_requests FOR DELETE USING (true);

-- Drop view and recreate with proper access
DROP VIEW IF EXISTS approval_requests;
CREATE OR REPLACE VIEW approval_requests AS
SELECT 
    id, action_hash, request_type::text as request_type,
    actor_id, scope_resource::jsonb as scope_resource,
    scope_environment::jsonb as scope_environment,
    submitted_at, status, risk_level::integer as risk_level,
    description
FROM pending_requests;

GRANT ALL ON approval_requests TO authenticated;
GRANT SELECT ON approval_requests TO service_role;

SELECT '✅ RLS policies fixed for demo access!' AS status;
