# AgencyOS Database Migration - Step by Step Guide

**Phase 2C: Authorization Engine (ADR-020)**  
**Date:** December 17, 2026 | **Version:** v4.0.0

---

## Overview

This folder contains migration scripts for the Authorization Engine pillar tables defined in ADR-020. Follow the numbered steps below to deploy and verify these changes.

## Quick Links

| Step | File | Description |
|------|------|-------------|
| **STEP_0_README** | This file | Overview and prerequisites |
| **STEP_1_CHECK** | STEP_1_VERIFY_PREREQUISITES.md | Check environment setup |
| **STEP_2_MIGRATE** | STEP_2_APPLY_MIGRATIONS.md | Apply migration scripts |
| **STEP_3_VERIFY** | STEP_3_VERIFICATION_QUERIES.md | Verify tables exist and work |

---

## Phase 2C Tables Summary

| # | Table Name | Category | Purpose |
|---|------------|----------|---------|
| 1 | `auth_decision_store` | Core Authorization | Stores authorization decisions with risk level and approver tracking |
| 2 | `approvers` | Approval Workflow | List of authorized human reviewers for approval workflows |
| 3 | `credential_bindings` | Security | Active credential bindings with TTL for fail-closed security |
| 4 | `token_logs` | Audit Trail | Audit trail for all authorization events and token lifecycle |
| 5 | `approval_requests` | Approval Workflow | Tracks high-risk authorization decisions requiring human approval |
| 6 | `retention_policies` | Retention | Retention policy configuration per ADR-020 |

---

## Pre-requisites

Before proceeding, ensure:

1. ✅ Supabase PostgreSQL container running (`agencyos_agents_supabase`)
2. ✅ Database `Orin` is accessible
3. ✅ You have write access to the database
4. ✅ Docker environment is set up correctly

---

## Quick Deployment Command

If all prerequisites are met, run this single command:

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin < auth_decision_store.sql approvers.sql credential_bindings.sql token_logs.sql approval_requests.sql retention_policies.sql
```

---

## Next Steps

1. Start with **STEP_1_CHECK** to verify prerequisites
2. Follow **STEP_2_MIGRATE** to apply the migrations
3. Run **STEP_3_VERIFY** to confirm successful deployment
