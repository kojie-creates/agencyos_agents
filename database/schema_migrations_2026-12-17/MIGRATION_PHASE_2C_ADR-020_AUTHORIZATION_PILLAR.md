# AgencyOS Database Migration Guide - Phase 2C: Authorization Engine (ADR-020)

## Executive Summary

**Deployment Date:** December 17, 2026  
**System Version:** v4.0.0  
**Phase Purpose:** Authorization governance pillar tables per ADR-020  
**Total Tables:** 6 tables implementing the authorization stack  

---

## Table List - Phase 2C (ADR-020)

| # | Table Name | Category | Purpose | Status |
|---|------------|----------|---------|--------|
| 1 | auth_decision_store | Core Authorization | Stores authorization decisions with risk level and approver tracking | ✅ Applied |
| 2 | approvers | Approval Workflow | List of authorized human reviewers for approval workflows | ✅ Applied |
| 3 | credential_bindings | Security | Active credential bindings with TTL for fail-closed security | ✅ Applied |
| 4 | token_logs | Audit Trail | Audit trail for all authorization events and token lifecycle | ✅ Applied |
| 5 | approval_requests | Approval Workflow | Tracks high-risk authorization decisions requiring human approval | ✅ Applied |
| 6 | retention_policies | Retention | Retention policy configuration per ADR-020 | ✅ Applied |

---

## Table Definitions - Phase 2C (ADR-020)

### 1. auth_decision_store

**Purpose:** Stores authorization decisions with risk level and approver tracking.

**Columns:**
- decision_id (UUID, PRIMARY KEY, DEFAULT gen_random_uuid())
- principal (VARCHAR(255), NOT NULL) - Identity making the request
- resource_id (VARCHAR(255), NOT NULL)
- action (VARCHAR(100), NOT NULL)
- decision (VARCHAR(50), NOT NULL, CHECK IN ('ALLOW', 'DENY', 'REVIEW'))
- risk_level (SMALLINT, CHECK 1-5) - Risk severity
- approvers_approved (INTEGER, DEFAULT 0)
- created_at, expires_at (TIMESTAMP WITH TIME ZONE)
- revoked (BOOLEAN, DEFAULT FALSE)
- created_by (VARCHAR(255))

**Indexes:**
- idx_auth_decision_principal ON auth_decision_store(principal)
- idx_auth_decision_resource ON auth_decision_store(resource_id)
- idx_auth_decision_action ON auth_decision_store(action)
- idx_auth_decision_expires ON auth_decision_store(expires_at)
- idx_auth_decision_created ON auth_decision_store(created_at)

**Comments:**
- TABLE: 'Stores authorization decisions with risk level and approver tracking (Phase 2C, ADR-020)'

---

### 2. approvers

**Purpose:** List of authorized human reviewers for approval workflows.
**Purpose:** List of authorized human reviewers for approval workflows.

**Columns:**
- approver_id (UUID, PRIMARY KEY, DEFAULT gen_random_uuid())
- email (VARCHAR(255), NOT NULL)
- name (VARCHAR(255))
- role (VARCHAR(100), NOT NULL)
- is_active (BOOLEAN, DEFAULT TRUE)
- notified_at (TIMESTAMP WITH TIME ZONE)
- created_at (TIMESTAMP WITH TIME ZONE, DEFAULT NOW())

**Indexes:**
- idx_approvers_email ON approvers(email)
- idx_approvers_role ON approvers(role)
- idx_approvers_active ON approvers(is_active)

**Comments:**
- TABLE: 'List of authorized human reviewers for approval workflows (Phase 2C, ADR-020)'
---

### 3. credential_bindings

**Purpose:** Stores active credential bindings with TTL for fail-closed security.

**Columns:**
- binding_id (UUID, PRIMARY KEY, DEFAULT gen_random_uuid())
- principal (VARCHAR(255), NOT NULL)
- token_hash (VARCHAR(64), NOT NULL) - SHA-256 hash of JWT token
- bound_at (TIMESTAMP WITH TIME ZONE, NOT NULL, DEFAULT NOW())
- expires_at (TIMESTAMP WITH TIME ZONE, NOT NULL)
- is_valid (BOOLEAN, DEFAULT TRUE)
- revoked_by (UUID, REFERENCES auth_decision_store(decision_id))
- created_at (TIMESTAMP WITH TIME ZONE, DEFAULT NOW())

**Indexes:**
- idx_credential_bindings_principal ON credential_bindings(principal)
- idx_credential_bindings_token_hash ON credential_bindings(token_hash)
- idx_credential_bindings_expires ON credential_bindings(expires_at)

**Comments:**
- TABLE: 'Stores active credential bindings with TTL for fail-closed security (Phase 2C, ADR-020)'
---

### 4. token_logs

**Purpose:** Audit trail for all authorization events and token lifecycle.

