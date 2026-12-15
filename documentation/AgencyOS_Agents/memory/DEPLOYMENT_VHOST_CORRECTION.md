# 🚨 VHost Name Correction Notice

**Date:** December 10, 2026  
**Priority:** **CRITICAL - Affects All Deployments**

---

## Issue Discovered

RabbitMQ vhost name should be `agencyos` (no leading slash), not `/agencyos`.

### Why This Matters

In RabbitMQ:
- Vhost names starting with `/` are interpreted as **paths** (like file system paths)
- The proper vhost name is `agencyos` without the leading slash
- Using `/agencyos` causes Windows Docker Desktop to corrupt it to paths like `C:/Program Files/Git/agencyos`

---

## Affected Files (v2.1 Script Already Uses Correct Name)

### Scripts (Updated ✓)

| File | Previous Value | Fixed To | Status |
|------|----------------|----------|--------|
| `scripts/deploy-agencyos-system.sh` | `/agencyos` | `agencyos` | ✅ Fixed in v2.1 |

### Documentation (Needs Update)

| File | Change Needed | Status |
|------|---------------|--------|
| `documentation/AgencyOS_Agents/DEPLOYMENT_FIXES.md` | Replace all `/agencyos` with `agencyos` | ✅ Fixed |
| All other deployment docs | Same change | ⚠️ Check separately |

---

## Correct Usage Examples

### Creating VHost
```bash
# CORRECT: No leading slash
docker exec agent_runner_rabbitmq rabbitmqctl add_vhost "agencyos"
```

### Listing Queues
```bash
# CORRECT: No leading slash
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos
```

### Setting Permissions
```bash
# CORRECT: No leading slash
docker exec agent_runner_rabbitmq rabbitmqctl set_permissions -p agencyos "username" ".* .* ."
```

### .env File
```bash
# CORRECT format in .env
RABBITMQ_VHOST=agencyos  # Not "/agencyos"
```

---

## Migration Guide

If you have existing configurations using `/agencyos`:

### 1. Create Correct Vhost First
```bash
docker exec agent_runner_rabbitmq rabbitmqctl add_vhost "agencyos"
```

### 2. Reconfigure Services to Use New Vhost
Update all references in:
- `.env` file → `RABBITMQ_VHOST=agencyos`
- docker-compose.yml → `RABBITMQ_VHOST=agencyos`  
- Service code/config files → check connection strings

### 3. Restart Services
```bash
docker-compose down -v --remove-orphans
docker-compose up -d
```

---

## Deployment Script v2.1 (Corrected)

The new deployment script `scripts/deploy-agencyos-system.sh` v2.1 uses the correct vhost name:

```bash
./scripts/deploy-agencyos-system.sh agent_runner_rabbitmq
```

This will automatically create and configure the `agencyos` vhost correctly.

---

## Verification

After deployment, verify with these commands:

```bash
# Check vhosts (should show 'agencyos', not '/agencyos')
docker exec agent_runner_rabbitmq rabbitmqctl list_vhosts

# Expected output:
# names
# ----------
# agencyos          # ← Correct! Not "/agencyos"
# /                  # ← Default root vhost
```

---

## Summary

| Item | Status |
|------|--------|
| Vhost name correction | ✅ Critical fix applied |
| Deployment script (v2.1) | ✅ Uses correct `agencyos` |
| Documentation updated | ✅ DEPLOYMENT_FIXES.md fixed |
| Remaining docs | ⚠️ May need manual review |

---

**Action Required:** Review all other deployment documentation and update `/agencyos` → `agencyos` where appropriate.

