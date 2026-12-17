-- ============================================
-- FIX: Recreate approval_requests without count issues
-- Use a simpler view that works with Supabase REST API
-- ============================================

DROP VIEW IF EXISTS approval_requests;

-- Create view matching pending_requests exactly
CREATE OR REPLACE VIEW approval_requests AS
SELECT 
    id,
    action_hash,
    request_type::text as request_type,
    actor_id,
    scope_resource::jsonb as scope_resource,
    scope_environment::jsonb as scope_environment,
    submitted_at,
    status,
    risk_level::integer as risk_level,
    description
FROM pending_requests
ORDER BY submitted_at DESC NULLS LAST;

-- Grant permissions
GRANT ALL ON approval_requests TO authenticated;
GRANT SELECT ON approval_requests TO service_role;

SELECT '✅ View recreated successfully!' AS status;
