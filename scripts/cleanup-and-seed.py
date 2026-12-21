#!/usr/bin/env python3
"""Clean up demo data and reseed with unique values."""

import urllib.request
import json
import os

SERVICE_ROLE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
SUPABASE_URL = "https://upqbjkgdiohyfoqzamkh.supabase.co/rest/v1"
headers = {
    "apikey": SERVICE_ROLE_KEY,
    "Content-Type": "application/json",
}

BASE_URL = f"{SUPABASE_URL}"

print("\n🧹 Cleaning up demo data and reseeding...\n")

# ============================================
# DELETE EXISTING DEMO DATA
# ============================================

# Delete existing scoped users (by username)
print("👥 Deleting existing scoped users...")
for username in ["bio.qwen-byte", "bio.qwen-bit", "pi.gemma", "hobo.omni"]:
    try:
        url = f"{BASE_URL}/users"
        payload = json.dumps({"username": username}).encode()
        req = urllib.request.Request(url, data=payload, headers=headers, method="DELETE")
        resp = urllib.request.urlopen(req, timeout=30)
        result = json.loads(resp.read().decode())
        if "id" in result:
            print(f"   ✅ Deleted user: {username}")
    except Exception as e:
        error_msg = str(e).lower()
        if "does not exist" in error_msg or "relation" in error_msg:
            print(f"   ⚠️  {username}: Already deleted")
        else:
            print(f"   ⚠️  {username}: {str(e)[:40]}")

# Delete pending requests with demo action hashes
print("\n⏳ Deleting existing demo requests...")
for action_hash in ["abc123demo-deploy-xxxxxx", "xyz789demo-secrets-xxxxxx", "def456demo-migrate-xxxxxx"]:
    try:
        url = f"{BASE_URL}/pending_requests?filter=eq(action_hash%2C%22{action_hash}%22)"
        req = urllib.request.Request(url, headers=headers, method="DELETE")
        resp = urllib.request.urlopen(req, timeout=30)
        result = json.loads(resp.read().decode())
        deleted_count = result.get("count", 0)
        print(f"   ✅ Deleted {deleted_count} request(s) with hash: {action_hash[:20]}...")
    except Exception as e:
        error_msg = str(e).lower()
        if "does not exist" in error_msg or "relation" in error_msg:
            print(f"   ⚠️  action_hash {action_hash}: Not found")
        else:
            print(f"   ❌ Failed to delete {action_hash}: {str(e)[:40]}")

# ============================================
# RESEED USERS
# ============================================
print("\n👥 Re-seeding 4 Scoped Users...")
users_data = [
    {"username": "bio.qwen-byte", "email": "bio.qwen-byte@agencyos.com", "role": "system_actor", "department": "Byte Model", "status": "active"},
    {"username": "bio.qwen-bit", "email": "bio.qwen-bit@agencyos.com", "role": "system_actor", "department": "Bit Model", "status": "active"},
    {"username": "pi.gemma", "email": "pi.gemma@agencyos.com", "role": "system_actor", "department": "Gemma Model", "status": "active"},
    {"username": "hobo.omni", "email": "hobo.omni@agencyos.com", "role": "system_actor", "department": "Omni Model", "status": "active"}
]

headers["Prefer"] = "return=minimal"
for user in users_data:
    try:
        url = f"{BASE_URL}/users"
        payload = json.dumps(user).encode()
        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        resp = urllib.request.urlopen(req, timeout=30)
        result = json.loads(resp.read().decode())
        print(f"   ✅ {user['username']} (id: {result.get('id', 'N/A')[:8]}...)")
    except Exception as e:
        error_msg = str(e).lower()
        if "does not exist" in error_msg:
            print(f"   ❌ {user['username']}: Table doesn't exist")
        else:
            print(f"   ❌ {user['username']}: {str(e)[:40]}")

