-- ============================================
-- CREATE APPROVAL_REQUESTS VIEW
-- Bridges pending_requests table with UI naming convention
-- Uses only columns that exist in the actual schema
-- ============================================

CREATE OR REPLACE VIEW approval_requests AS
SELECT 
    id,
    action_hash,
    request_type as request_type,
    'system' as actor_id,
    '{}'::jsonb as scope_resource,
    '{}'::jsonb as scope_environment,
    submitted_at,
    status,
    COALESCE(CAST(risk_level AS INTEGER), 1) as risk_level,
    description
FROM pending_requests
ORDER BY submitted_at DESC;

-- Grant permissions on the view for service role
GRANT ALL PRIVILEGES ON approval_requests TO authenticated;

SELECT '✅ approval_requests view created successfully!' AS status;