**Columns:**
- log_id (UUID, PRIMARY KEY, DEFAULT gen_random_uuid())
- principal (VARCHAR(255), NOT NULL)
- token_hash (VARCHAR(64))
- action (VARCHAR(100), NOT NULL)
- result (VARCHAR(50)) - SUCCESS, DENIED, EXPIRED, REVOKED
- details (JSONB, DEFAULT '{}')
- created_at (TIMESTAMP WITH TIME ZONE, DEFAULT NOW())

**Indexes:**
- idx_token_logs_principal ON token_logs(principal)
- idx_token_logs_created ON token_logs(created_at)

**Comments:**
- TABLE: 'Audit trail for all authorization events and token lifecycle (Phase 2C, ADR-020)'
---

### 5. approval_requests

**Purpose:** Tracks high-risk authorization decisions requiring human approval (risk levels 3-5).

**Columns:**
- request_id (UUID, PRIMARY KEY, DEFAULT gen_random_uuid())
- resource_type (VARCHAR(100), NOT NULL)
- resource_id (VARCHAR(255), NOT NULL)
- action (VARCHAR(100), NOT NULL)
- risk_level (SMALLINT, CHECK 3-5) - Only high-risk requests need approval
- status (VARCHAR(50), NOT NULL, DEFAULT 'PENDING') - PENDING, APPROVED, DENIED, EXPIRED
- requestor (VARCHAR(255), NOT NULL)
- approver_email (VARCHAR(255))
- approved_by (UUID, REFERENCES approvers(approver_id))
- requested_at, approved_at (TIMESTAMP WITH TIME ZONE)
- expires_at (TIMESTAMP WITH TIME ZONE)
- decision_reason (TEXT)
- created_at (TIMESTAMP WITH TIME ZONE, DEFAULT NOW())

**Indexes:**
- idx_approval_requests_resource ON approval_requests(resource_type, resource_id)
- idx_approval_requests_status ON approval_requests(status)
- idx_approval_requests_expires ON approval_requests(expires_at)
- idx_approval_requests_requestor ON approval_requests(requestor)

**Comments:**
- TABLE: 'Tracks high-risk authorization decisions requiring human approval (Phase 2C, ADR-020)'
---

### 6. retention_policies

**Purpose:** Retention policy configuration per ADR-020.

**Columns:**
- policy_id (UUID, PRIMARY KEY, DEFAULT gen_random_uuid())
- table_name (VARCHAR(255), NOT NULL, UNIQUE)
- authority_days (SMALLINT, NOT NULL) - How long to keep active decisions
- audit_days (SMALLINT, NOT NULL) - How long to keep audit logs
- anonymize (BOOLEAN, DEFAULT TRUE)
- created_at, updated_at (TIMESTAMP WITH TIME ZONE)

**Default Values per ADR-020:**
| Table | Authority Days | Audit Days |
|-------|----------------|------------|
| auth_decision_store | 2555 (7 years) | 365 (1 year) |
| token_logs | 730 (2 years) | 365 (1 year) |
| credential_bindings | 2555 (7 years) | 365 (1 year) |

**Indexes:**
- idx_retention_table_name ON retention_policies(table_name)

**Comments:**
- TABLE: 'Retention policy configuration per ADR-020 (Phase 2C, ADR-020)'
---

## Migration Status - Phase 2C (ADR-020)

| Table | Applied Date | SQL File Location | Status |
|-------|--------------|-------------------|--------|
| auth_decision_store | Dec 17, 2026 | schema_migrations_2026-12-17/auth_decision_store.sql | ✅ Active |
| approvers | Dec 17, 2026 | schema_migrations_2026-12-17/approvers.sql | ✅ Active |
| credential_bindings | Dec 17, 2026 | schema_migrations_2026-12-17/credential_bindings.sql | ✅ Active |
| token_logs | Dec 17, 2026 | schema_migrations_2026-12-17/token_logs.sql | ✅ Active |
| approval_requests | Dec 17, 2026 | schema_migrations_2026-12-17/approval_requests.sql | ✅ Active |
| retention_policies | Dec 17, 2026 | schema_migrations_2026-12-17/retention_policies.sql | ✅ Active |

---

## ADR-020 Configuration Values Applied

```
APPROVERS=security.oncall@agencyos.com,compliance.officer@agencyos.com
APPROVAL_RISK_THRESHOLD=3
RETENTION_AUTHORITY_DECISIONS_DAYS=2555
RETENTION_AUDIT_EVENTS_DAYS=365
IDP_PROVIDER=supabase
JWT_LIFETIME_MINUTES=15
JWKS_ENDPOINT=https://auth.supabase.co/v1/credentials
```

---

## Notes

- All Phase 2C tables were successfully applied to Supabase database `Orin` on December 17, 2026
- Tables are referenced by authorization_engine service and compliance validator
- Migration files are version-controlled in `database/schema_migrations_2026-12-17/`
