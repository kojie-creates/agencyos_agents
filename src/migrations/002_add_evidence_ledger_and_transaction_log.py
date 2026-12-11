"""
Migration 002: Add evidence_ledger table and enhance transaction log

This migration adds:
1. evidence_ledger table for storing proof receipts (ADR-004)
2. Enhances interaction_log with idempotency tracking fields
3. Adds indexes for query optimization
"""

def migrate_up(db):
    """Execute the migration."""
    
    # 1. Create evidence_ledger table
    print("🔧 Creating evidence_ledger table...")
    db.execute("""
        CREATE TABLE IF NOT EXISTS evidence_ledger (
            receipt_uuid VARCHAR(64) PRIMARY KEY,
            source_message_id VARCHAR(255) NOT NULL,
            state_diff JSONB NOT NULL,
            proof_chain_hash CHAR(64) NOT NULL,
            justification TEXT NOT NULL,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            version INTEGER DEFAULT 1,
            
            -- Indexes for common query patterns
            INDEX idx_evidence_ledger_source (source_message_id),
            INDEX idx_evidence_ledger_hash (proof_chain_hash)
        );
    """)
    
    # 2. Add idempotency fields to interaction_log
    print("🔧 Adding idempotency fields to interaction_log...")
    db.execute("""
        ALTER TABLE IF EXISTS interaction_log 
        ADD COLUMN IF NOT EXISTS processing_state VARCHAR(32) NULL,
        ADD COLUMN IF NOT EXISTS retry_count INTEGER DEFAULT 0;
    """)
    
    # 3. Create unique index for idempotency prevention
    print("🔧 Creating unique index for idempotency...")
    db.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_interaction_idempotent 
        ON interaction_log (correlation_id, message_id, processing_state)
        WHERE processing_state IS NOT NULL;
    """)
    
    print("✅ Migration 002 completed successfully!")


def migrate_down(db):
    """Rollback the migration."""
    print("🔙 Rolling back migration 002...")
    db.execute("""
        DROP INDEX IF EXISTS idx_interaction_idempotent;
        ALTER TABLE interaction_log 
            DROP COLUMN IF EXISTS processing_state,
            DROP COLUMN IF EXISTS retry_count;
    """)
    
    print("⚠️  Dropping evidence_ledger table (destructive)...")
    db.execute("""
        DROP TABLE IF EXISTS evidence_ledger;
    """)
    
    print("✅ Migration rolled back!")


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1:
        direction = sys.argv[1].lower()
        db = DatabaseGateway()  # In real usage, use dependency injection
    else:
        print("Usage: python migration_002.py [up|down]")
        sys.exit(1)
    
    if direction in ["up", ""]:
        migrate_up(db)
    elif direction == "down":
        migrate_down(db)
