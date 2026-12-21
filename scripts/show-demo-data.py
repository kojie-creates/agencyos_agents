#!/usr/bin/env python3
"""Show all demo data currently in the database (simple queries)."""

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

print("="*70)
print("  📊 DEMO DATA SUMMARY")
print("="*70)
print()

# ============================================
# SHOW USERS (simple query without filters)
# ============================================
print("👥 CHECKING USERS TABLE...")
url = f"{BASE_URL}/users"
req = urllib.request.Request(url, headers=headers)
try:
    resp = urllib.request.urlopen(req, timeout=30)
    result = json.loads(resp.read().decode())
    
    if isinstance(result, dict):
        users = result.get('data', [])
    elif isinstance(result, list):
        users = result
    else:
        users = []
    
    print(f"   Found {len(users)} users\n")
    for i, user in enumerate(users[:5], 1):
        username = str(user.get('username', 'N/A'))[:30]
        role = str(user.get('role', 'N/A'))[:18]
        print(f"   {i}. {username} | Role: {role}")
        
except Exception as e:
    error_msg = str(e).lower()
    if "does not exist" in error_msg or "relation" in error_msg:
        print("   ❌ Table doesn't exist")
    elif "400" in error_msg:
        print(f"   ⚠️  Bad request: {str(e)[:50]}")
    else:
        print(f"   ⚠️  Error: {str(e)[:50]}")

# ============================================
# SHOW PENDING REQUESTS
# ============================================
print("\n⏳ CHECKING PENDING_REQUESTS TABLE...")
url = f"{BASE_URL}/pending_requests"
req = urllib.request.Request(url, headers=headers)
try:
    resp = urllib.request.urlopen(req, timeout=30)
    result = json.loads(resp.read().decode())
    
    if isinstance(result, dict):
        requests = result.get('data', [])
    elif isinstance(result, list):
        requests = result
    else:
        requests = []
    
    print(f"   Found {len(requests)} requests\n")
    for i, req in enumerate(requests[:6], 1):
        req_type = str(req.get('request_type', 'N/A'))[:25]
        status = str(req.get('status', 'N/A'))[:10]
        action_hash = str(req.get('action_hash', 'N/A')[:30])
        print(f"   {i}. {req_type} | Status: {status}")
        
except Exception as e:
    error_msg = str(e).lower()
    if "does not exist" in error_msg or "relation" in error_msg:
        print("   ❌ Table doesn't exist")
    elif "400" in error_msg:
        print(f"   ⚠️  Bad request: {str(e)[:50]}")
    else:
        print(f"   ⚠️  Error: {str(e)[:50]}")

# ============================================
# SHOW EVIDENCE ITEMS
# ============================================
print("\n📎 CHECKING EVIDENCE_ITEMS TABLE...")
url = f"{BASE_URL}/evidence_items"
req = urllib.request.Request(url, headers=headers)
try:
    resp = urllib.request.urlopen(req, timeout=30)
    result = json.loads(resp.read().decode())
    
    if isinstance(result, dict):
        evidence = result.get('data', [])
    elif isinstance(result, list):
        evidence = result
    else:
        evidence = []
    
    print(f"   Found {len(evidence)} evidence items\n")
    for i, ev in enumerate(evidence[:6], 1):
        ev_type = str(ev.get('evidence_type', 'N/A'))[:25]
        status = str(ev.get('status', 'N/A'))[:12]
        action_hash = str(ev.get('action_hash', 'N/A')[:20])
        print(f"   {i}. {ev_type} | Status: {status}")
        
except Exception as e:
    error_msg = str(e).lower()
    if "does not exist" in error_msg or "relation" in error_msg:
        print("   ❌ Table doesn't exist")
    elif "400" in error_msg:
        print(f"   ⚠️  Bad request: {str(e)[:50]}")
    else:
        print(f"   ⚠️  Error: {str(e)[:50]}")

print("\n" + "="*70)
print("💡 Your demo data is ready!")
print("="*70)
print("\n📋 Access the dashboard at: http://localhost:8090")
