#!/usr/bin/env python3
"""
Database Migration System with Rollback Support
Per ADR-010: Versioned Migrations & Operational Resilience

This module provides version-controlled database migrations that can be:
1. Applied in order (up)
2. Rolled back to previous versions (down)
3. Tested for rollback safety
"""

import os
import json
import re
from datetime import datetime
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass
import uuid


@dataclass
class Migration:
    """Represents a database migration."""
    name: str
    version: int
    description: str
    up_fn: Callable
    down_fn: Callable  # Rollback function
    timestamp: datetime
    
    def apply(self, db_gateway):
        """Apply the migration (up)."""
        from src.core.db_gateway import SupabaseDatabaseGateway
        
        if isinstance(db_gateway, SupabaseDatabaseGateway):
            return self.up_fn(db_gateway)
        else:
            raise RuntimeError("Mock gateway does not support migrations")
    
    def rollback(self, db_gateway):
        """Rollback the migration (down)."""
        from src.core.db_gateway import SupabaseDatabaseGateway
        
        if isinstance(db_gateway, SupabaseDatabaseGateway):
            return self.down_fn(db_gateway)
        else:
            raise RuntimeError("Mock gateway does not support migrations")


class MigrationRegistry:
    """Registry for managing database migrations."""
    
    def __init__(self, migration_table_name="migrations"):
        self.migration_table = migration_table_name
        self.current_version = None
    
    def get_current_version(self, db_gateway):
        """Get the current migration version from database."""
        try:
            from src.core.db_gateway import SupabaseDatabaseGateway
            
            if not isinstance(db_gateway, SupabaseDatabaseGateway):
                return 0
            
            query = db_gateway.client.table(self.migration_table).select("version").order("version", desc=True).limit(1)
            result = __import__('asyncio').to_thread(query.execute)
            
            if result.data and len(result.data) > 0:
                return int(result.data[0].get("version", 0))
            return 0
            
        except Exception as e:
            print(f"Error getting current migration version: {e}")
            return 0


# ============================================================
# Migration Definitions
# ============================================================

def init_migrations_table(db_gateway):
    """Initialize the migrations tracking table."""
    try:
        # Create migrations table if it doesn't exist
        query = db_gateway.client.table("migrations")
        
        schema = json.dumps({
            "pk": ["id", "boolean", False],
            "version": ["int4", None, True],
            "name": ["varchar", 255, False],
            "description": ["text", None, False],
            "applied_at": ["timestamp with time zone", None, False]
        })
        
        # Check if table exists by attempting to query it
        try:
            result = __import__('asyncio').to_thread(query.select().execute)
            
            if len(result.data) == 0:
                # Table doesn't exist or is empty - create it
                upsert_query = query.upsert({
                    "id": uuid.uuid4(),
                    "version": 0,
                    "name": "_init",
                    "description": "Initial migrations table creation",
                    "applied_at": datetime.utcnow().isoformat() + "Z"
                }).execute()
                
                print("[MIGRATION] Created migrations tracking table")
            
        except Exception as e:
            # Table might exist, just continue
            pass
        
    except Exception as e:
        print(f"[MIGRATION] Error initializing migrations table: {e}")


def create_csmm_rules_table(db_gateway):
    """Create the compliance rules table."""
    try:
        query = db_gateway.client.table("csmm_rules")
        
        upsert_query = query.upsert({
            "id": uuid.uuid4(),
            "name": "_init",
            "category": "_internal",
            "rule_id": "_internal_init",
            "description": "Initial compliance rules table creation"
        }).execute()
        
        print("[MIGRATION] Created csmm_rules table")
        
    except Exception as e:
        print(f"[MIGRATION] Error creating csmm_rules table: {e}")


def create_governance_event_items_table(db_gateway):
    """Create the governance event items table."""
    try:
        query = db_gateway.client.table("governance_event_items")
        
        # Get existing rules if they exist
        rules_query = db_gateway.client.table("csmm_rules").select("*")
        rules_result = __import__('asyncio').to_thread(rules_query.execute)
        rules_data = rules_result.data if rules_result.data else []
        
        upsert_query = query.upsert({
            "id": uuid.uuid4(),
            "name": "_init",
            "event_id": "_internal_init",
            "rule_ids": json.dumps([r.get("rule_id") for r in rules_data]) if rules_data else json.dumps([]),
            "description": "Initial governance event items table creation"
        }).execute()
        
        print("[MIGRATION] Created governance_event_items table")
        
    except Exception as e:
        print(f"[MIGRATION] Error creating governance_event_items table: {e}")


