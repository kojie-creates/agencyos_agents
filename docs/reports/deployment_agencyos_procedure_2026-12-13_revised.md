# AGENCYOS DEPLOYMENT PROCEDURE (REVISED - v2.2)

**Date:** December 14, 2026
**Version:** 2.2 (Added Authorization Engine Configuration Step)
**Status:** Active

---

## Overview

This procedure deploys the AgencyOS system with proper initialization of:

- RabbitMQ virtual host `agencyos`
- Scoped users with proper permissions
- ADR-020 authorization engine configuration

---

## Prerequisites

- Docker Desktop running
- Git repository cloned to `C:/Users/felix/Desktop/workspace/agencyos_agents`
- `.env` file with required environment variables set

---

## Deployment Steps

### Step 1: Deploy RabbitMQ Message Broker

Create the virtual host `agencyos`:

```bash
docker exec agent_runner_rabbitmq rabbitmqctl add_vhost agencyos
```

Add admin user to the new vhost:

```bash
docker exec agent_runner_rabbitmq rabbitmqctl set_permissions -p agencyos isig_admin ".*" ".*" ".*"
```

### Step 2: Deploy Scoped Users

Create users for each agent and grant permissions to the `agencyos` vhost:

```bash
# Create users (run once, or use deployment script)
for user in pi.gemma hobo.omni bio.qwen-byte bio.qwen-bit; do
  docker exec agent_runner_rabbitmq rabbitmqctl add_user "$user" "secure_password_$RANDOM"
done

# Grant permissions to all scoped users
for user in pi.gemma hobo.omni bio.qwen-byte bio.qwen-bit isig_admin; do
  docker exec agent_runner_rabbitmq rabbitmqctl set_permissions -p agencyos "$user" ".*" ".*" ".*"
done
```

Verify setup:

```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_vhosts
docker exec agent_runner_rabbitmq rabbitmqctl list_permissions -p agencyos
```

### Step 3: Initialize Authorization Engine Configuration (NEW)

Create the authorization engine configuration file with human-involvement settings:

**File:** `.env.authorization_engine`

```bash
APPROVERS=security.oncall@agencyos.com,compliance.officer@agencyos.com
APPROVAL_RISK_THRESHOLD=3
RETENTION_AUTHORITY_DECISIONS_DAYS=2555
RETENTION_AUTHORITY_DECISIONS_ANONYMIZE=true
RETENTION_AUDIT_EVENTS_DAYS=365
RETENTION_AUDIT_EVENTS_ANONYMIZE=false
IDP_PROVIDER=supabase
JWT_LIFETIME_MINUTES=15
JWKS_ENDPOINT=https://auth.supabase.co/v1/credentials
```

### Step 4: Merge Authorization Configuration into .env (NEW)

Run the merge script to commit authorization configuration:

```bash
./scripts/merge-authorization-config.sh
```

This will:

1. Read settings from `.env.authorization_engine`
2. Append them to `.env` (creating backup first)
3. Remove the temporary file after successful merge

Verify merge completed:

```bash
grep "^APPROVERS=" .env
grep "^RETENTION_AUTHORITY_DECISIONS_DAYS=" .env
grep "^IDP_PROVIDER=" .env
```

### Step 5: Build All Services

```bash
docker-compose build --no-cache
```

### Step 6: Deploy Full Stack

```bash
docker-compose up -d
```

Wait for all services to become healthy (check with `docker-compose ps`).

---

## Post-Deployment Verification

### Check Service Status

```bash
docker-compose ps
```

Expected output - all services should show "Up":

| Service              | Port | Expected Status |
| -------------------- | ---- | --------------- |
| supabase             | 5432 | Up (healthy)    |
| intake_gateway       | 8080 | Up              |
| knowledge_linker     | 8084 | Up              |
| trace_consumer       | 8083 | Up              |
| runner_service       | 8082 | Up              |
| state_service_rpc    | 8086 | Up              |
| message_bus_client   | 8080 | Up (internal)   |
| authorization_engine | 8087 | Up              |
| prometheus           | 9090 | Up              |
| grafana              | 3000 | Up              |

### Verify Authorization Engine Configuration

```bash
docker logs agencyos_agents_v4_0_0-authorization_engine-1 --tail 25 | grep "Human-involvement configuration"
```

Expected output:

```
[AUTHORIZATION ENGINE] Human-involvement configuration:
  - Approvers: security.oncall@agencyos.com,compliance.officer@agencyos.com
  - Risk threshold: 3
  - Authority retention: 2555 days
  - Audit retention: 365 days
  - IdP Provider: supabase
  - JWT lifetime: 15 minutes

[AUTHORIZATION ENGINE] Configuration loaded successfully!
```

### Verify RabbitMQ Setup

```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_vhosts
docker exec agent_runner_rabbitmq rabbitmqctl list_users -p /
docker exec agent_runner_rabbitmq rabbitmqctl list_permissions -p agencyos
```

---

## Emergency Procedures

### If Authorization Engine Shows "Pending Review" Warning:

1. Check if `.env` contains authorization settings:

   ```bash
   grep "^APPROVERS=" .env
   grep "^IDP_PROVIDER=" .env
   ```

2. If empty or incomplete, re-run the merge script:

   ```bash
   ./scripts/merge-authorization-config.sh
   ```

3. Rebuild and restart authorization engine:
   ```bash
   docker-compose build authorization_engine
   docker-compose up -d authorization_engine
   ```

### If RabbitMQ Queue Operations Fail with "vhost agencyos not found":

1. Create vhost manually:

   ```bash
   docker exec agent_runner_rabbitmq rabbitmqctl add_vhost agencyos
   ```

2. Grant admin permissions:
   ```bash
   docker exec agent_runner_rabbitmq rabbitmqctl set_permissions -p agencyos isig_admin ".*" ".*" ".*"
   ```

---

## Configuration Review Schedule

### Quarterly (Every 90 Days):

Review and update authorization configuration in `docs/reports/ADR-020_Authorization_Configuration_Guide.md`:

```bash
# Check current configuration
docker logs agencyos_agents_v4_0_0-authorization_engine-1 | grep "Human-involvement"

# Review retention policies compliance (GDPR/CCPA/HIPAA)
# Update if regulations changed
```

### After Regulatory Changes:

Immediately review and update retention values when new regulations apply.

---

## Related Documentation

| Document                          | Location                                                    |
| --------------------------------- | ----------------------------------------------------------- |
| ADR-020 Roadmap                   | `docs/reports/ADR-020_Review_and_Implementation_Roadmap.md` |
| Authorization Configuration Guide | `docs/reports/ADR-020_Authorization_Configuration_Guide.md` |
| Merge Script                      | `scripts/merge-authorization-config.sh`                     |

---

## Next Steps After Deployment

1. **Run tests:** `./scripts/run_tests.sh`
2. **Monitor logs:** `docker-compose logs -f`
3. **Check RabbitMQ queues:** `docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos`
4. **Review health endpoints:** `curl http://localhost:8087/health`, etc.

---

**Deployment Engineer:** ********\_\_\_********
**Deployment Date:** ******\_\_\_\_******
**Configuration Review Due:** 90 days after deployment
