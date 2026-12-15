# 🚀 AGENCYOS Deployment Procedure

**Last Updated:** December 9, 2026
**Author:** @sentinel-vanguard (Primary Operator)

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

---

### Step 2: Deploy Scoped Users

```bash
./scripts/deploy-scoped-users.sh agent_runner_rabbitmq
```

**Why?** The system must use scoped users (not `isig_admin`) for security:

- `pi.gemma` - Gemma model services
- `hobo.omni` - Omni model services
- `bio.qwen-bit` - Qwen-bit model services
- `bio.qwen-byte` - Qwen-byte model services

---

### Step 3: Run Topology Setup

```bash
docker exec agent_topo_setup python /src/setup_rabbitmq.py topology_setup
```

**Why?** Creates all required queues, exchanges, and bindings:

- Exchange: `agencyos_exchange`
- Queues: `intake_events`, `compliance_events`, `agents_direct_queue`, `agents_atlas_ttl_queue`, `traces_dlq`
- Bindings with routing keys for message delivery

---

### Step 4: Restart Services (with Monitoring)

```bash
# Clean restart with volume persistence preserved
docker-compose down -v --remove-orphans
docker-compose up -d rabbitmq supabase
```

**Why?** Ensures all services start fresh with new credentials and topology.

### Step 5: Grant vhost Permissions (CRITICAL)

```bash
# Create the agencyos vhost
docker exec agent_runner_rabbitmq rabbitmqctl add_vhost "agencyos"

# Grant permissions to admin user (isig_admin) on agencyos vhost
docker exec agent_runner_rabbitmq rabbitmqctl set_permissions \
  -p agencyos isig_admin ".*" ".*" ".*"
```

**Why?** Services connect using `isig_admin` by default. Without permissions, they'll fail with:
- `NOT_ALLOWED - access to vhost 'agencyos' refused for user 'isig_admin'`

### Step 6: Start Application Services

```bash
docker-compose up -d
```

**Wait:** Allow 2-3 minutes for services to become healthy.

**Why?** Ensures all services start fresh with new credentials, vhost exists, and permissions are set.

---

## 🤖 Automated Deployment Script

For complete automated deployment, use the new script:

```bash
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

### Health Check Script (Automated)

```bash
./scripts/monitoring-check.sh
```

**Output:** Shows container status, health endpoint results, RabbitMQ vhosts, and queues.

### Manual Health Endpoint Checks

Run these commands to verify all services are healthy:

```bash
curl http://localhost:8080/health    # intake_gateway
curl http://localhost:8082/health    # runner_service
curl http://localhost:8083/health    # trace_consumer  
curl http://localhost:8086/health    # state_service_rpc
```

**Expected Response:** `{"service":"xxx","status":"healthy",...}` for each service.

### Check Container Status (with Health Status)

```bash
docker-compose ps --all
```

Look for all services showing **Up** status. Services may take 2-3 minutes after deployment to show healthy.

**Warning:** If containers show "Exited (0)", check logs:
```bash
docker logs <service_name> --tail=50
```

Common causes:
1. Vhost doesn't exist - create with `rabbitmqctl add_vhost "agencyos"`
2. User lacks permissions - grant with `rabbitmqctl set_permissions` on agencyos vhost

### Check RabbitMQ Queues

```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_queues name messages consumers tagged -p agencyos
```

### Verify Topology

```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_exchanges -p agencyos
docker exec agent_runner_rabbitmq rabbitmqctl list_bindings -p agencyos
```

**Expected:** Multiple exchanges and queues including `intake_events`, `compliance_events`, `agents_direct_queue`, etc.

### Check Container Status

```bash
docker-compose ps
```

Expected output:

```
agent_message_bus_client       Up
agent_rabbitmq                 Up
agent_runner_service           Up
agent_supabase                 Up
agent_trace_consumer           Up
```

### Check RabbitMQ Queues

```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_queues name messages consumers tagged -p agencyos
```

### Verify Topology

```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_exchanges -p agencyos
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos
```

---

## 🔍 Troubleshooting

### "NOT_ALLOWED - vhost agencyos not found"

**Solution:** Create the vhost first (Step 5) before starting application services:
```bash
docker exec agent_runner_rabbitmq rabbitmqctl add_vhost "agencyos"
docker-compose restart
```

### "NOT_ALLOWED - access to vhost 'agencyos' refused for user 'isig_admin'"

**Solution:** Grant permissions to admin user on agencyos vhost:
```bash
docker exec agent_runner_rabbitmq rabbitmqctl set_permissions \
  -p agencyos isig_admin ".*" ".*" ".*"
