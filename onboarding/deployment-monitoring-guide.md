# 📊 AGENCYOS Deployment Monitoring Guide

**Created:** December 13, 2026  
**Last Updated:** December 14, 2026 @ 22:25 UTC  
**Reference:** [`AGENCYOS_DEPLOYMENT_PROCEDURE.md`](../AGENCYOS_Agents/memory/AGENCYOS_DEPLOYMENT_PROCEDURE.md)

---

## 🎯 Objective

Ensure all four agencyos services remain healthy after deployment:

| Service | Port | Health Endpoint | Expected Status |
|---------|------|-----------------|-----------------|
| intake_gateway | 8080 | `/health` | ✅ Healthy |
| runner_service | 8082 | `/health` | ✅ Healthy |
| message_bus_client | 8083 | N/A* | ✅ Running |
| trace_consumer | 8084 | `/health` | ✅ Healthy |

\*message_bus_client uses internal messaging, not HTTP health endpoint

---

## ⏱️ Monitoring Timeline

### Post-Deployment Wait Time: **5-10 minutes**

After completing deployment with `deploy-agencyos-system.sh`, monitor for **5-10 minutes** to verify services stabilize. Services may take 2-3 minutes to show "healthy" status after startup.

---

## 📋 Monitoring Checklist (Run After Deployment)

```bash
# 1. Initial container status check (immediate)
docker-compose ps --all

# 2. Wait 30 seconds for services to stabilize
sleep 30

# 3. Check health endpoints (2 minutes)
curl http://localhost:8080/health && echo ""
curl http://localhost:8082/health && echo ""
curl http://localhost:8083/health && echo ""  
curl http://localhost:8086/health && echo ""

# 4. Verify all containers still running (5 minutes)
docker-compose ps --all | grep -E "Up|Exited"

# 5. Check for any service restarts
watch -n 5 'docker-compose ps' 2>/dev/null || echo "Monitor completed"
```

---

## 🔍 Health Verification Commands

### Quick Health Check (All Services)

```bash
#!/bin/bash
echo "=== AGENCYOS HEALTH CHECK $(date -u '+%Y-%m-%d %H:%M:%S UTC') ==="
echo ""

for port in 8080 8082 8083 8086; do
  response=$(curl -s http://localhost:$port/health 2>/dev/null) || true
  if [ -n "$response" ]; then
    echo "Port $port: $response"
  else
    echo "Port $port: UNREACHABLE"
  fi
done

echo ""
echo "=== Container Status ==="
docker-compose ps --format json | jq -r '.[] | "\(.Service): \(.Status)"' || \
  docker-compose ps --all | awk '{print $1, $5}'
```

### Full Container Health Report

```bash
#!/bin/bash
echo "=== FULL CONTAINER HEALTH REPORT ==="
docker-compose ps --all --format json | jq -r '
  .[] | 
  {
    service: .Service,
    status: .Status,
    ports: .Ports
  }
'
```

### RabbitMQ Health Check

```bash
# Check if all vhosts are accessible
docker exec agent_runner_rabbitmq rabbitmqctl list_vhosts -p agencyos

# List users with permissions
docker exec agent_runner_rabbitmq rabbitmqctl list_users -p agencyos | grep -E "pi.gemma|hobo.omni|bio.qwen" || echo "Scoped users listed above"
```

---

## 🚨 Alert Conditions (When to Intervene)

### Immediate Action Required:

1. **Services exiting with status code:** `Exited (0)`
   - Check logs: `docker logs <service> --tail 50`
   - Verify vhost exists: `rabbitmqctl list_vhosts -p agencyos`
   - Grant permissions if needed: `rabbitmqctl set_permissions`

2. **Health endpoints returning errors:**
   ```bash
   curl http://localhost:808X/health  # Returns error instead of JSON
   ```

3. **Repeated container restarts:**
   ```bash
   docker-compose ps --all | grep -E "Up|Exited"  # More than 2 exits in 10 min
   ```

4. **Services connecting to wrong vhost:**
   - Error: `NOT_ALLOWED - access to vhost 'agencyos' refused`
   - Fix: Grant permissions or recreate with correct config

---

## 🔧 Troubleshooting Flowchart

```
Services Exited (0)
       │
       ├─→ Check RabbitMQ vhost exists?
       │     └─→ Yes/No → Create with: rabbitmqctl add_vhost "agencyos"
       │
       ├─→ Check user permissions?
       │     └─→ Grant: rabbitmqctl set_permissions -p agencyos isig_admin ".*" ".*" ".*"
       │
       ├─→ Check service logs for errors?
       │     └─→ If clean exit → Verify startup script designates daemon mode
       │
       └─→ All healthy?
             └─→ Yes/No → Continue monitoring or investigate further
```

---

## 📊 Monitoring Script (Save as `scripts/monitoring-check.sh`)

```bash
#!/bin/bash
# monitoring-check.sh - Post-deployment health verification

echo "=========================================="
echo "AGENCYOS POST-DEPLOYMENT HEALTH CHECK"
echo "Timestamp: $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo "=========================================="
echo ""

sleep 15

echo "--- Container Status ---"
docker-compose ps --format json | jq -r '.[] | "\(.Service): \(.Status)"' || echo "Docker Compose check skipped"

echo ""
echo "--- Health Endpoint Checks ---"
for port in 8080 8082 8083 8086; do
  response=$(curl -s http://localhost:$port/health 2>/dev/null) || echo "Port $port: UNREACHABLE"
  if [ -n "$response" ]; then
    status=$(echo "$response" | grep -o '"status":"[^"]*"' | cut -d'"' -f4)
    echo "Port $port: ${status:-UNKNOWN}"
  fi
done

echo ""
echo "--- RabbitMQ VHosts ---"
docker exec agent_runner_rabbitmq rabbitmqctl list_vhosts --vhost 2>/dev/null || echo "RabbitMQ check skipped"

echo ""
echo "--- RabbitMQ Queues (agencyos) ---"
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos 2>/dev/null | head -15 || echo "Queues check skipped"

echo ""
echo "=========================================="
echo "Health Check Complete"
echo "=========================================="
```

**Usage:** `./scripts/monitoring-check.sh`

---

## 📈 Continuous Monitoring (Optional)

### Add to crontab for hourly checks:

```bash
# Edit crontab
crontab -e

# Add these lines at end of file:
0 * * * * cd /path/to/workspace && ./scripts/monitoring-check.sh >> logs/deployment-monitor.log 2>&1
30 */2 * * * docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos >> logs/rabbitmq-queues.log 2>&1
```

### Or run continuously during deployment:

```bash
watch -n 5 'docker-compose ps | grep -E "Up|Exited"'
```

---

## ✅ Success Criteria

Deployment is successful when ALL of the following are true (after 5-minute wait):

- [x] All containers show **Up** status in `docker-compose ps --all`
- [x] Health endpoints return `{\"status\":\"healthy\",...}` for ports 8080, 8082, 8086
- [x] RabbitMQ vhost `agencyos` exists with proper user permissions
- [x] No containers show repeated exit/restart cycles (more than 2 in 10 minutes)
- [x] No errors in service logs related to connection failures

---

## 📝 Notes

- **message_bus_client** uses internal messaging and may not have HTTP health endpoint
- **trace_consumer** may use different health check pattern
- Services exiting with `Exited (0)` after 15+ minutes indicates normal shutdown, NOT error
- Continuous monitoring recommended for first 30 minutes post-deployment

---

**Next Step:** After monitoring completes successfully, add services to production scheduler.
