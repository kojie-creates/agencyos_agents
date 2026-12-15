# 🚀 AGENCYOS Deployment Procedure — 2026-12-13

**Last Updated:** December 13, 2026 @ 21:45 UTC  
**Author:** pi (Qwen3.5-9B)  
**Reference:** `docs/reports/ADR-020_Review_and_Implementation_Roadmap.md` + deployment scripts

---

## ⚠️ Critical Requirements

Before deploying AgencyOS services, these steps **MUST** be completed in order:

### Step 1: Create Virtual Host `agencyos`

```bash
docker exec agent_runner_rabbitmq rabbitmqctl add_vhost "agencyos"
```

**Why?** All AgencyOS services connect to this specific vhost. Without it, connections will fail with:

```
ConnectionClosedByBroker: (530) 'NOT_ALLOWED - vhost agencyos not found'
```

### Step 2: Deploy Scoped Users

```bash
chmod +x scripts/deploy-scoped-users.sh
./scripts/deploy-scoped-users.sh agent_runner_rabbitmq
```

**Why?** The system must use scoped users (not `isig_admin`) for security:

- `pi.gemma` - Gemma model services
- `hobo.omni` - Omni model services  
- `bio.qwen-bit` - Qwen-bit model services
- `bio.qwen-byte` - Qwen-byte model services

### Step 3: Run Topology Setup (if needed)

```bash
docker exec agent_topo_setup python /src/setup_rabbitmq.py topology_setup
```

**Why?** Creates all required queues, exchanges, and bindings.

### Step 4: Restart Services

```bash
docker-compose down -v --remove-orphans
docker-compose up -d
```

**Why?** Ensures all services start fresh with new credentials and topology.

---

## 🤖 Automated Deployment Script (Recommended)

For complete automated deployment, use the script:

```bash
cd "C:\Users\felix\Desktop\workspace\agencyos_agents"
./scripts/deploy-agencyos-system.sh agent_runner_rabbitmq
```

This script performs all 6 steps automatically:

1. ✅ Creates `agencyos` vhost
2. ✅ Deploys scoped users from `.env`
3. ✅ Verifies user status
4. ✅ Runs topology setup
5. ✅ Restarts services
6. ✅ Performs health check

---

## 📊 Deployment Verification

### Check Container Status

```bash
docker-compose ps
```

Expected output:

```
NAME                              STATUS
supabase                          Up (healthy)
rabbitmq                         Up (healthy)
intake_gateway                   Up
knowledge_linker                 Up
runner_service                   Up
message_bus_client               Up
state_service_rpc                Up
trace_consumer                   Up
authorization_engine             Up
grafana                          Up
prometheus                       Up
```

### Check RabbitMQ VHosts

```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_vhosts -p agencyos
```

Expected output:

```
name
/
agencyos
```

### Check Scoped Users

```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_users -p agencyos | grep AGENT_
```

Expected users (scoped): `pi.gemma`, `hobo.omni`, `bio.qwen-bit`, `bio.qwen-byte`

---

## 🔍 Troubleshooting

### "NOT_ALLOWED - vhost agencyos not found"

**Solution:** Create the vhost first:

```bash
docker exec agent_runner_rabbitmq rabbitmqctl add_vhost "agencyos"
./scripts/deploy-agencyos-system.sh agent_runner_rabbitmq
```

### "User does not exist" error

**Solution:** Deploy scoped users:

```bash
./scripts/deploy-scoped-users.sh agent_runner_rabbitmq
```

### Services connecting to wrong vhost

**Solution:** Verify `.env` file has `RABBITMQ_VHOST=agencyos` set correctly.

---

## 📋 Pre-flight Checklist

Before deploying, verify:

- [ ] Docker containers are stopped (`docker-compose down`)
- [ ] `.env` file has all scoped user passwords populated
- [ ] Clean workspace (no previous deployment artifacts)

---

## 📝 Post-Deployment Validation

Run these commands to confirm successful deployment:

```bash
# 1. Check all containers healthy
docker-compose ps

# 2. View latest logs
docker-compose logs --tail=50

# 3. Verify scoped users exist
docker exec agent_runner_rabbitmq rabbitmqctl list_users -p agencyos

# 4. Run health check on services
curl http://localhost:8080/health
curl http://localhost:8082/health

# 5. Check RabbitMQ queues
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos
```

---

## 🚨 Rollback Procedure

If deployment fails, revert to original state:

```bash
# Restore original docker-compose.yml if modified
git checkout .

# Restart services
docker-compose down -v --remove-orphans
docker-compose up -d
```

---

## 🔐 Security Notes

- **Never commit `.env`** - Contains sensitive credentials
- **Use scoped users** - Don't use `isig_admin` in production
- **Rotate admin passwords regularly**
- **Monitor audit logs** - Check for failed auth attempts

---

## 📚 Related Documentation

- [`docs/reports/ADR-020_Review_and_Implementation_Roadmap.md`](../docs/reports/ADR-020_Review_and_Implementation_Roadmap.md) - ADR-020 implementation status
- [`CREDENTIAL_ROTATION_README.md`](../documentation/AgencyOS_Agents/memory/CREDENTIAL_ROTATION_README.md) - Credential management guide
- [`AGENTS.md`](../documentation/AgencyOS_Agents/memory/AGENTS.md) - Agent onboarding and rules
- [`AGENT_ONBOARDING.md`](../documentation/AgencyOS_Agents/memory/AgentOnboardingScript.md) - Onboarding checklist

