#!/usr/bin/env python3
"""Check existing database state before seeding."""

import urllib.request
import json
import os

SERVICE_ROLE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
SUPABASE_URL = "https://upqbjkgdiohyfoqzamkh.supabase.co/rest/v1"
headers = {"apikey": SERVICE_ROLE_KEY, "Content-Type": "application/json"}

tables_to_check = ["users", "pending_requests", "evidence_items", "system_actors"]

print("\n🔍 Checking existing database tables...\n")

for table in tables_to_check:
    try:
        url = f"{SUPABASE_URL}/{table}?select=id&limit=1"
        req = urllib.request.Request(url, headers=headers)
        resp = urllib.request.urlopen(req, timeout=30)
        result = json.loads(resp.read().decode())
        
        # Handle both object and array responses from Supabase REST API
        if isinstance(result, dict):
            count = result.get("count", 0)
            status = "✅ EXISTS" if count > 0 else "⚠️ EMPTY"
        elif isinstance(result, list):
            count = len(result)
            status = "✅ EXISTS" if count > 0 else "⚠️ EMPTY"
        else:
            count = 0
            status = f"❓ UNKNOWN ({type(result).__name__})"
        
        # Get sample data preview
        try:
            url2 = f"{SUPABASE_URL}/{table}?select=*&limit=1"
            req2 = urllib.request.Request(url2, headers=headers)
            resp2 = urllib.request.urlopen(req2, timeout=30)
            data = json.loads(resp2.read().decode()).get("data", []) if isinstance(json.loads(resp2.read().decode()), dict) else []
            
            # Try again with proper read
            req2 = urllib.request.Request(url2, headers=headers)
            resp2 = urllib.request.urlopen(req2, timeout=30)
            data2 = json.loads(resp2.read().decode())
            if isinstance(data2, list):
                preview = str(data2[0])[:50] + "..." if data2 else "(no rows)"
            else:
                preview = str(list(data2.values())[0][:50]) + "..." if data2 else "(no rows)"
        except:
            preview = "(no rows)"
        
        print(f"   {status} [{table}] - {count} row(s)")
        
    except Exception as e:
        error_msg = str(e).lower()
        code_match = error_msg.split()[0] if error_msg else ""
        
        if "does not exist" in error_msg or "relation" in error_msg:
            print(f"   ❌ {table}: Table does not exist")
        elif "401" in error_msg or "unauthorized" in error_msg:
            print(f"   ❌ {table}: Unauthorized (check API key)")
        elif code_match == "400":
            print(f"   ⚠️  {table}: Bad request - may need table creation")
        else:
            print(f"   ⚠️  {table}: {error_msg[:50]}")

print("\n" + "="*60)
