#!/usr/bin/env python3
"""
Migration 005: Authorization Governance Tables (Python companion to
sql/scripts/005_authorization_governance.sql).

Follows src/migrations/004_add_authorization_layer_tables.py style:
MigrationRegistry entry, MigrationRunner.apply/rollback, db_gateway.execute
with DDL statements. Covers all 8 tables needed for the full ADR-020
authorization + governance stack.
"""

import json
from dataclasses import dataclass
from typing import Any, List


TABLE_DDL = {
    "policy_rules": """CREATE TABLE IF NOT EXISTS policy_rules (
    rule_id TEXT PRIMARY KEY,
    rule_code TEXT NOT NULL UNIQUE CHECK (rule_code ~ '^AUTH-R[0-9]{4}$'),
    action_type TEXT NOT NULL,
    permission_level TEXT NOT NULL CHECK (permission_level IN ('read', 'write', 'admin')),
    resource_pattern TEXT,
    decision TEXT NOT NULL CHECK (decision IN ('allow', 'deny', 'require_approval')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);""",
    "identity_credentials": """CREATE TABLE IF NOT EXISTS identity_credentials (
    credential_id TEXT PRIMARY KEY,
    actor_id TEXT NOT NULL,
    issued_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL CHECK (expires_at > issued_at),
    signature TEXT NOT NULL,
    issuer TEXT NOT NULL DEFAULT 'supabase_auth'
);""",
    "retention_policies": """CREATE TABLE IF NOT EXISTS retention_policies (
    policy_id TEXT PRIMARY KEY,
    ledger TEXT NOT NULL CHECK (ledger IN ('authority_decisions', 'audit_events')),
    compliance_mandate TEXT NOT NULL,
    retention_days INTEGER NOT NULL CHECK (retention_days > 0),
    anonymization_required BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);""",
    "credential_bindings": """CREATE TABLE IF NOT EXISTS credential_bindings (
    binding_id TEXT PRIMARY KEY,
    credential_id TEXT NOT NULL,
    target_id TEXT NOT NULL,
    scope JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (credential_id, target_id)
);""",
    "approval_requests": """CREATE TABLE IF NOT EXISTS approval_requests (
    request_id TEXT PRIMARY KEY,
    action_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action_path TEXT NOT NULL,
    scope JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED')),
    approver_id TEXT,
    approver_type TEXT CHECK (approver_type IN ('USER', 'ROLE', 'SYSTEM')),
    approver_name TEXT,
    risk_score INTEGER CHECK (risk_score BETWEEN 1 AND 4),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at TIMESTAMPTZ
);""",
    "authority_tokens": """CREATE TABLE IF NOT EXISTS authority_tokens (
    token_id TEXT PRIMARY KEY,
    actor_id TEXT NOT NULL,
    action_path TEXT NOT NULL,
    scope JSONB NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    issued_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL CHECK (expires_at > issued_at),
    status TEXT NOT NULL DEFAULT 'ISSUED' CHECK (status IN ('ISSUED', 'CONSUMED', 'REVOKED', 'EXPIRED')),
    consumed_at TIMESTAMPTZ
);""",
    "authority_decisions": """CREATE TABLE IF NOT EXISTS authority_decisions (
    decision_id TEXT PRIMARY KEY,
    token_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action_path TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('GRANT', 'DENY', 'CONSUMED', 'REVOKED')),
    rationale TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);""",
    "audit_events": """CREATE TABLE IF NOT EXISTS audit_events (
    event_id TEXT PRIMARY KEY,
    endpoint TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('GRANTED', 'DENIED', 'CONSUMED', 'REVOKED', 'PENDING_APPROVAL')),
    risk_score INTEGER CHECK (risk_score BETWEEN 1 AND 4),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);""",
}

INDEX_DDL = {
    "policy_rules": ["CREATE INDEX IF NOT EXISTS idx_policy_rules_active ON policy_rules (is_active);"],
    "identity_credentials": [
        "CREATE INDEX IF NOT EXISTS idx_identity_credentials_actor ON identity_credentials (actor_id);",
        "CREATE INDEX IF NOT EXISTS idx_identity_credentials_expiry ON identity_credentials (expires_at);",
    ],
    "retention_policies": ["CREATE INDEX IF NOT EXISTS idx_retention_policies_ledger ON retention_policies (ledger);"],
    "credential_bindings": ["CREATE INDEX IF NOT EXISTS idx_credential_bindings_target ON credential_bindings (target_id);"],
    "approval_requests": ["CREATE INDEX IF NOT EXISTS idx_approval_requests_status ON approval_requests (status);"],
    "authority_tokens": [
        "CREATE INDEX IF NOT EXISTS idx_authority_tokens_actor ON authority_tokens (actor_id);",
        "CREATE INDEX IF NOT EXISTS idx_authority_tokens_status ON authority_tokens (status);",
    ],
    "authority_decisions": ["CREATE INDEX IF NOT EXISTS idx_authority_decisions_token ON authority_decisions (token_id);"],
    "audit_events": [
        "CREATE INDEX IF NOT EXISTS idx_audit_events_created ON audit_events (created_at);",
        "CREATE INDEX IF NOT EXISTS idx_audit_events_actor ON audit_events (actor_id);",
    ],
}


class Migration005:
    """Apply migration 005: all authorization + governance tables."""

    VERSION = "005"
    TABLES = list(TABLE_DDL.keys())

    def __init__(self, db_gateway: Any = None):
        self.db_gateway = db_gateway

    def apply(self) -> bool:
        """Apply DDL for all 8 tables + indexes."""
        if not self.db_gateway:
            raise RuntimeError("No db_gateway configured")
        try:
            self.db_gateway.execute("BEGIN;")
            for t in self.TABLES:
                self.db_gateway.execute(TABLE_DDL[t])
                for idx in INDEX_DDL[t]:
                    self.db_gateway.execute(idx)
            self.db_gateway.execute("COMMIT;")
            return True
        except Exception as e:
            print(f"Migration 005 failed: {e}")
            self.db_gateway.execute("ROLLBACK;")
            return False

    def rollback(self) -> bool:
        """Drop all tables created by migration 005."""
        try:
            self.db_gateway.execute("BEGIN;")
            for t in self.TABLES:
                self.db_gateway.execute(f"DROP TABLE IF EXISTS {t};")
            self.db_gateway.execute("COMMIT;")
            return True
        except Exception as e:
            print(f"Migration 005 rollback failed: {e}")
            self.db_gateway.execute("ROLLBACK;")
            return False


if __name__ == "__main__":
    # Fake gateway demo: prints DDL that would be applied
    class FakeGateway:
        def execute(self, sql, *params):
            print(sql.splitlines()[0])

    m = Migration005(FakeGateway())
    print("Applying migration 005 (8 tables):")
    ok = m.apply()
    print(f"Result: {'success' if ok else 'failure'}")