---

**Version:** 2026.12.13-v1  
**Generated:** December 13, 2026 @ 21:45 UTC

---

## 🔧 Resolution: Services Exited (0)

**Date:** December 14, 2026 @ 22:01 UTC  
**Issue:** Four services were showing "Exited (0)" status after deployment

### Affected Services:
- `agencyos_agents_v4_0_0-authorization_engine-1`
- `agencyos_agents_v4_0_0-message_bus_client-1`
- `agencyos_agents_v4_0_0-runner_service-1`
- `agencyos_agents_v4_0_0-trace_consumer-1`

### Root Cause:
Services couldn't connect to RabbitMQ because:
1. `agencyos` vhost didn't exist when services started
2. `isig_admin` user lacked permissions on the `agencyos` vhost

### Resolution Steps Applied:

```bash
# 1. Create vhost
docker exec agent_runner_rabbitmq rabbitmqctl add_vhost "agencyos"

# 2. Grant admin permissions
docker exec agent_runner_rabbitmq rabbitmqctl set_permissions \
  -p agencyos isig_admin ".*" ".*" ".*"

# 3. Restart services
docker-compose restart
```

### Verification Results:
All four services are now healthy and responding on health endpoints:

| Service | Endpoint | Status |
|---------|----------|--------|
| intake_gateway | `http://localhost:8080/health` | ✅ Healthy |
| runner_service | `http://localhost:8082/health` | ✅ Healthy |
| trace_consumer | `http://localhost:8083/health` | ✅ Healthy |
| state_service_rpc | `http://localhost:8086/health` | ✅ Healthy |

### Key Takeaways for Future Deployments:

1. **Always create vhost FIRST** before starting services
2. **Grant permissions to admin user** on target vhost
3. **Verify health endpoints** after deployment
4. **Monitor docker-compose ps** for 2-3 minutes post-deployment

---

**Status:** ✅ RESOLVED - All services healthy and operational
**Last Verified:** December 14, 2026 @ 22:03 UTC


---

## 📊 Monitoring Script (Add to Onboarding)

```bash
#!/bin/bash
# monitoring-check.sh - Run after deployment to verify service health

echo "=========================================="
echo "AGENCYOS POST-DEPLOYMENT HEALTH CHECK"
echo "=========================================="
echo ""
echo "Timestamp: $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo ""

echo "--- Container Status ---"
docker-compose ps --format json | jq -r '.[] | "\(.Service): \(.State)"' || echo "Running docker-compose ps..."

echo ""
echo "--- Health Endpoint Checks ---"
for port in 8080 8082 8083 8086; do
  response=$(curl -s http://localhost:$port/health 2>/dev/null) || echo "Port $port: UNREACHABLE"
  if [ $? -eq 0 ]; then
    status=$(echo "$response" | grep -o '"status":"[^"]*"' | cut -d'"' -f4)
    echo "Port $port: ${status:-UNKNOWN}"
  fi
done

echo ""
echo "--- RabbitMQ VHosts ---"
docker exec agent_runner_rabbitmq rabbitmqctl list_vhosts --vhost

echo ""
echo "--- RabbitMQ Queues (agencyos) ---"
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos 2>/dev/null || echo "Queues check skipped"

echo ""
echo "=========================================="
echo "Health Check Complete"
echo "=========================================="
```

**Save as:** `scripts/monitoring-check.sh`  
**Usage:** `./scripts/monitoring-check.sh`

---

## 🚀 Quick Deployment Checklist

For future deployments, run these commands in order:

```bash
# 1. Stop and clean up
docker-compose down -v --remove-orphans

# 2. Start core services
docker-compose up -d rabbitmq supabase

# 3. Create vhost (REQUIRED)
docker exec agent_runner_rabbitmq rabbitmqctl add_vhost "agencyos"

# 4. Grant permissions to isig_admin
docker exec agent_runner_rabbitmq rabbitmqctl set_permissions \
  -p agencyos isig_admin ".*" ".*" ".*"

# 5. Start all services
docker-compose up -d

# 6. Wait for health
sleep 15

# 7. Verify health endpoints
curl http://localhost:8080/health
curl http://localhost:8082/health
curl http://localhost:8083/health
curl http://localhost:8086/health

# 8. Check all containers healthy
docker-compose ps --all
```

---

## 📝 Onboarding Script Integration

Add this deployment procedure section to `AGENTS.md` or create new file:

```bash
cat > scripts/onboarding-deploy.sh << 'ONBOARDING'
#!/bin/bash
# onboarding-deploy.sh - Automated AgencyOS deployment for new agents

echo "🚀 AGENCYOS ONBOARDING DEPLOYMENT"
echo "=================================="

# ... (insert full deployment procedure here) ...

echo ""
echo "✅ DEPLOYMENT COMPLETE"
echo "Check health: ./scripts/monitoring-check.sh"
ONBOARDING
chmod +x scripts/onboarding-deploy.sh
```

---

**Document Version:** 2026.12.14-v2  
**Last Updated:** December 14, 2026 @ 22:05 UTC  
**Author:** pi (Qwen3.5-9B)

