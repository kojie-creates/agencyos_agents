# Step 1: Verify Prerequisites

**Objective:** Confirm your environment is ready for migration.

---

## Check 1: Docker Container Status

Ensure the Supabase container is running:

```bash
docker ps | grep agencyos_agents_supabase
```

**Expected Output:**
```
agencyos_agents_supabase     <container-id>     <image>     Up a few minutes
```

**If container is not running:**
```bash
docker start agencyos_agents_supabase
```

---

## Check 2: Database Connectivity

Test connection to the `Orin` database:

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin -c "SELECT 'Connected' AS status;"
```

**Expected Output:**
```
       status
------------------
 Connected
```

**If you get connection errors:**
- Verify PostgreSQL user credentials in your Docker environment
- Check that the `Orin` database exists:
  ```bash
  docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d postgres -c "\l"
  ```

---

## Check 3: Verify Current Tables (Optional)

Check how many tables currently exist in the `public` schema:

```bash
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin \
  -c "SELECT COUNT(*) as table_count FROM information_schema.tables WHERE table_schema = 'public';"
```

**Expected Output:** (Should be 5-10 tables from previous phases)
```
 table_count 
-------------
          9
```

---

## Check 4: Review Migration Status Document

Read the migration summary to understand what will be created:

```bash
cat MIGRATION_COMPLETE_SUMMARY.md
```

This document lists:
- All 11 total tables (5 from Phase 2B + 6 from Phase 2C)
- Services that use these tables
- Verification commands

---

## Prerequisites Check Complete ✅

If all checks pass, proceed to **STEP_2_MIGRATE**.