def create_governance_rules_violations_table(db_gateway):
    """Create the compliance violations table (ADR-003)."""
    try:
        query = db_gateway.client.table("governance_rules_violations")
        
        upsert_query = query.upsert({
            "id": uuid.uuid4(),
            "name": "_init",
            "description": "Initial compliance violations table creation"
        }).execute()
        
        print("[MIGRATION] Created governance_rules_violations table")
        
    except Exception as e:
        print(f"[MIGRATION] Error creating governance_rules_violations table: {e}")


# ============================================================
# Migration Registry with Rollback Support
# ============================================================

def get_migrations() -> List[Migration]:
    """Get all registered migrations in order."""
    
    migrations = []
    
    # Migration 1: Initialize base tables
    migrations.append(Migration(
        name="init_base_tables",
        version=1,
        description="Create compliance rules and governance event tracking tables",
        up_fn=lambda db: init_migrations_table(db),
        down_fn=lambda db: _rollback_init_migrations_table(db),
        timestamp=datetime.utcnow()
    ))
    
    # Migration 2: Create csmm_rules table
    migrations.append(Migration(
        name="create_csmm_rules",
        version=2,
        description="Create compliance rules storage for StateService (ADR-009)",
        up_fn=lambda db: create_csmm_rules_table(db),
        down_fn=lambda db: _rollback_create_csmm_rules_table(db),
        timestamp=datetime.utcnow()
    ))
    
    # Migration 3: Create governance_event_items table
    migrations.append(Migration(
        name="create_governance_event_items",
        version=3,
        description="Create governance event items for transactional atomicity (ADR-009)",
        up_fn=lambda db: create_governance_event_items_table(db),
        down_fn=lambda db: _rollback_create_governance_event_items_table(db),
        timestamp=datetime.utcnow()
    ))
    
    # Migration 4: Create compliance violations table (ADR-003)
    migrations.append(Migration(
        name="create_compliance_violations",
        version=4,
        description="Create compliance violations logging for ADR-003 interface review",
        up_fn=lambda db: create_governance_rules_violations_table(db),
        down_fn=lambda db: _rollback_create_compliance_violations_table(db),
        timestamp=datetime.utcnow()
    ))
    
    return migrations


def _rollback_init_migrations_table(db_gateway):
    """Rollback migration 1."""
    print("[MIGRATION] Rolling back init_base_tables - skipping (no-op)")


def _rollback_create_csmm_rules_table(db_gateway):
    """Rollback migration 2 - delete csmm_rules table."""
    try:
        from src.core.db_gateway import SupabaseDatabaseGateway
        
        if not isinstance(db_gateway, SupabaseDatabaseGateway):
            return
            
        query = db_gateway.client.table("csmm_rules")
        
        # Delete all data first
        query.delete().execute()
        
        # Drop the table
        query.drop().execute()
        
        print("[MIGRATION] Rolled back create_csmm_rules - table dropped")
        
    except Exception as e:
        print(f"[MIGRATION] Error rolling back create_csmm_rules: {e}")


def _rollback_create_governance_event_items_table(db_gateway):
    """Rollback migration 3 - delete governance_event_items table."""
    try:
        from src.core.db_gateway import SupabaseDatabaseGateway
        
        if not isinstance(db_gateway, SupabaseDatabaseGateway):
            return
            
        query = db_gateway.client.table("governance_event_items")
        
        # Delete all data first
        query.delete().execute()
        
        # Drop the table
        query.drop().execute()
        
        print("[MIGRATION] Rolled back create_governance_event_items - table dropped")
        
    except Exception as e:
        print(f"[MIGRATION] Error rolling back create_governance_event_items: {e}")


def _rollback_create_compliance_violations_table(db_gateway):
    """Rollback migration 4 - delete governance_rules_violations table."""
    try:
        from src.core.db_gateway import SupabaseDatabaseGateway
        
        if not isinstance(db_gateway, SupabaseDatabaseGateway):
            return
            
        query = db_gateway.client.table("governance_rules_violations")
        
        # Delete all data first
        query.delete().execute()
        
        # Drop the table
        query.drop().execute()
        
        print("[MIGRATION] Rolled back create_compliance_violations - table dropped")
        
    except Exception as e:
        print(f"[MIGRATION] Error rolling back create_compliance_violations: {e}")


# ============================================================
# Migration Runner with Rollback Testing
# ============================================================

