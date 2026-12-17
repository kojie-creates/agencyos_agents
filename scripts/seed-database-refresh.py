#!/usr/bin/env python3
import urllib.request
import json

# Refresh Supabase token to get a fresh service_role key
REFRESH_URL = "https://upqbjkgdiohyfoqzamkh.supabase.co/v1/auth/v3/token"
REFRESH_PAYLOAD = {
    "grant_type": "client_credentials",
    "audience": "supabase",
    "resource": "postgres", 
    "api_key": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InVwcWJqa2dkaW9oeWZvcXphbWtoIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTkzNTMxMjg1MCwiZXhwIjoyMDA5MDg4ODUwfQ.xLKh2ejcNelUCSFpLzFgclmpw9uM7GBPvfil2SVxc6Q",
    "database": "Orin"
}

print("\n🔄 Refreshing Supabase token...")
req = urllib.request.Request(REFRESH_URL, data=json.dumps(REFRESH_PAYLOAD).encode(), headers={"Content-Type": "application/json"}, method="POST")
resp = urllib.request.urlopen(req)
token_data = json.loads(resp.read().decode())

print(f"  ✅ Token refreshed - expires at: {token_data.get('access_token_expires_at', 'unknown')}")

API_KEY = token_data.get("access_token", "")
BASE_URL = "https://upqbjkgdiohyfoqzamkh.supabase.co/rest/v1"

headers = {
    "apikey": API_KEY,
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json"
}

# Demo users
users = [
    {"username": "alice.security", "email": "alice@agencyos.com", "role": "approver", "department": "Security", "status": "active"},
    {"username": "bob.compliance", "email": "bob@agencyos.com", "role": "compliance_officer", "department": "Compliance", "status": "active"},
    {"username": "charlie.devops", "email": "charlie@agencyos.com", "role": "developer", "department": "Engineering", "status": "active"},
    {"username": "diana.analyst", "email": "diana@agencyos.com", "role": "analyst", "department": "Data Science", "status": "active"}
]

# Demo pending requests
requests_data = [
    {"request_type": "deploy_production", "action_hash": "abc123demo-deploy-xxxxxx", "actor_id": "charlie.devops", "scope": {"resource": "api-server", "environment": "production"}, "risk_level": 3, "submitted_at": "2026-12-17T00:00:00Z", "status": "pending", "description": "Deploy v2.1.0 API"},
    {"request_type": "access_secrets", "action_hash": "xyz789demo-secrets-xxxxxx", "actor_id": "charlie.devops", "scope": {"resource": "vault-secrets", "environment": "production"}, "risk_level": 5, "submitted_at": "2026-12-17T00:00:00Z", "status": "pending", "description": "Access secret vault"},
    {"request_type": "database_migration", "action_hash": "def456demo-migrate-xxxxxx", "actor_id": "alice.security", "scope": {"resource": "users_db", "environment": "production"}, "risk_level": 2, "submitted_at": "2026-12-17T00:00:00Z", "status": "pending", "description": "Add audit columns"}
]

# Demo evidence items
evidence_data = [
    {"action_hash": requests_data[0]["action_hash"], "evidence_type": "deployment_plan", "file_path": "/artifacts/deploy-v2.1.0.yaml", "created_by": "charlie.devops", "submitted_at": "2026-12-17T00:00:00Z", "size_bytes": 45678, "checksum": "checksum-1", "status": "verified", "description": "Deployment manifest"},
    {"action_hash": requests_data[0]["action_hash"], "evidence_type": "security_scan", "file_path": "/artifacts/security-scan.json", "created_by": "diana.analyst", "submitted_at": "2026-12-17T00:00:00Z", "size_bytes": 123456, "checksum": "checksum-2", "status": "verified", "description": "Security scan"},
    {"action_hash": requests_data[1]["action_hash"], "evidence_type": "audit_log", "file_path": "/artifacts/secret-access.log", "created_by": "bob.compliance", "submitted_at": "2026-12-17T00:00:00Z", "size_bytes": 2345, "checksum": "checksum-3", "status": "pending_review", "description": "Secret access audit"},
    {"action_hash": requests_data[2]["action_hash"], "evidence_type": "migration_script", "file_path": "/artifacts/migrate-sql.sql", "created_by": "alice.security", "submitted_at": "2026-12-17T00:00:00Z", "size_bytes": 8765, "checksum": "checksum-4", "status": "verified", "description": "Migration script"}
]

print("\n📦 Seeding DEMO data into Supabase...")

# Insert users
for user in users:
    try:
        payload = {"data": [user], "upsert": False}
        req = urllib.request.Request(f"{BASE_URL}/users?count=exact", data=json.dumps(payload).encode(), headers=headers, method="POST")
        resp = urllib.request.urlopen(req)
        count = resp.read().decode()
        print(f"  ✅ {user['username']}: inserted (count: {count})")
    except Exception as e:
        print(f"  ⚠️  {user['username']}: {str(e)[:50]}")

# Insert pending requests  
for req in requests_data:
    try:
        payload = {"data": [req], "upsert": False}
        req_obj = urllib.request.Request(f"{BASE_URL}/pending_requests?count=exact", data=json.dumps(payload).encode(), headers=headers, method="POST")
        resp = urllib.request.urlopen(req_obj)
        count = resp.read().decode()
        print(f"  ✅ {req['request_type']}: inserted (count: {count})")
    except Exception as e:
        print(f"  ⚠️  Request: {str(e)[:50]}")

# Insert evidence items
for ev in evidence_data:
    try:
        payload = {"data": [ev], "upsert": False}
        req_obj = urllib.request.Request(f"{BASE_URL}/evidence_items?count=exact", data=json.dumps(payload).encode(), headers=headers, method="POST")
        resp = urllib.request.urlopen(req_obj)
        count = resp.read().decode()
        print(f"  ✅ Evidence: inserted (count: {count})")
    except Exception as e:
        print(f"  ⚠️  Evidence: {str(e)[:50]}")

print("\n" + "=" * 70)
print("  🎉 SEED DATA COMPLETE!")
print("=" * 70)
print("\n📋 Dashboard available at: http://localhost:8090")
