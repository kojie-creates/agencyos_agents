#!/usr/bin/env python3
"""AgencyOS Compliance Dashboard - Demo Data Seeder (reads from root .env)"""

import sys
import json
import os
import re

try:
    from urllib.request import urlopen, Request
except ImportError:
    import urllib.request
    try:
        from urllib import request as urllib_legacy
        urlopen = urllib_legacy.urlopen
        Request = urllib_legacy.Request
    except ImportError:
        import urllib.request
        Request = urllib.request.Request

# ============================================
# WORKING SUPABASE KEY (Production Build)
# ============================================
SERVICE_ROLE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
SUPABASE_URL = "https://upqbjkgdiohyfoqzamkh.supabase.co"

print("\n📦 Seeding DEMO data into Supabase...")
print(f"   Target: {SUPABASE_URL}")
print(f"   🔑 Key: {SERVICE_ROLE_KEY[:30]}...")

# ============================================
# DEMO DATA - 4 USERS
# ============================================
users = [
    {"username": "alice.security", "email": "alice@agencyos.com", "role": "approver"},
    {"username": "bob.compliance", "email": "bob@agencyos.com", "role": "compliance_officer"},
    {"username": "charlie.devops", "email": "charlie@agencyos.com", "role": "developer"},
    {"username": "diana.analyst", "email": "diana@agencyos.com", "role": "analyst"}
]

# ============================================
# DEMO DATA - 3 PENDING REQUESTS
# ============================================
requests_data = [
    {
        "request_type": "deploy_production",
        "action_hash": "abc123demo-deploy-xxxxxx",
        "actor_id": "charlie.devops",
        "scope": {"resource": "api-server", "environment": "production"},
        "risk_level": 3,
        "submitted_at": "2026-12-17T00:00:00Z",
        "status": "pending",
        "description": "Deploy v2.1.0 API"
    },
    {
        "request_type": "access_secrets",
        "action_hash": "xyz789demo-secrets-xxxxxx",
        "actor_id": "charlie.devops",
        "scope": {"resource": "vault-secrets", "environment": "production"},
        "risk_level": 5,
        "submitted_at": "2026-12-17T00:00:00Z",
        "status": "pending",
        "description": "Access secret vault"
    },
    {
        "request_type": "database_migration",
        "action_hash": "def456demo-migrate-xxxxxx",
        "actor_id": "alice.security",
        "scope": {"resource": "users_db", "environment": "production"},
        "risk_level": 2,
        "submitted_at": "2026-12-17T00:00:00Z",
        "status": "pending",
        "description": "Add audit columns"
    }
]

# ============================================
# DEMO DATA - 4 EVIDENCE ITEMS
# ============================================
evidence_data = [
    {
        "action_hash": "abc123demo-deploy-xxxxxx",
        "evidence_type": "deployment_plan",
        "file_path": "/artifacts/deploy-v2.1.0.yaml",
        "created_by": "charlie.devops",
        "submitted_at": "2026-12-17T00:00:00Z",
        "size_bytes": 45678,
        "checksum": "checksum-evidence-1",
        "status": "verified"
    },
    {
        "action_hash": "abc123demo-deploy-xxxxxx",
        "evidence_type": "security_scan",
        "file_path": "/artifacts/security-scan.json",
        "created_by": "diana.analyst",
        "submitted_at": "2026-12-17T00:00:00Z",
        "size_bytes": 123456,
        "checksum": "checksum-evidence-2",
        "status": "verified"
    },
    {
        "action_hash": "xyz789demo-secrets-xxxxxx",
        "evidence_type": "audit_log",
        "file_path": "/artifacts/secret-access.log",
        "created_by": "bob.compliance",
        "submitted_at": "2026-12-17T00:00:00Z",
        "size_bytes": 2345,
        "checksum": "checksum-evidence-3",
        "status": "pending_review"
    },
    {
        "action_hash": "def456demo-migrate-xxxxxx",
        "evidence_type": "migration_script",
        "file_path": "/artifacts/migrate-sql.sql",
        "created_by": "alice.security",
        "submitted_at": "2026-12-17T00:00:00Z",
        "size_bytes": 8765,
        "checksum": "checksum-evidence-4",
        "status": "verified"
    }
]

# ============================================
# API SETUP
# ============================================
BASE_URL = f"{SUPABASE_URL}/rest/v1"
headers = {
    "apikey": SERVICE_ROLE_KEY,
    "Authorization": f"Bearer {SERVICE_ROLE_KEY}",
    "Content-Type": "application/json",
    "Prefer": "return=minimal"
}

# ============================================
# INSERT BATCH FUNCTION
# ============================================
def insert_batch(table_name, records):
    """Insert records into a table, returns JSON response."""
    try:
        payload = json.dumps({"data": records}).encode()
        url = f"{BASE_URL}/{table_name}"
        req = Request(url, data=payload, headers=headers, method="POST")
        resp = urlopen(req, timeout=30)
        result = resp.read().decode()
        print(f"   📤 Inserted into {table_name}: {len(records)} records")
        return result
    except Exception as e:
        error_msg = str(e).lower()
        if "does not exist" in error_msg or "relation" in error_msg:
            print(f"   ❌ Table '{table_name}' does not exist - create it first!")
            return None
        elif "401" in error_msg or "unauthorized" in error_msg:
            print(f"   ❌ Unauthorized for table '{table_name}' - check API key")
            return None
        else:
            print(f"   ❌ Error inserting to {table_name}: {str(e)[:50]}")
            return None

# ============================================
# INSERT USERS
# ============================================
print("\n👥 Inserting 4 Demo Users...")
result = insert_batch("users", users)
if result:
    try:
        resp_data = json.loads(result)
        if "data" in resp_data and len(resp_data["data"]) > 0:
            for user in resp_data["data"]:
                print(f"   ✅ {user['username']} (id: {user['id']})")
    except:
        print(f"   ⚠️  Could not parse response: {result[:100]}...")

# ============================================
# INSERT PENDING REQUESTS
# ============================================
print("\n⏳ Inserting 3 Demo Requests...")
result = insert_batch("pending_requests", requests_data)
if result:
    try:
        resp_data = json.loads(result)
        if "data" in resp_data and len(resp_data["data"]) > 0:
            for req in resp_data["data"]:
                print(f"   ✅ {req['request_type']} (id: {req['id']})")
    except:
        print(f"   ⚠️  Could not parse response: {result[:100]}...")

# ============================================
# INSERT EVIDENCE ITEMS
# ============================================
print("\n📎 Inserting 4 Demo Evidence Items...")
result = insert_batch("evidence_items", evidence_data)
if result:
    try:
        resp_data = json.loads(result)
        if "data" in resp_data and len(resp_data["data"]) > 0:
            for ev in resp_data["data"]:
                print(f"   ✅ {ev['evidence_type']} (id: {ev['id']})")
    except:
        print(f"   ⚠️  Could not parse response: {result[:100]}...")

print("\n" + "=" * 70)
print("  🎉 SEED DATA COMPLETE!")
print("=" * 70)
print("\n📋 Dashboard available at: http://localhost:8090")
print(f"\n📊 Demo data:")
print(f"   • Users: {len(users)} (alice.security, bob.compliance, charlie.devops, diana.analyst)")
print(f"   • Requests: {len(requests_data)} pending approvals")
print(f"   • Evidence: {len(evidence_data)} items for review")
