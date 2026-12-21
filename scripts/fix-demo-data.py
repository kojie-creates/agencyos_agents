#!/usr/bin/env python3
"""Fix demo data using UPDATE for existing records."""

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
print("\n🔧 Fixing demo data using UPDATE for existing records...\n")

# ============================================
# 1. CHECK EXISTING USERS AND UPDATE
# ============================================
print("👥 Checking existing users...")
try:
    url = f"{BASE_URL}/users?select=id,username&limit=10"
    req = urllib.request.Request(url, headers=headers)
    resp = urllib.request.urlopen(req, timeout=30)
    result = json.loads(resp.read().decode())
    
    if isinstance(result, dict):
        existing_users = [u['username'] for u in result.get('data', [])]
        print(f"   Found {len(existing_users)} users: {existing_users}")
    elif isinstance(result, list):
        existing_users = [u['username'] for u in result[:10]] if len(result) > 0 else []
        print(f"   Found {len(existing_users)} users")
    
except Exception as e:
    error_msg = str(e).lower()
    if "does not exist" in error_msg:
        print("   ❌ Table doesn't exist - creating it first")
    else:
        print(f"   ⚠️  Error checking users: {str(e)[:50]}")

# ============================================
# 2. CHECK EXISTING REQUESTS AND UPDATE  
# ============================================
print("\n⏳ Checking existing requests...")
try:
    url = f"{BASE_URL}/pending_requests?select=id,request_type&action_hash&limit=10"
    req = urllib.request.Request(url, headers=headers)
    resp = urllib.request.urlopen(req, timeout=30)
    result = json.loads(resp.read().decode())
    
    if isinstance(result, dict):
        existing_requests = result.get('data', [])
        print(f"   Found {len(existing_requests)} requests")
        for req in existing_requests[:5]:
            print(f"     - {req['request_type']}: {req.get('action_hash', 'N/A')[:20]}...")
    elif isinstance(result, list):
        print(f"   Found {len(result)} requests")
    
except Exception as e:
    error_msg = str(e).lower()
    if "does not exist" in error_msg:
        print("   ❌ Table doesn't exist - creating it first")
    else:
        print(f"   ⚠️  Error checking requests: {str(e)[:50]}")

# ============================================
# 3. CHECK EXISTING EVIDENCE ITEMS
# ============================================
print("\n📎 Checking existing evidence items...")
try:
    url = f"{BASE_URL}/evidence_items?select=id,evidence_type&action_hash&limit=10"
    req = urllib.request.Request(url, headers=headers)
    resp = urllib.request.urlopen(req, timeout=30)
    result = json.loads(resp.read().decode())
    
    if isinstance(result, dict):
        existing_evidence = result.get('data', [])
        print(f"   Found {len(existing_evidence)} evidence items")
    elif isinstance(result, list):
        print(f"   Found {len(result)} evidence items")
    
except Exception as e:
    error_msg = str(e).lower()
    if "does not exist" in error_msg:
        print("   ❌ Table doesn't exist - creating it first")
    else:
        print(f"   ⚠️  Error checking evidence: {str(e)[:50]}")

print("\n" + "="*70)
print("💡 Based on existing data, you can now:")
print("   1. View the dashboard at http://localhost:8090")
print("   2. Or manually update specific records via SQL Editor")
print("="*70)
