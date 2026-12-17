-- AgencyOS Demo Data - Manual SQL Seed Script
-- Run this in Supabase SQL Editor with your new API key

-- Users (4 demo users for compliance dashboard)
INSERT INTO users (username, email, role, department, status) VALUES
  ('alice.security', 'alice@agencyos.com', 'approver', 'Security', 'active'),
  ('bob.compliance', 'bob@agencyos.com', 'compliance_officer', 'Compliance', 'active'),
  ('charlie.devops', 'charlie@agencyos.com', 'developer', 'Engineering', 'active'),
  ('diana.analyst', 'diana@agencyos.com', 'analyst', 'Data Science', 'active')
ON CONFLICT(username) DO NOTHING;

-- Pending Requests (3 for approval testing)
INSERT INTO pending_requests (request_type, action_hash, actor_id, scope_resource, scope_environment, scope_operation, risk_level, submitted_at, status, description) VALUES
  ('deploy_production', 'abc123demo-deploy-xxxxxx', 'charlie.devops', 'api-server', 'production', 'deploy', 3, NOW(), 'pending', 'Deploy v2.1.0 API to production'),
  ('access_secrets', 'xyz789demo-secrets-xxxxxx', 'charlie.devops', 'vault-secrets', 'production', 'read_write', 5, NOW(), 'pending', 'Request access to secret vault'),
  ('database_migration', 'def456demo-migrate-xxxxxx', 'alice.security', 'users_db', 'production', 'schema_migration', 2, NOW(), 'pending', 'Add audit columns to users table')
ON CONFLICT(action_hash) DO NOTHING;

-- Evidence Items (4 for review testing)
INSERT INTO evidence_items (action_hash, evidence_type, file_path, created_by, submitted_at, size_bytes, checksum, status, description) VALUES
  ('abc123demo-deploy-xxxxxx', 'deployment_plan', '/artifacts/deploy-v2.1.0.yaml', 'charlie.devops', NOW(), 45678, 'checksum-evidence-1', 'verified', 'Deployment manifest for v2.1.0'),
  ('abc123demo-deploy-xxxxxx', 'security_scan', '/artifacts/security-scan.json', 'diana.analyst', NOW(), 123456, 'checksum-evidence-2', 'verified', 'Security scan - 0 critical issues'),
  ('xyz789demo-secrets-xxxxxx', 'audit_log', '/artifacts/secret-access.log', 'bob.compliance', NOW(), 2345, 'checksum-evidence-3', 'pending_review', 'Secret access audit log'),
  ('def456demo-migrate-xxxxxx', 'migration_script', '/artifacts/migrate-sql.sql', 'alice.security', NOW(), 8765, 'checksum-evidence-4', 'verified', 'Migration script with audit columns')
ON CONFLICT(action_hash) DO NOTHING;

-- Verification
SELECT 
  (SELECT COUNT(*) FROM users) as user_count,
  (SELECT COUNT(*) FROM pending_requests) as requests_count,
  (SELECT COUNT(*) FROM evidence_items) as evidence_count;
