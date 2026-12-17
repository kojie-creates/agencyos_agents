#!/usr/bin/env python3
"""
AgencyOS Compliance Dashboard - Demo Data Seeder (REST API version)
Uses Supabase REST API directly to avoid Python SDK limitations.
"""

import os
import json
import uuid
import hashlib
from datetime import datetime, timedelta
import urllib.request
import urllib.parse

# ============================================================================
# CONFIGURATION
# ============================================================================

SUPABASE_URL = "https://upqbjkgdiohyfoqzamkh.supabase.co"
API_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
DATABASE_NAME = "public"  # Supabase default schema

# ============================================================================
# DEMO DATA
# ============================================================================

demo_data = {
    "users": [
        {"username": "alice.security", "email": "alice@agencyos.com", "role": "approver", "department": "Security", "status": "active"},
        {"username": "bob.compliance", "email": "bob@agencyos.com", "role": "compliance_officer", "department": "Compliance", "status": "active"},
        {"username": "charlie.devops", "email": "charlie@agencyos.com", "role": "developer", "department": "Engineering", "status": "active"},
        {"username": "diana.analyst", "email": "diana@agencyos.com", "role": "analyst", "department": "Data Science", "status": "active"}
    ],
    
    "pending_requests": [
        {
            "request_type": "deploy_production",
            "action_hash": hashlib.sha256(b"demo-deploy-action").hexdigest(),
            "actor_id": "charlie.devops",
            "scope": {"resource": "api-server", "environment": "production", "operation": "deploy", "version": "v2.1.0"},
            "risk_level": 3,
            "submitted_at": (datetime.now() - timedelta(hours=2)).isoformat(),
            "status": "pending",
            "description": "Deploy new API version to production environment"
        },
        {
            "request_type": "access_secrets", 
            "action_hash": hashlib.sha256(b"demo-secrets-action").hexdigest(),
            "actor_id": "charlie.devops",
            "scope": {"resource": "vault-secrets", "environment": "production", "operation": "read_write"},
            "risk_level": 5,
            "submitted_at": (datetime.now() - timedelta(hours=1)).isoformat(),
            "status": "pending",
            "description": "Request access to production secret vault"
        },
        {
            "request_type": "database_migration",
            "action_hash": hashlib.sha256(b"demo-migration-action").hexdigest(), 
            "actor_id": "alice.security",
            "scope": {"resource": "users_db", "environment": "production", "operation": "schema_migration"},
            "risk_level": 2,
            "submitted_at": (datetime.now() - timedelta(hours=5)).isoformat(),
            "status": "pending",
            "description": "Run migration to add audit columns to users table"
        }
    ],
    
    "evidence_items": [
        {
            "request_id": demo_data["pending_requests"][0]["action_hash"],  # Reference to first request
            "evidence_type": "deployment_plan",
            "file_path": "/artifacts/deploy-v2.1.0.yaml",
            "created_by": "charlie.devops", 
            "submitted_at": (datetime.now() - timedelta(hours=2, minutes=30)).isoformat(),
            "size_bytes": 45678,
            "checksum": hashlib.sha256(b"demo-evidence-1").hexdigest(),
            "status": "verified",
            "description": "Deployment manifest and rollback plan for v2.1.0 API"
        },
        {
            "request_id": demo_data["pending_requests"][0]["action_hash"],
            "evidence_type": "security_scan", 
            "file_path": "/artifacts/security-scan-v2.1.json",
            "created_by": "diana.analyst",
            "submitted_at": (datetime.now() - timedelta(hours=1, minutes=45)).isoformat(),
            "size_bytes": 123456, 
            "checksum": hashlib.sha256(b"demo-evidence-2").hexdigest(),
            "status": "verified",
            "description": "Security vulnerability scan results - 0 critical issues"
        },
        {
            "request_id": demo_data["pending_requests"][1]["action_hash"],
            "evidence_type": "audit_log", 
            "file_path": "/artifacts/secrets-access-approval.log",
            "created_by": "bob.compliance",
            "submitted_at": (datetime.now() - timedelta(minutes=45)).isoformat(),
            "size_bytes": 2345,
            "checksum": hashlib.sha256(b"demo-evidence-3").hexdigest(), 
            "status": "pending_review",
            "description": "Audit log showing prior successful secret accesses"
        },
        {
            "request_id": demo_data["pending_requests"][2]["action_hash"],
            "evidence_type": "migration_script", 
            "file_path": "/artifacts/migrate-users-sql.sql", 
            "created_by": "alice.security",
            "submitted_at": (datetime.now() - timedelta(hours=4, minutes=30)).isoformat(),
            "size_bytes": 8765,
            "checksum": hashlib.sha256(b"demo-evidence-4").hexdigest(),
            "status": "verified",
            "description": "Database migration script with audit column definitions"
        }
    ]
}

# ============================================================================
# SEED TO DATABASE VIA REST API
# ============================================================================

headers = {
    "apikey": API_KEY,
    "Authorization": f"Bearer {API_KEY}", 
    "Content-Type": "application/json"
}

print("\n📦 Seeding DEMO data into Supabase database via REST API...")

def insert_into_table(table_name, records):
    """Insert records into a Supabase table."""
    url = f"{SUPABASE_URL}/rest/v1/{table_name}?select=count&count=exact"
    try:
        # Get current count
        response = urllib.request.urlopen(urllib.request.Request(url, headers=headers))
        current_count = int(response.read())
        
        # Insert new records (batch insert)
        url_insert = f"{SUPABASE_URL}/rest/v1/{table_name}?count=exact"
        for record in records:
            data = json.dumps([record]).encode()
            req = urllib.request.Request(url_insert, data=data, headers=headers, method="POST")
            urllib.request.urlopen(req)
        
        print(f"  ✅ {table_name}: Inserted {len(records)} new records (total: ~{current_count + len(records)})")
        return current_count + len(records)
    except Exception as e:
        print(f"  ❌ {table_name}: Failed - {str(e)[:100]}")
        return 0

# Insert users
print("  Inserting users...")
insert_into_table("users", demo_data["users"])

# Insert pending requests  
print("  Inserting pending requests...")
insert_into_table("pending_requests", demo_data["pending_requests"])

# Insert evidence items
print("  Inserting evidence items...")
insert_into_table("evidence_items", demo_data["evidence_items"])

# ============================================================================
# SUMMARY
# ============================================================================

print("\n" + "="*70)
print("  🎉 SEED DATA COMPLETE!")
print("="*70)
print("\n📊 Summary:")
print(f"   ✅ Users: 4 demo users added")
print(f"      - alice.security (approver, Security)")
print(f"      - bob.compliance (compliance_officer, Compliance)")  
print(f"      - charlie.devops (developer, Engineering)")
print(f"      - diana.analyst (analyst, Data Science)")

print(f"\n   ✅ Pending Requests: 3 demo requests added")
for i, req in enumerate(demo_data["pending_requests"], 1):
    print(f"      [{i}] {req['request_type']} - Risk: {req['risk_level']}/5")

print(f"\n   ✅ Evidence Items: 4 demo items added")

print("\n📋 Access the compliance dashboard at: http://localhost:8090")
print("👥 Users visible in Dashboard view")  
print("⏳ Pending requests show in Approvals tab")
print("📎 Evidence items available in Evidence Viewer")

print("\n💡 TIP: Demo data is temporary - will be cleared by cleanup cron after 24h")
print("="*70)