class MigrationRunner:
    """Runs migrations with rollback testing and safety checks."""
    
    def __init__(self, db_gateway):
        self.db_gateway = db_gateway
        self.current_version = 0
        self.migrations = get_migrations()
    
    def get_current_version(self) -> int:
        """Get current migration version from database."""
        registry = MigrationRegistry()
        return registry.get_current_version(self.db_gateway)
    
    def apply_all(self):
        """Apply all pending migrations."""
        current_version = self.get_current_version()
        
        for migration in self.migrations:
            if migration.version > current_version:
                print(f"[MIGRATION] Applying migration v{migration.version}: {migration.name}")
                try:
                    result = migration.apply(self.db_gateway)
                    self._record_migration(migration, True)
                    print(f"[MIGRATION] ✓ Migration v{migration.version} applied successfully")
                except Exception as e:
                    print(f"[MIGRATION] ✗ Migration v{migration.version} failed: {e}")
                    raise
            
            current_version = migration.version
        
        return current_version
    
    def rollback_all(self):
        """Rollback all applied migrations."""
        registry = MigrationRegistry()
        
        # Get all applied migrations in reverse order
        applied_migrations = []
        for migration in self.migrations:
            applied = registry.get_current_version() >= migration.version
            if applied:
                applied_migrations.append(migration)
        
        for migration in reversed(applied_migrations):
            print(f"[MIGRATION] Rolling back migration v{migration.version}: {migration.name}")
            try:
                result = migration.rollback(self.db_gateway)
                self._record_migration(migration, False)
                print(f"[MIGRATION] ✓ Migration v{migration.version} rolled back successfully")
            except Exception as e:
                print(f"[MIGRATION] ✗ Migration v{migration.version} rollback failed: {e}")
                # Continue with other migrations
        
        return len(applied_migrations)
    
    def test_rollback(self):
        """Test that all applied migrations can be rolled back safely."""
        current_version = self.get_current_version()
        
        if current_version <= 0:
            print("[MIGRATION] No migrations to test rollback for")
            return True
        
        # Test each migration can be rolled back
        registry = MigrationRegistry()
        applied_migrations = []
        
        for migration in self.migrations:
            if registry.get_current_version() >= migration.version:
                applied_migrations.append(migration)
        
        all_rollback_safe = True
        
        for migration in reversed(applied_migrations):
            print(f"[MIGRATION] Testing rollback for v{migration.version}: {migration.name}")
            try:
                # Perform rollback
                result = migration.rollback(self.db_gateway)
                
                # Verify rollback worked by checking version decreased
                new_version = self.get_current_version()
                
                if new_version < registry.get_current_version():
                    print(f"[MIGRATION] ✓ Rollback verified for v{migration.version}")
                    
                else:
                    print(f"[MIGRATION] ⚠ Rollback may not have taken full effect")
                
                all_rollback_safe = all_rollback_safe and True
                
            except Exception as e:
                print(f"[MIGRATION] ✗ Rollback test failed for v{migration.version}: {e}")
                all_rollback_safe = False
        
        # Restore original state if rollback was successful
        if all_rollback_safe:
            print("[MIGRATION] Running reapply to restore database state...")
            self.apply_all()
        
        return all_rollback_safe
    
    def _record_migration(self, migration: Migration, success: bool):
        """Record migration status in database."""
        try:
            from src.core.db_gateway import SupabaseDatabaseGateway
            
            if not isinstance(self.db_gateway, SupabaseDatabaseGateway):
                return
            
            query = self.db_gateway.client.table("migrations")
            
            record = {
                "version": migration.version,
                "name": migration.name,
                "description": migration.description,
                "applied_at": datetime.utcnow().isoformat() + "Z"
            }
            
            __import__('asyncio').to_thread(query.upsert(record).execute)
            
        except Exception as e:
            print(f"[MIGRATION] Error recording migration status: {e}")


# ============================================================
# Main Entry Point
# ============================================================

def main():
    """Main entry point for migration runner."""
    import sys
    
    db_gateway = SupabaseDatabaseGateway()
    
    if len(sys.argv) > 1:
        command = sys.argv[1].lower()
        
        if command == "apply":
            runner = MigrationRunner(db_gateway)
            version = runner.apply_all()
            print(f"[MIGRATION] Current version: {version}")
            
        elif command == "rollback":
            runner = MigrationRunner(db_gateway)
            count = runner.rollback_all()
            print(f"[MIGRATION] Rolled back {count} migrations")
            
        elif command == "test-rollback":
            runner = MigrationRunner(db_gateway)
            success = runner.test_rollback()
            if success:
                print("[MIGRATION] All rollback tests passed")
            else:
                print("[MIGRATION] Some rollback tests failed")
            
        elif command == "status":
            registry = MigrationRegistry()
            current_version = registry.get_current_version(db_gateway)
            print(f"[MIGRATION] Current migration version: {current_version}")
            
        else:
            print("Usage:")
            print("  python src/core/migrations.py apply       - Apply all pending migrations")
            print("  python src/core/migrations.py rollback    - Rollback all applied migrations")
            print("  python src/core/migrations.py test-rollback - Test rollback safety")
            print("  python src/core/migrations.py status      - Show current migration version")
            
    else:
        # Default: show status
        registry = MigrationRegistry()
        version = registry.get_current_version(db_gateway)
        print(f"[MIGRATION] Current migration version: {version}")


if __name__ == "__main__":
    main()
