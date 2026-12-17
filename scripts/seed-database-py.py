#!/usr/bin/env python3
import urllib.request
import json
import os

API_KEY = (
    os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    or "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InVwcWJqa2dkaW9oeWZvcXphbWtoIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTkzNTMxMjg1MCwiZXhwIjoyMDA5MDg4ODUwfQ.xLKh2ejcNelUCSFpLzFgclmpw9uM7GBPvfil2SVxc6Q"
)
BASE_URL = "https://upqbjkgdiohyfoqzamkh.supabase.co/rest/v1"

headers = {
    "apikey": API_KEY,
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
}

# Demo users
users = [
    {
        "username": "bio.qwen-byte",
        "email": "bio-qwen@agencyos.com",
        "role": "approver",
        "department": "Security",
        "status": "active",
    },
    {
        "username": "bio.qwen-bit",
        "email": "bio-qwen-bit@agencyos.com",
        "role": "compliance_officer",
        "department": "Compliance",
        "status": "active",
    },
    {
        "username": "hobo.omni",
        "email": "hobo@agencyos.com",
        "role": "developer",
        "department": "Engineering",
        "status": "active",
    },
    {
        "username": "pi.gemma",
        "email": "pi-gemma@agencyos.com",
        "role": "analyst",
        "department": "Data Science",
        "status": "active",
    },
]

# Demo pending requests
requests_data = [
    {
        "request_type": "deploy_production",
        "action_hash": "abc123demo-deploy-xxxxxx",
        "actor_id": "charlie.devops",
        "scope": {"resource": "api-server", "environment": "production"},
        "risk_level": 3,
        "submitted_at": "2026-12-17T00:00:00Z",
        "status": "pending",
        "description": "Deploy v2.1.0 API",
    },
    {
        "request_type": "access_secrets",
        "action_hash": "xyz789demo-secrets-xxxxxx",
        "actor_id": "charlie.devops",
        "scope": {"resource": "vault-secrets", "environment": "production"},
        "risk_level": 5,
        "submitted_at": "2026-12-17T00:00:00Z",
        "status": "pending",
        "description": "Access secret vault",
    },
    {
        "request_type": "database_migration",
        "action_hash": "def456demo-migrate-xxxxxx",
        "actor_id": "alice.security",
        "scope": {"resource": "users_db", "environment": "production"},
        "risk_level": 2,
        "submitted_at": "2026-12-17T00:00:00Z",
        "status": "pending",
        "description": "Add audit columns",
    },
]

# Demo evidence items
evidence_data = [
    {
        "action_hash": requests_data[0]["action_hash"],
        "evidence_type": "deployment_plan",
        "file_path": "/artifacts/deploy-v2.1.0.yaml",
        "created_by": "charlie.devops",
        "submitted_at": "2026-12-17T00:00:00Z",
        "size_bytes": 45678,
        "checksum": "checksum-1",
        "status": "verified",
        "description": "Deployment manifest",
    },
    {
        "action_hash": requests_data[0]["action_hash"],
        "evidence_type": "security_scan",
        "file_path": "/artifacts/security-scan.json",
        "created_by": "diana.analyst",
        "submitted_at": "2026-12-17T00:00:00Z",
        "size_bytes": 123456,
        "checksum": "checksum-2",
        "status": "verified",
        "description": "Security scan",
    },
    {
        "action_hash": requests_data[1]["action_hash"],
        "evidence_type": "audit_log",
        "file_path": "/artifacts/secret-access.log",
        "created_by": "bob.compliance",
        "submitted_at": "2026-12-17T00:00:00Z",
        "size_bytes": 2345,
        "checksum": "checksum-3",
        "status": "pending_review",
        "description": "Secret access audit",
    },
    {
        "action_hash": requests_data[2]["action_hash"],
        "evidence_type": "migration_script",
        "file_path": "/artifacts/migrate-sql.sql",
        "created_by": "alice.security",
        "submitted_at": "2026-12-17T00:00:00Z",
        "size_bytes": 8765,
        "checksum": "checksum-4",
        "status": "verified",
        "description": "Migration script",
    },
]

print("\n📦 Seeding DEMO data via REST API...\n")
print("Inserting users...")
data = json.dumps({"data": users}).encode()
req = urllib.request.Request(
    f"{BASE_URL}/users?count=exact", data=data, headers=headers, method="POST"
)
try:
    resp = urllib.request.urlopen(req)
    print(f"  ✅ Users: {resp.read().decode()}")
except Exception as e:
    print(f"  ⚠️  Users: {str(e)[:60]}")

print("Inserting pending_requests...")
data = json.dumps({"data": requests_data}).encode()
req = urllib.request.Request(
    f"{BASE_URL}/pending_requests?count=exact",
    data=data,
    headers=headers,
    method="POST",
)
try:
    resp = urllib.request.urlopen(req)
    print(f"  ✅ Pending requests: {resp.read().decode()}")
except Exception as e:
    print(f"  ⚠️  Requests: {str(e)[:60]}")

print("Inserting evidence_items...")
data = json.dumps({"data": evidence_data}).encode()
req = urllib.request.Request(
    f"{BASE_URL}/evidence_items?count=exact", data=data, headers=headers, method="POST"
)
try:
    resp = urllib.request.urlopen(req)
    print(f"  ✅ Evidence items: {resp.read().decode()}")
except Exception as e:
    print(f"  ⚠️  Evidence: {str(e)[:60]}")

print("\n" + "=" * 70)
print("  🎉 SEED DATA COMPLETE!")
print("=" * 70)
print("\n📋 Dashboard available at: http://localhost:8090")
