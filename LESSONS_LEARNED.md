# Lessons Learned: agencyos_agents_new v4.0.1 Deployment

## Key Issues & Solutions

### 1. Port Conflicts on Windows 🐛
**Problem:** Docker couldn't bind to ports 5672 (RabbitMQ) and 9090 (Prometheus)  
**Root Cause:** Windows processes from previous deployments holding port bindings  
**Solution:** Use `netstat -ano` to find PID, kill with `taskkill /F /PID <pid>`  
**Lesson:** Always check for process conflicts before starting services on Windows

### 2. YAML Indentation Sensitivity ⚠️
**Problem:** Multiple services had broken `depends_on` blocks with wrong indentation  
**Root Cause:** Copy-paste errors during manual config updates, inconsistent spacing  
**Solution:** Use Python script to find/replace exact patterns, or read file at exact lines  
**Lesson:** Never mix tab/space indentation; validate YAML with `docker-compose config`

### 3. Docker Image Tag Strategy 🏷️
**Problem:** Using v4.0.0 images when v4.0.1 was available  
**Root Cause:** Dockerfile build context didn't match deployment expectations  
**Solution:** Update docker-compose.yml to use pre-built `agencyos_agents_v4_0_1-*` images  
**Lesson:** Match image tags exactly; don't assume latest = correct version

### 4. RabbitMQ Vhost & User Management 🔐
**Problem:** Multiple user/vhost combinations existed (`isig_admin` on `/agencyos`, `isig_admin_agencyos` on `/`)  
**Root Cause:** Incremental deployments without cleanup, ADR-018 conflicts  
**Solution:** Standardized on `isig_admin` + `/agencyos` per deployment convention  
**Lesson:** Document user/vhost conventions in ADRs; remove obsolete credentials

### 5. RLS Policy Syntax Errors 🎯
**Problem:** `WITH CHECK` clauses incorrectly applied to SELECT policies  
**Root Cause:** SQL knowledge gap (WITH CHECK only for INSERT/UPDATE)  
**Solution:** Removed from SELECT policies, added to CREATE TABLE as-is  
**Lesson:** Review policy syntax carefully before applying; test each table separately

### 6. Supabase REST API Limitations 🌐
**Problem:** Can't create tables via REST API - requires SQL Editor  
**Root Cause:** REST API only supports CRUD operations on existing tables, not DDL  
**Solution:** Use Supabase Dashboard SQL editor for table creation and RLS setup  
**Lesson:** Know platform limitations; use appropriate tools (SQL editor vs REST API)

---

## Deployment Best Practices Going Forward

### 1. Pre-flight Checks
```bash
# Check port availability
netstat -ano | findstr ":5672"
netstat -ano | findstr ":9090"

# Check Docker status
docker info
docker-compose ps
```

### 2. Always Validate YAML
```bash
docker-compose -f docker-compose.yml config
```

### 3. Use Environment Variables, Not Hardcoded Values
```yaml
# GOOD:
RABBITMQ_USER: ${RABBITMQ_DEFAULT_USER}
# BAD:
RABBITMQ_USER: hardcoded-password
```

### 4. Keep ADRs Updated
- Document all architectural decisions (user/vhost conventions, RLS policies)
- Reference existing ADRs to avoid conflicts

---

## Common Error Patterns & Fixes

| Error Pattern | Fix |
|---------------|-----|
| `could not find expected ':'` | Missing colon in YAML key-value pair |
| `mapping values are not allowed` | Extra content after mapping value |
| `duplicate key 'networks'` | Removed duplicate entry |
| `port already allocated` | Kill process using that port |

---

## Tools & Commands Reference

### Windows Port Management:
```bash
# Find processes on specific port
netstat -ano | findstr ":PORT"

# Kill process by PID
taskkill /F /PID <pid>
```

### Docker Validation:
```bash
# Validate compose file
docker-compose config

# Check service status
docker-compose ps

# View logs
docker logs --tail 50 CONTAINER_NAME
```

### Supabase SQL Editor:
- Create tables: https://app.supabase.co/project/_/settings/database/sql
- Apply RLS policies: Same page (SQL editor supports DDL + DCL)

---

## Future Improvements

1. **Add CI Validation:** Run `docker-compose config` in CI pipeline to catch YAML errors early
2. **Use Docker Secrets:** Move sensitive credentials to Docker secrets instead of .env files
3. **Add Health Check Scripts:** Create startup scripts that verify all services are healthy before proceeding
4. **Document RLS Policies:** Create a separate policy documentation file that's version-controlled
5. **Automate Port Cleanup:** Add script to check/free ports before deployment

---

**Generated:** 2026-12-17  
**Version:** v4.0.1  
**Status:** Deployment Complete, Lessons Captured
