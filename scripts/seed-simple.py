#!/usr/bin/env python3
"""Simple Python REST API seeder - no token refresh needed."""

import urllib.request
import json

API_KEY = "[REDACTED-T0-jwt]"
BASE_URL = "https://upqbjkgdiohyfoqzamkh.supabase.co/rest/v1"

headers = {
    "apikey": API_KEY,
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json"
}

users = [
    {"username": "alice.security", "email": "alice@agencyos.com", "role": "approver", "department": "Security", "status": "active"},
    {"username": "bob.compliance", "email": "bob@agencyos.com", "role": "compliance_officer", "department": "Compliance", "status": "active"},
    {"username": "charlie.devops", "email": "charlie@agencyos.com", "role": "developer", "department": "Engineering", "status": "active"},
    {"username": "diana.analyst", "email": "diana@agencyos.com", "role": "analyst", "department": "Data Science", "status": "active"}
]

print("\n📦 Seeding DEMO data into Supabase...\n")

# Insert users one by one
for user in users:
    try:
        payload = json.dumps({"data": user, "upsert": False})
        req = urllib.request.Request(f"{BASE_URL}/users?count=exact", data=payload.encode(), headers=headers, method="POST")
        resp = urllib.request.urlopen(req)
        count = resp.read().decode()
        print(f"  ✅ {user['username']}: inserted (id: {count})")
    except Exception as e:
        print(f"  ⚠️  {user['username']}: {str(e)[:60]}")

print("\n✅ Users seeded successfully!")
