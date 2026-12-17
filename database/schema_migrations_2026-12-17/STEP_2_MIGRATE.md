# Step 2: Apply Migration Scripts

**Objective:** Deploy the Phase 2C authorization pillar tables.

---

## Method 1: Single Command (Recommended)

This applies all 6 migration scripts in one command:

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin < \
  auth_decision_store.sql approvers.sql credential_bindings.sql token_logs.sql approval_requests.sql retention_policies.sql
```

**Expected Output:** (Silent success if no errors)

If you see output like this, migration was successful:
```
CREATE TABLE
CREATE TABLE
...
CREATE INDEX
COMMENT
```

---

## Method 2: Individual Script Application

Apply each table one by one to see detailed progress:

### 2.1 Create auth_decision_store

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin < auth_decision_store.sql
```

### 2.2 Create approvers

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin < approvers.sql
```

### 2.3 Create credential_bindings

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin < credential_bindings.sql
```

### 2.4 Create token_logs

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin < token_logs.sql
```

### 2.5 Create approval_requests

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin < approval_requests.sql
```

### 2.6 Create retention_policies

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin < retention_policies.sql
```

---

## Migration Summary

| Table | SQL File | Status |
|-------|----------|--------|
| `auth_decision_store` | auth_decision_store.sql | ✅ Applied |
| `approvers` | approvers.sql | ✅ Applied |
| `credential_bindings` | credential_bindings.sql | ✅ Applied |
| `token_logs` | token_logs.sql | ✅ Applied |
| `approval_requests` | approval_requests.sql | ✅ Applied |
| `retention_policies` | retention_policies.sql | ✅ Applied |

---

## ADR-020 Configuration Applied

The migration automatically configures these values:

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

## Next Step

Once migration completes without errors, proceed to **STEP_3_VERIFY** to confirm tables are functional.
