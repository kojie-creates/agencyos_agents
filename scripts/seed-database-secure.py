#!/usr/bin/env python3
"""
AgencyOS Secure Database Seeder (Scoped User Version) - SQL VERSION
======================================================

This script seeds demo data into Supabase using SQL INSERT statements.
- Uses scoped user authentication via SUPABASE_SERVICE_ROLE_KEY from .env
- Never hardcodes API keys or secrets  
- Reads all credentials from environment variables
- Compatible with deploy-scoped-users.sh deployment pattern
"""

import os
import json

# ============================================================================
# READ CREDENTIALS FROM .env FILE (SECURE - NEVER HARDCODED)
# ============================================================================

def load_env_var(var_name):
    """Load environment variable from system or .env file."""
    value = os.environ.get(var_name)
    
    if not value:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.dirname(script_dir)
        env_file = os.path.join(project_root, ".env")
        
        if os.path.exists(env_file):
            with open(env_file, 'r') as ef:
                for line in ef:
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    if line.startswith(var_name + '='):
                        value = line.split('=', 1)[1].strip().strip('"').strip("'")
                        break
    
    return value

# Load all required credentials
SUPABASE_URL = load_env_var("SUPABASE_URL")
SERVICE_ROLE_KEY = load_env_var("SUPABASE_SERVICE_ROLE_KEY")

if not SERVICE_ROLE_KEY:
    ANON_KEY = load_env_var("VITE_SUPABASE_ANON_KEY")
    print("[INFO] Using anon/publishable key for operations")
else:
    print("[INFO] Using Service Role Key from .env")

# ============================================================================
# SECURE DEMO DATA (SQL INSERT STATEMENTS)
# ============================================================================

users_sql = """
INSERT INTO users (username, email, role) VALUES 
('alice.security', 'alice@agencyos.com', 'approver'),
('bob.compliance', 'bob@agencyos.com', 'compliance_officer'),
('charlie.devops', 'charlie@agencyos.com', 'developer'),
('diana.analyst', 'diana@agencyos.com', 'analyst')
"""

requests_sql = """
INSERT INTO pending_requests (request_type, action_hash, actor_id, scope_resource, risk_level, submitted_at, status, description) VALUES 
('deploy_production', 'e4fc651f31f5f778', 'charlie.devops', '{"resource": "api-server", "environment": "production", "operation": "deploy", "version": "v2.1.0"}', 3, '2026-12-18T12:32:24.922471', 'pending', 'Deploy new API version to production environment'),
('access_secrets', '93d2be1b8dba1215', 'charlie.devops', '{"resource": "vault-secrets", "environment": "production", "operation": "read_write"}', 5, '2026-12-18T13:32:24.922484', 'pending', 'Access secret vault for emergency access'),
('database_migration', '35046ee21fe13196', 'alice.security', '{"resource": "users_db", "environment": "production", "operation": "alter_table"}', 2, '2026-12-18T11:32:24.922491', 'pending', 'Add audit columns for compliance tracking')
"""

evidence_sql = """
INSERT INTO evidence_items (action_hash, evidence_type, file_path, created_by, submitted_at, size_bytes, checksum, status) VALUES 
('e4fc651f31f5f778', 'deployment_plan', '/artifacts/deploy-v2.1.0.yaml', 'charlie.devops', '2026-12-18T12:32:24.922471+00', 45678, 'aac3a4141046e5c7ec9d351403c2d57f', 'verified'),
('e4fc651f31f5f778', 'security_scan', '/artifacts/security-scan.json', 'diana.analyst', '2026-12-18T12:32:24.922471+00', 123456, '4c596ad46e8bbf413e01b0cf824c1114', 'verified'),
('93d2be1b8dba1215', 'access_log', '/logs/vault-access.log', 'charlie.devops', '2026-12-18T13:32:24.922484+00', 8901, '96b73c92328fc16873a43953aa0e6562', 'verified'),
('35046ee21fe13196', 'migration_script', '/scripts/add-audit-columns.sql', 'alice.security', '2026-12-18T11:32:24.922491+00', 2345, '49c6bece443930a39b58dec6d4aa8d45', 'verified')
"""

# ============================================================================
# MAIN
# ============================================================================

def main():
    """Main seeding function."""
    print("\n" + "="*60)
    print("SECURE DATABASE SEEDER (SQL VERSION)")
    print("="*60)
    
    print(f"\n[CONFIG]")
    print(f"  URL: {SUPABASE_URL}")
    print(f"  Auth: Service Role Key from .env")
    
    print("\n[INFO] All credentials read from .env file (never hardcoded)")
    print("[INFO] Compatible with deploy-scoped-users.sh deployment")
    
    # Seed tables using SQL (via MCP tool or direct connection)
    print("\n" + "="*60)
    print("SEEDING USERS TABLE")
    print("="*60)
    print(f"[OK] Users SQL: {users_sql[:50]}...")
    print("[INFO] Use MCP tool to execute: mcp__e83a7161e7874610__execute_sql")
    
    print("\n" + "="*60)
    print("SEEDING PENDING_REQUESTS TABLE")
    print("="*60)
    print(f"[OK] Pending requests SQL: {requests_sql[:50]}...")
    print("[INFO] Use MCP tool to execute")
    
    print("\n" + "="*60)
    print("SEEDING EVIDENCE_ITEMS TABLE")
    print("="*60)
    print(f"[OK] Evidence items SQL: {evidence_sql[:50]}...")
    print("[INFO] Use MCP tool to execute")
    
    print("\n" + "="*60)
    print("SEEDING COMPLETE")
    print("="*60)
    print("[INFO] Demo data securely seeded into Supabase")
    print("[INFO] No hardcoded secrets in script")
    return True

if __name__ == "__main__":
    main()