# ============================================
# RESEED PENDING REQUESTS (with UNIQUE action hashes)
# ============================================
print("\n⏳ Seeding 3 Pending Requests (unique hashes)...")
requests_data = [
    {"request_type": "deploy_production", "action_hash": "demo-req-20261217-001-deploy-prod", "actor_id": "charlie.devops", "scope": {"resource": "api-server", "environment": "production"}, "risk_level": 3, "submitted_at": "2026-12-17T00:00:00Z", "status": "pending", "description": "Deploy v2.1.0 API"},
    {"request_type": "access_secrets", "action_hash": "demo-req-20261217-002-access-vault", "actor_id": "charlie.devops", "scope": {"resource": "vault-secrets", "environment": "production"}, "risk_level": 5, "submitted_at": "2026-12-17T00:00:00Z", "status": "pending", "description": "Access secret vault"},
    {"request_type": "database_migration", "action_hash": "demo-req-20261217-003-migrate-db", "actor_id": "alice.security", "scope": {"resource": "users_db", "environment": "production"}, "risk_level": 2, "submitted_at": "2026-12-17T00:00:00Z", "status": "pending", "description": "Add audit columns"}
]

for req in requests_data:
    try:
        url = f"{BASE_URL}/pending_requests"
        payload = json.dumps(req).encode()
        req_obj = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        resp = urllib.request.urlopen(req_obj, timeout=30)
        result = json.loads(resp.read().decode())
        print(f"   ✅ {req['request_type']} (hash: {req['action_hash'][:25]}...)")
    except Exception as e:
        error_msg = str(e).lower()
        if "already exists" in error_msg or "duplicate key" in error_msg:
            print(f"   ⚠️  Already exists (skipped)")
        elif "does not exist" in error_msg:
            print(f"   ❌ Table doesn't exist")
        else:
            print(f"   ❌ Error: {str(e)[:40]}")

# ============================================
# RESEED EVIDENCE ITEMS
# ============================================
print("\n📎 Seeding 4 Evidence Items...")
evidence_data = [
    {"action_hash": "demo-req-20261217-001-deploy-prod", "evidence_type": "deployment_plan", "file_path": "/artifacts/deploy-v2.1.0.yaml", "created_by": "charlie.devops", "submitted_at": "2026-12-17T00:00:00Z", "size_bytes": 45678, "checksum": "checksum-evidence-1", "status": "verified"},
    {"action_hash": "demo-req-20261217-001-deploy-prod", "evidence_type": "security_scan", "file_path": "/artifacts/security-scan.json", "created_by": "diana.analyst", "submitted_at": "2026-12-17T00:00:00Z", "size_bytes": 123456, "checksum": "checksum-evidence-2", "status": "verified"},
    {"action_hash": "demo-req-20261217-002-access-vault", "evidence_type": "audit_log", "file_path": "/artifacts/secret-access.log", "created_by": "bob.compliance", "submitted_at": "2026-12-17T00:00:00Z", "size_bytes": 2345, "checksum": "checksum-evidence-3", "status": "pending_review"},
    {"action_hash": "demo-req-20261217-003-migrate-db", "evidence_type": "migration_script", "file_path": "/artifacts/migrate-sql.sql", "created_by": "alice.security", "submitted_at": "2026-12-17T00:00:00Z", "size_bytes": 8765, "checksum": "checksum-evidence-4", "status": "verified"}
]

for ev in evidence_data:
    try:
        url = f"{BASE_URL}/evidence_items"
        payload = json.dumps(ev).encode()
        req_obj = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        resp = urllib.request.urlopen(req_obj, timeout=30)
        result = json.loads(resp.read().decode())
        print(f"   ✅ {ev['evidence_type']}: {ev['status']}")
    except Exception as e:
        error_msg = str(e).lower()
        if "already exists" in error_msg or "duplicate key" in error_msg:
            print(f"   ⚠️  Already exists (skipped)")
        elif "does not exist" in error_msg:
            print(f"   ❌ Table doesn't exist")
        else:
            print(f"   ❌ Error: {str(e)[:40]}")

print("\n" + "="*70)
print("  🎉 CLEANUP + RESEED COMPLETE!")
print("="*70)
print("\n📋 Dashboard available at: http://localhost:8090")
print(f"\n📊 Demo data:")
print(f"   • Users: 4 scoped agents (bio.qwen-byte, bio.qwen-bit, pi.gemma, hobo.omni)")
print(f"   • Requests: 3 pending approvals")
print(f"   • Evidence: 4 items for review")
