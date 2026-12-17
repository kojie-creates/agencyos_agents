#!/usr/bin/env python3
"""
AgencyOS Demo Data Seeder
Creates temporary demo data for compliance dashboard testing.
Run after infrastructure is deployed to populate:
- Users (approvers, service accounts)
- Pending approval requests
- Evidence items
- Audit events
"""

import sys
import json
import os
import hashlib
from datetime import datetime, timedelta
import uuid

# ============================================================================
# CONFIGURATION
# ============================================================================

SEED_TYPE = "demo"  # Options: demo, staging (don't run on production!)

SUPABASE_URL = "https://upqbjkgdiohyfoqzamkh.supabase.co"
SERVICE_ROLE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InVwcWJqa2dkaW9oeWZvcXphbWtoIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTc5MzUxMjg1MCwiZXhwIjoyMTA5MDg4ODUwfQ.xLKh2ejcNelUCSFpLzFgclmpw9uM7GBPvfil2SVxc6Q"
DATABASE_NAME = "Orin"

# ============================================================================
# SAMPLE DATA FOR DEMO PURPOSES
# ============================================================================

DEMO_DATA = {
    "users": [
        {
            "id": uuid.uuid4(),
            "username": "alice.security",
            "email": "alice@agencyos.com",
            "role": "approver",
            "department": "Security",
            "status": "active"
        },
        {
            "id": uuid.uuid4(),
            "username": "bob.compliance",
            "email": "bob@agencyos.com", 
            "role": "compliance_officer",
            "department": "Compliance",
            "status": "active"
        },
        {
            "id": uuid.uuid4(),
            "username": "charlie.devops",
            "email": "charlie@agencyos.com",
            "role": "developer",
            "department": "Engineering",
            "status": "active"
        },
        {
            "id": uuid.uuid4(),
            "username": "diana.analyst",
            "email": "diana@agencyos.com",
            "role": "analyst",
            "department": "Data Science",
            "status": "active"
        }
    ],
    
    "pending_requests": [
        {
            "id": uuid.uuid4(),
            "request_type": "deploy_production",
            "action_hash": hashlib.sha256(b"deploy-api-v2-to-production").hexdigest()[:64],
            "actor_id": "charlie.devops",
            "scope": {
                "resource": "api-server",
                "environment": "production",
                "operation": "deploy",
                "version": "v2.1.0"
            },
            "risk_level": 3,
            "submitted_at": (datetime.now() - timedelta(hours=2)).isoformat(),
            "status": "pending",
            "description": "Deploy new API version to production environment"
        },
        {
            "id": uuid.uuid4(),
            "request_type": "access_secrets",
            "action_hash": hashlib.sha256(b"grant-secrets-access-production").hexdigest()[:64],
            "actor_id": "charlie.devops",
            "scope": {
                "resource": "vault-secrets",
                "environment": "production",
                "operation": "read_write"
            },
            "risk_level": 5,
            "submitted_at": (datetime.now() - timedelta(hours=1)).isoformat(),
            "status": "pending",
            "description": "Request access to production secret vault"
        },
        {
            "id": uuid.uuid4(),
            "request_type": "database_migration",
            "action_hash": hashlib.sha256(b"migrate-user-tables").hexdigest()[:64],
            "actor_id": "alice.security",
            "scope": {
                "resource": "users_db",
                "environment": "production", 
                "operation": "schema_migration"
            },
            "risk_level": 2,
            "submitted_at": (datetime.now() - timedelta(hours=5)).isoformat(),
            "status": "pending",
            "description": "Run migration to add audit columns to users table"
        }
    ],
    
    "evidence_items": [
        {
            "id": uuid.uuid4(),
            "request_id": "pending_requests[0]",  # Reference to first pending request
            "evidence_type": "deployment_plan",
            "file_path": "/artifacts/deploy-v2.1.0.yaml",
            "created_by": "charlie.devops",
            "submitted_at": (datetime.now() - timedelta(hours=2, minutes=30)).isoformat(),
            "size_bytes": 45678,
            "checksum": hashlib.sha256(b"deployment-artifact-v2.1").hexdigest()[:64],
            "status": "verified",
            "description": "Deployment manifest and rollback plan for v2.1.0 API"
        },
        {
            "id": uuid.uuid4(),
            "request_id": "pending_requests[0]",
            "evidence_type": "security_scan",
            "file_path": "/artifacts/security-scan-v2.1.json",
            "created_by": "diana.analyst", 
            "submitted_at": (datetime.now() - timedelta(hours=1, minutes=45)).isoformat(),
            "size_bytes": 123456,
            "checksum": hashlib.sha256(b"security-scan-results").hexdigest()[:64],
            "status": "verified",
            "description": "Security vulnerability scan results - 0 critical issues"
        },
        {
            "id": uuid.uuid4(),
            "request_id": "pending_requests[1]",
            "evidence_type": "audit_log",
            "file_path": "/artifacts/secrets-access-approval.log",
            "created_by": "bob.compliance",
            "submitted_at": (datetime.now() - timedelta(minutes=45)).isoformat(),
            "size_bytes": 2345,
            "checksum": hashlib.sha256(b"secrets-access-log").hexdigest()[:64],
            "status": "pending_review",
            "description": "Audit log showing prior successful secret accesses"
        },
        {
            "id": uuid.uuid4(),
            "request_id": "pending_requests[2]",
            "evidence_type": "migration_script",
            "file_path": "/artifacts/migrate-users-sql.sql",
            "created_by": "alice.security",
            "submitted_at": (datetime.now() - timedelta(hours=4, minutes=30)).isoformat(),
            "size_bytes": 8765,
            "checksum": hashlib.sha256(b"migration-script-users").hexdigest()[:64],
            "status": "verified", 
            "description": "Database migration script with audit column definitions"
        }
    ],
    
    "audit_events": [
        {
            "id": uuid.uuid4(),
            "event_type": "login_attempt",
            "actor_id": "charlie.devops",
            "timestamp": (datetime.now() - timedelta(hours=3)).isoformat(),
            "success": True,
            "ip_address": "10.0.1.45"
        },
        {
            "id": uuid.uuid4(),
            "event_type": "approval_submitted",
            "actor_id": "bob.compliance",
            "timestamp": (datetime.now() - timedelta(minutes=60)).isoformat(),
            "action_hash": hashlib.sha256(b"previous-action-hash").hexdigest()[:64],
            "decision": "approve"
        },
        {
            "id": uuid.uuid4(),
            "event_type": "token_issued",
            "actor_id": "alice.security", 
            "timestamp": (datetime.now() - timedelta(hours=1, minutes=30)).isoformat(),
            "action_hash": hashlib.sha256(b"token-issued-for-deploy").hexdigest()[:64],
            "expires_at": (datetime.now() + timedelta(minutes=14, minutes=30)).isoformat()
        }
    ]
}

