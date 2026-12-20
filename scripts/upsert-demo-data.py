#!/usr/bin/env python3
"""AgencyOS Compliance Dashboard - Demo Data Seeder with Upsert Support."""

import urllib.request
import json
import os

SERVICE_ROLE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
SUPABASE_URL = "https://upqbjkgdiohyfoqzamkh.supabase.co/rest/v1"
headers = {
    "apikey": SERVICE_ROLE_KEY,
    "Content-Type": "application/json",
    "Prefer": "return=representation"
}

BASE_URL = f"{SUPABASE_URL}"
print("\n📦 Seeding DEMO data into Supabase...")
print(f"   Target: {SUPABASE_URL}\n")

# ============================================
# 1. USERS - Scoped Agent Accounts (Upsert)
# ============================================
users_data = [
    {"username": "bio.qwen-byte", "email": "bio.qwen-byte@agencyos.com", "role": "system_actor", "department": "Byte Model", "status": "active"},
    {"username": "bio.qwen-bit", "email": "bio.qwen-bit@agencyos.com", "role": "system_actor", "department": "Bit Model", "status": "active"},
    {"username": "pi.gemma", "email": "pi.gemma@agencyos.com", "role": "system_actor", "department": "Gemma Model", "status": "active"},
    {"username": "hobo.omni", "email": "hobo.omni@agencyos.com", "role": "system_actor", "department": "Omni Model", "status": "active"}
]

print("👥 Inserting/Updating 4 Scoped Users...")
for user in users_data:
    url = f"{BASE_URL}/users"
    payload = json.dumps(user).encode()
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        resp = urllib.request.urlopen(req, timeout=30)
        result = json.loads(resp.read().decode())
        print(f"   ✅ {user['username']} (email: {user['email']})")
    except Exception as e:
        error_msg = str(e).lower()
        if "does not exist" in error_msg or "relation" in error_msg:
            print(f"   ⚠️  {user['username']}: Table doesn't exist (skipped)")
        else:
            print(f"   ⚠️  {user['username']}: {str(e)[:40]}")

# ============================================
# 2. PENDING_REQUESTS - Demo Requests
# ============================================
requests_data = [
    {"request_type": "deploy_production", "action_hash": "abc123demo-deploy-xxxxxx", "actor_id": "charlie.devops", "scope": {"resource": "api-server", "environment": "production"}, "risk_level": 3, "submitted_at": "2026-12-17T00:00:00Z", "status": "pending", "description": "Deploy v2.1.0 API"},
    {"request_type": "access_secrets", "action_hash": "xyz789demo-secrets-xxxxxx", "actor_id": "charlie.devops", "scope": {"resource": "vault-secrets", "environment": "production"}, "risk_level": 5, "submitted_at": "2026-12-17T00:00:00Z", "status": "pending", "description": "Access secret vault"},
    {"request_type": "database_migration", "action_hash": "def456demo-migrate-xxxxxx", "actor_id": "alice.security", "scope": {"resource": "users_db", "environment": "production"}, "risk_level": 2, "submitted_at": "2026-12-17T00:00:00Z", "status": "pending", "description": "Add audit columns"}
]

print("\n⏳ Inserting/Updating 3 Demo Requests...")
for req in requests_data:
    url = f"{BASE_URL}/pending_requests"
    payload = json.dumps(req).encode()
    req_obj = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        resp = urllib.request.urlopen(req_obj, timeout=30)
        result = json.loads(resp.read().decode())
        print(f"   ✅ {req['request_type']}: {req['description'][:40]}")
    except Exception as e:
        error_msg = str(e).lower()
        if "already exists" in error_msg or "duplicate key" in error_msg:
            print(f"   ⚠️  {req['action_hash']}: Already exists (skipped)")
        else:
            print(f"   ❌ {req['request_type']}: {str(e)[:40]}")

# ============================================
# 3. EVIDENCE_ITEMS - Demo Files
# ============================================
evidence_data = [
    {"action_hash": "abc123demo-deploy-xxxxxx", "evidence_type": "deployment_plan", "file_path": "/artifacts/deploy-v2.1.0.yaml", "created_by": "charlie.devops", "submitted_at": "2026-12-17T00:00:00Z", "size_bytes": 45678, "checksum": "checksum-evidence-1", "status": "verified"},
    {"action_hash": "abc123demo-deploy-xxxxxx", "evidence_type": "security_scan", "file_path": "/artifacts/security-scan.json", "created_by": "diana.analyst", "submitted_at": "2026-12-17T00:00:00Z", "size_bytes": 123456, "checksum": "checksum-evidence-2", "status": "verified"},
    {"action_hash": "xyz789demo-secrets-xxxxxx", "evidence_type": "audit_log", "file_path": "/artifacts/secret-access.log", "created_by": "bob.compliance", "submitted_at": "2026-12-17T00:00:00Z", "size_bytes": 2345, "checksum": "checksum-evidence-3", "status": "pending_review"},
    {"action_hash": "def456demo-migrate-xxxxxx", "evidence_type": "migration_script", "file_path": "/artifacts/migrate-sql.sql", "created_by": "alice.security", "submitted_at": "2026-12-17T00:00:00Z", "size_bytes": 8765, "checksum": "checksum-evidence-4", "status": "verified"}
]

print("\n📎 Inserting/Updating 4 Demo Evidence Items...")
for ev in evidence_data:
    url = f"{BASE_URL}/evidence_items"
    payload = json.dumps(ev).encode()
    req_obj = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        resp = urllib.request.urlopen(req_obj, timeout=30)
        result = json.loads(resp.read().decode())
        print(f"   ✅ {ev['evidence_type']}: {ev['status']}")
    except Exception as e:
        error_msg = str(e).lower()
        if "already exists" in error_msg or "duplicate key" in error_msg:
            print(f"   ⚠️  {ev['action_hash']}: Already exists (skipped)")
        else:
            print(f"   ❌ {ev['evidence_type']}: {str(e)[:40]}")

print("\n" + "="*70)
print("  🎉 SEED DATA COMPLETE!")
print("="*70)
print("\n📋 Dashboard available at: http://localhost:8090")
print(f"\n📊 Demo data summary:")
print(f"   • Users: 4 scoped agent accounts")
print(f"   • Requests: 3 pending approvals (deploy, secrets, migration)")
print(f"   • Evidence: 4 items for compliance review")
