-- ============================================
-- DROP AND RECREATE APPROVAL_REQUESTS VIEW
-- Fix RLS blocking and ensure correct schema
-- ============================================

-- Drop existing view if exists
DROP VIEW IF EXISTS approval_requests;

-- Create new view with permissive columns
CREATE OR REPLACE VIEW approval_requests AS
SELECT 
    id,
    action_hash,
    request_type::text as request_type,
    'system' as actor_id,
    '{}'::jsonb as scope_resource,
    '{}'::jsonb as scope_environment,
    submitted_at,
    status,
    COALESCE(risk_level, 0)::integer as risk_level,
    description
FROM pending_requests;

-- Grant permissions for service role access
GRANT ALL ON approval_requests TO authenticated;
GRANT SELECT ON approval_requests TO service_role;

SELECT '✅ approval_requests view recreated!' AS status;
