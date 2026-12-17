#!/usr/bin/env python3
"""Check if demo data tables exist in Supabase database."""

import supabase
import sys

SUPABASE_URL = "https://upqbjkgdiohyfoqzamkh.supabase.co"
SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")

client = supabase.create_client(SUPABASE_URL, SERVICE_ROLE_KEY)

print(f"\nChecking Supabase database: {DATABASE_NAME if 'DATABASE_NAME' in dir() else ''}")

required_tables = ["users", "pending_requests", "evidence_items"]
existing_tables = [t["name"] for t in client.table("public").select("id, name").execute()["data"]]

print(f"\nExisting tables: {', '.join(existing_tables)}")

for table in required_tables:
    if table in existing_tables:
        count = client.table(table).select("*").limit(1).execute()
        print(f"  ✅ {table}: {len(count['data'])} records (existing)")
    else:
        print(f"  ⚠️  {table}: not found - create table first")

print("\nTo check existing tables structure:")
print("  python scripts/list-tables.py")
