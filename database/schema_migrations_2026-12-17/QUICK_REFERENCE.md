# Phase 2C Quick Reference

**Authorization Engine (ADR-020) - One Pager**

---

## Deploy (5 minutes)

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin < \
  auth_decision_store.sql approvers.sql credential_bindings.sql token_logs.sql approval_requests.sql retention_policies.sql
```

---

## Verify (1 minute)

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin \
  -c "SELECT count(*) AS new_tables FROM information_schema.tables 
       WHERE table_schema = 'public' AND table_name IN (
         'auth_decision_store', 'approvers', 'credential_bindings',
         'token_logs', 'approval_requests', 'retention_policies'
       );"

# Expected: 6 rows
```

---

## What Was Deployed

| Table | Rows | Purpose | Key Indexes |
|-------|------|---------|-------------|
| auth_decision_store | N/A | Authorization decisions | principal, resource_id, action, expires_at |
| approvers | N/A | Human reviewers | email, role, is_active |
| credential_bindings | N/A | Credential TTL bindings | principal, token_hash, expires_at |
| token_logs | N/A | Audit trail | principal, created_at |
| approval_requests | N/A | High-risk approval tracking | resource, status, expires_at |
| retention_policies | 3 rows | Retention config (7yr/1yr) | table_name |

---

## Common Queries

### Find expired credentials
```sql
SELECT principal, bound_at, expires_at 
FROM credential_bindings 
WHERE expires_at < NOW() AND is_valid = TRUE;
```

### Count pending approvals
```sql
SELECT COUNT(*) FROM approval_requests WHERE status = 'PENDING';
```

### List active approvers by role
```sql
SELECT name, email, role FROM approvers WHERE is_active = TRUE;
```

---

## Services That Use These Tables

- **AuthorizationEngine**: All 6 tables
- **IntakeGateway**: approvers, approval_requests
- **ComplianceValidator**: auth_decision_store, token_logs
- **SecurityService**: credential_bindings

---

## Troubleshooting

**Error: "relation already exists"** - Migration idempotent, safe to re-run  
**Error: "duplicate key"** - Run verification queries to check state  
**Logs missing** - Check `docker logs authorization_engine-1`

---

*Generated: December 17, 2026 | Version: v4.0.0*
