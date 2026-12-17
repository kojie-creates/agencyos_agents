# Step 3: Verification Queries

**Objective:** Confirm all tables exist and are functional.

---

## Query 1: Verify All Tables Exist

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin \
  -c "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name;"
```

**Expected Result:** Should include all 11 tables (5 from Phase 2B + 6 from Phase 2C)

---

## Query 2: List Only New Phase 2C Tables

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin \
  -c "SELECT table_name FROM information_schema.tables 
       WHERE table_schema = 'public' AND table_name IN (
         'auth_decision_store', 'approvers', 'credential_bindings',
         'token_logs', 'approval_requests', 'retention_policies'
       ) ORDER BY table_name;"
```

**Expected Output:**
```
      table_name      
----------------------
 approval_requests
 approvers
 auth_decision_store
 credential_bindings
 retention_policies
 token_logs
(6 rows)
```

---

## Query 3: Verify Table Structure (Example)

Check the schema of one table to confirm columns were created:

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin \
  -c "\d auth_decision_store"
```

**Expected Output:** Shows all columns, indexes, and constraints for `auth_decision_store`

---

## Query 4: Verify Retention Policies Are Set

Confirm retention configuration per ADR-020:

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin \
  -c "SELECT table_name, authority_days, audit_days FROM retention_policies;"
```

**Expected Output:**
```
      table_name      | authority_days | audit_days 
----------------------+----------------+------------
 auth_decision_store  |          2555   |       365  
 token_logs           |           730   |       365  
 credential_bindings  |          2555   |       365  
```

---

## Query 5: Count Indexes Created

Verify indexes were created for each table:

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin \
  -c "SELECT count(*) FROM pg_indexes WHERE schemaname = 'public' 
       AND tablename IN ('auth_decision_store', 'approvers', 'credential_bindings',
                          'token_logs', 'approval_requests', 'retention_policies');"
```

**Expected Output:** Should return 21+ indexes (multiple per table)

---

## Query 6: Verify Foreign Key Constraints

Check that FK constraints reference other tables correctly:

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin \
  -c "SELECT conname, conrelname, confrelname FROM pg_constraint 
       WHERE conname LIKE '%auth_decision_store%' OR conname LIKE '%credential_bindings%'
         OR conname LIKE '%approval_requests%';"
```

**Expected Output:** Shows foreign key relationships between tables

---

## All Verifications Complete ✅

If all queries return expected results, migration is successful.

---

## Final Check: Deployment Verification Commands

From the MIGRATION_COMPLETE_SUMMARY.md:

```bash
# Verify all tables exist in Supabase container
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin \
  -c "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name;"

# Verify ADR-020 configuration is loaded (check logs)
docker logs authorization_engine-1 --tail=5 2>&1 | grep "Human-involvement"
```

---

## Migration Complete!

All Phase 2C tables are now deployed and verified.