def print_section(title):
    print(f"\n{'='*70}")
    print(f"  {title}")
    print('='*70)

def show_demo_summary():
    """Display summary of demo data to be created."""
    print_section("DEMO DATA SUMMARY")
    
    print(f"\n📊 Users to Create: {len(DEMO_DATA['users'])}")
    for user in DEMO_DATA['users']:
        print(f"  • {user['username']} ({user['role']}) - {user['department']}")
    
    print(f"\n📋 Pending Requests: {len(DEMO_DATA['pending_requests'])}")
    for req in DEMO_DATA['pending_requests']:
        print(f"  • {req['request_type']} (risk: {req['risk_level']}, submitted: {req['submitted_at'][:19]})")
    
    print(f"\n📄 Evidence Items: {len(DEMO_DATA['evidence_items'])}")
    for ev in DEMO_DATA['evidence_items']:
        print(f"  • {ev['evidence_type']} for {next((r['request_type'] for r in DEMO_DATA['pending_requests'] if r['id'].hex() == ev['request_id']), 'N/A')}")
    
    print(f"\n📝 Audit Events: {len(DEMO_DATA['audit_events'])}")

def create_demo_data_json():
    """Create demo data JSON file for reference."""
    filepath = "scripts/demo-data.json"
    
    with open(filepath, 'w') as f:
        json.dump(DEMO_DATA, f, indent=2)
    
    print(f"\n✅ Demo data saved to: {filepath}")
    return filepath

def main():
    """Main function to create seed data."""
    if SEED_TYPE == "demo":
        show_demo_summary()
        
    demo_json = create_demo_data_json()
    
    print_section("INTEGRATION GUIDE")
    print("""
To load this demo data into your Supabase database:

1. Install supabase CLI (if not installed):
   npm install -g supabase
   
2. Initialize Supabase CLI with your project URL:
   supabase init
   
3. Set environment variables:
   export SUPABASE_URL="https://upqbjkgdiohyfoqzamkh.supabase.co"
   export SERVICE_ROLE_KEY="your-service-role-key"
   
4. Run the migration script first (if tables don't exist):
   python scripts/migrate-demo-tables.py
   
5. Load demo data:
   supabase db insert users --file=scripts/demo-data.json
   supabase db insert pending_requests --file=scripts/demo-data.json  
   supabase db insert evidence_items --file=scripts/demo-data.json
   supabase db insert audit_events --file=scripts/demo-data.json

Alternatively, use Python to load data directly:
   
   python -c "import json; d=json.load(open('scripts/demo-data.json')); print(d)"

To clear demo data:
   supabase db delete users --data-only
   supabase db delete pending_requests --data-only
   supabase db delete evidence_items --data-only  
   supabase db delete audit_events --data-only

Note: The demo data is marked as temporary and should be cleared before production use.
    """)
    
    print(f"✅ Demo data created successfully!")
    return True

if __name__ == "__main__":
    main()
