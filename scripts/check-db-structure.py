#!/usr/bin/env python3
"""Check existing database tables in Supabase."""

import urllib.request
import json
import os

SERVICE_ROLE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
SUPABASE_URL = "https://upqbjkgdiohyfoqzamkh.supabase.co"

headers = {
    "apikey": SERVICE_ROLE_KEY,
    "Content-Type": "application/json",
    "Authorization": f"Bearer {SERVICE_ROLE_KEY}"
}

print("\n🔍 Checking database schema...")

# Try to get table list via REST API (query information_schema)
try:
    url = f"{SUPABASE_URL}/rest/v1/schema_information?select=id,name&count=exact"
    req = urllib.request.Request(url, headers=headers)
    resp = urllib.request.urlopen(req, timeout=30)
    result = json.loads(resp.read().decode())
    print(f"✅ Found {result.get('count', 0)} schemas")
    
    if 'data' in result and result['data']:
        for row in result['data'][:5]:
            print(f"   - {row.get('id', '')}: {row.get('name', '')}")
except Exception as e:
    print(f"⚠️  Schema query error: {str(e)[:80]}")

# Try listing common table names
common_tables = ["pending_requests", "evidence_items", "system_actors"]
print("\n🔍 Checking for existing tables...")
for table in common_tables:
    try:
        url = f"{SUPABASE_URL}/rest/v1/{table}?select=id&count=exact"
        req = urllib.request.Request(url, headers=headers)
        resp = urllib.request.urlopen(req, timeout=30)
        result = json.loads(resp.read().decode())
        print(f"   ✅ {table}: exists ({result.get('count', 0)} rows)")
    except Exception as e:
        error_msg = str(e).lower()
        if "does not exist" in error_msg or "table does not exist" in error_msg:
            print(f"   ❌ {table}: does not exist (needs creation)")
        elif "400" in error_msg and "failed to parse" in error_msg:
            print(f"   ⚠️  {table}: parsing filter issue, try without ?count=exact")
        else:
            print(f"   ❌ {table}: {error_msg[:50]}")

print("\n💡 Based on the results, you may need to:")
print("   1. Run the SQL create script (if tables don't exist)")
print("   2. Check table names (maybe they're different from what we expect)")
