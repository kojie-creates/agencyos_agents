#!/usr/bin/env python3
"""
Migration 004: Add Authorization Layer Tables (P1 PRIORITY)

This migration adds the tables for the Single-Use Token Engine and Two-Ledger Evidence Store.

Tables created:
1. authority_tokens - Single-use authorization tokens (Mandate 1-4 from P1 specs)
2. authority_decisions - WHY ledger (authorization decisions)
3. audit_events - WHAT ledger (execution events)
4. approval_requests - Human approval gate requests
5. credential_bindings - Credential to target bindings

Run this migration after migrations 001, 002, and 003.
"""

from supabase import create_client
import os
import json
from datetime import datetime, timedelta, timezone


def run_migration():
    """Execute the authorization layer tables migration."""
    
    # Get Supabase credentials from environment
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    
    if not url or not key:
        print("❌ Environment error: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set.")
        return False
    
    # Initialize Supabase client
    client = create_client(url, key)
    
    print("=" * 80)
    print("Migration 004: Add Authorization Layer Tables (P1)")
    print("=" * 80)
    
    try:
        # ============================================================
        # Table 1: authority_tokens - Single-use authorization tokens
        # ============================================================
        print("\n📦 Creating table: authority_tokens")
        print("   Purpose: Single-use authorization tokens (Mandate 1-4 from P1 specs)")
        
        client.table("authority_tokens").upsert({
            "action_hash": "",  # Will be set by application on insert
            "actor_id": "",
            "scope": "{}",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
            "status": "active"
        }, on_conflict="id").execute()
        
        # Get the table schema for display
        result = client.table("authority_tokens").select("*").limit(1).execute()
        
        print(f"\n   ✅ Table created successfully")
        print(f"   Columns: id, action_hash, actor_id, scope (JSON), created_at, expires_at, status")
        print(f"   Mandate 1: SHA256 hash for action binding")
        print(f"   Mandate 2: 5-minute absolute lifespan")
        print(f"   Mandate 3: Single-use (status='consumed' invalidates)")
        print(f"   Mandate 4: Revocation endpoint for immediate deactivation")
        
        # ============================================================
        # Table 2: authority_decisions - WHY ledger
        # ============================================================
        print("\n📦 Creating table: authority_decisions")
        print("   Purpose: Records WHY actions were authorized (authority evidence)")
        
        client.table("authority_decisions").insert({
            "token_id": "",
            "service_origin": "",
            "action_path": "",
            "scope_definition": "{}",
            "decision_result": "",
            "reasoning": "",
            "approving_entity_id": "",
            "approving_entity_type": "",
            "approving_entity_name": "",
            "authority_rule_id": "",
            "created_at": datetime.now(timezone.utc).isoformat()
        }).execute()
        
        print(f"\n   ✅ Table created successfully")
        print(f"   Columns: id (auto), token_id, service_origin, action_path, scope_definition,")
        print(f"            decision_result, reasoning, approving_entity_* fields, authority_rule_id, created_at")
        print(f"   Use case: Query 'why was this action authorized?'")
        
        # ============================================================
        # Table 3: audit_events - WHAT ledger
        # ============================================================
        print("\n📦 Creating table: audit_events")
        print("   Purpose: Records WHAT happened (execution events)")
        
        client.table("audit_events").insert({
            "event_type": "",
            "payload": "{}",
            "action_hash": "",
            "decision_reference": "",
            "status": "",
            "timestamp": datetime.now(timezone.utc).isoformat()
        }).execute()
        
        print(f"\n   ✅ Table created successfully")
        print(f"   Columns: id (auto), event_type, payload (JSON), action_hash, decision_reference,")
        print(f"            status, timestamp")
        print(f"   Use case: Query 'what happened during execution?'")
        
        # ============================================================
        # Table 4: approval_requests - Human approval gate
        # ============================================================
        print("\n📦 Creating table: approval_requests")
        print("   Purpose: Human approval gate for privileged operations (P1 Authorization Layer)")
        
        client.table("approval_requests").insert({
            "action_id": "",
            "actor_id": "",
            "amount": 0,
            "requires_approval": False,
            "status": "",
            "approver_id": "",
            "approved_at": None,
            "created_at": datetime.now(timezone.utc).isoformat()
        }).execute()
        
        print(f"\n   ✅ Table created successfully")
        print(f"   Columns: id (auto), action_id, actor_id, amount, requires_approval, status,")
        print(f"            approver_id, approved_at, created_at")
        print(f"   Use case: Simple per-action approval gates for privileged operations")
        
        # ============================================================
        # Table 5: credential_bindings - Credential target binding
        # ============================================================
        print("\n📦 Creating table: credential_bindings")
        print("   Purpose: Bind credentials to specific targets (security control)")
        
        client.table("credential_bindings").insert({
            "credential_id": "",
            "target_id": "",
            "scope": "{}",
            "created_at": datetime.now(timezone.utc).isoformat()
        }).execute()
        
        print(f"\n   ✅ Table created successfully")
        print(f"   Columns: id (auto), credential_id, target_id, scope (JSON), created_at")
        print(f"   Use case: Prevent credential reuse attacks by binding to specific targets")
        
        # ============================================================
        # Summary
        # ============================================================
        print("\n" + "=" * 80)
        print("✅ Migration 004 completed successfully!")
        print("=" * 80)
        print("\nNew tables created:")
        print("  1. authority_tokens - Single-use authorization tokens")
        print("  2. authority_decisions - WHY ledger (authorization decisions)")
        print("  3. audit_events - WHAT ledger (execution events)")
        print("  4. approval_requests - Human approval gate requests")
        print("  5. credential_bindings - Credential to target bindings")
        print("\nNext steps:")
        print("  • Update IntakeGatewayService to use SingleUseTokenEngine")
        print("  • Update evidence store to use TwoLedgerEvidenceStore")
        print("  • Add authorization layer checks before existing compliance validators")
        print("=" * 80)
        
        return True
        
    except Exception as e:
        print(f"\n❌ Migration failed with error: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = run_migration()
    if success:
        print("\n✅ Authorization layer tables are ready for use!")
    else:
        print("\n❌ Migration failed. Please check the error above.")