```

### "Exited (0)" status on services

**Solution:** All 6 deployment steps must be completed:
1. Create vhost `agencyos`
2. Deploy scoped users OR set permissions for `isig_admin`
3. Restart containers
4. Wait 2-3 minutes for health check
5. Verify endpoints respond with `{"status":"healthy"}`

### Services connecting to wrong vhost

**Solution:** Verify `.env` file has `RABBITMQ_VHOST=agencyos` set correctly.

---

## 📊 Monitoring and Health Checks

### Automated Health Check Script

```bash
./scripts/monitoring-check.sh
```

This script performs:
- Container status check
- Health endpoint verification (ports 8080, 8082, 8083, 8086)
- RabbitMQ vhost verification
- Queue listing for agencyos vhost

### Manual Health Monitoring

After deployment or restart:

```bash
# Wait 15 seconds for services to initialize
sleep 15

# Check all containers
docker-compose ps --all

# Verify health endpoints
curl http://localhost:8080/health
curl http://localhost:8082/health
curl http://localhost:8083/health
curl http://localhost:8086/health
```

### Continuous Monitoring Recommendation

Add to crontab for hourly checks:
```bash
crontab -l | { echo; echo '0 * * * * cd /path/to/workspace && ./scripts/monitoring-check.sh >> logs/deployment-monitor.log 2>&1; }'
```

Or run manually after each deployment/change:

---

## 📋 Pre-flight Checklist

Before deploying, verify:

- [ ] Docker containers are stopped or in healthy state (`docker-compose ps`)
- [ ] `.env` file has all scoped user passwords populated (or use `isig_admin` with password from env var)
- [ ] Clean workspace recommended for fresh deployments
- [ ] `deploy-agencyos-system.sh` is executable (`chmod +x scripts/deploy-agencyos-system.sh`)

---

## 📝 Post-Deployment Validation

Run these commands to confirm successful deployment:

```bash
# 1. Check all containers healthy
docker-compose ps

# 2. View latest logs
docker-compose logs --tail=50

# 3. Verify scoped users exist
docker exec agent_runner_rabbitmq rabbitmqctl list_users -p agencyos | grep AGENT_

# 4. Run health check script
./scripts/health-check.sh

# 5. Run tests
./scripts/run_tests.sh
```

---

## 🚨 Rollback Procedure

If deployment fails, revert to original state:

```bash
# Restore original docker-compose.yml
cp docker-compose.yml.backup.20261208 docker-compose.yml

# Restore original .env (if needed)
git checkout .env  # or use backup file

# Restart services
docker-compose down -v --remove-orphans
docker-compose up -d
```

---

## 🔐 Security Notes

- **Never commit `.env`** - Contains sensitive credentials
- **Rotate `isig_admin` credentials** - Use scoped users in production
- **Monitor audit logs** - Check `traces_dlq` for failed auth attempts
- **Regular backups** - Maintain backup of docker-compose.yml and .env

---

## 📚 Related Documentation

- [`CREDENTIAL_ROTATION_README.md`](../CREDENTIAL_ROTATION_README.md) - Credential management guide
- [`CREDENTIAL_ROTATION_LOG.md`](../CREDENTIAL_ROTATION_LOG.md) - Full audit trail
- [`ROTATION_COMPLETE.md`](../ROTATION_COMPLETE.md) - Completion checklist
- [`AGENTS.md`](../AGENTS.md) - Agent onboarding and rules

---

**Generated as part of AGENCYOS operational protocol update**
