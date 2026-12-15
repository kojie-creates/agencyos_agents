# Deployment Guide: AgencyOS Agents Service

**Last Updated:** 2026-12-08  
**Status:** Alpha - Do Not Deploy to Production Yet  

---

## Table of Contents

1. [Quick Start](#quick-start)
2. [Prerequisites](#prerequisites)
3. [Environment Setup](#environment-setup)
4. [Security Hardening](#security-hardening)
5. [Build Fixes](#build-fixes)
6. [Configuration Alignment](#configuration-alignment)
7. [Testing](#testing)
8. [Deployment Commands](#deployment-commands)
9. [Post-Deployment Validation](#post-deployment-validation)
10. [Troubleshooting](#troubleshooting)

---

## Quick Start

```bash
# 1. Set testing credentials (ROTATE AFTER TESTING!)
export RABBITMQ_PASSWORD="testing123"

# 2. Build and start services
cd /path/to/agencyos_agents
docker-compose build
docker-compose up -d agent_runner_rabbitmq

# 3. Apply security patches
./scripts/deploy-scoped-users.sh agent_runner_rabbitmq

# 4. Enable tracing (optional)
./enable-tracing.sh

# 5. Run validation tests
./scripts/run-broker-tests.sh

# 6. Deploy services
docker-compose up -d --build agent_runner_agent agent_runner_intake \
  agent_runner_routing agent_runner_consumer
```

---

## Prerequisites

- Docker & Docker Compose installed
- RabbitMQ 3.x available (local or remote)
- Python 3.10+ with virtual environment
- `.env` file with all password keys populated

### Required Environment Variables

```bash
RABBITMQ_HOST=localhost
RABBITMQ_PORT=5672
RABBITMQ_DEFAULT_USER=isig_admin
RABBITMQ_DEFAULT_PASS=testing123  # ROTATE FOR PRODUCTION!
RABBITMQ_VHOST=/
PYTHONPATH=/src
```

---

## Environment Setup

### Step 1: Create .env File

```bash
# Copy template and populate
cp .env.example .env

# Edit with actual password values
nano .env
```

### Required Keys (All Must Be Populated)

```bash
AGENT_pi_gemma_PASSWORD=<value>
AGENT_hobo_omni_PASSWORD=<value>
AGENT_bio_qwen_bit_PASSWORD=<value>
AGENT_bio_qwen_byte_PASSWORD=<value>
```

### Step 2: Verify .env Permissions

```bash
chmod 600 .env
chmod 600 src/**/*.py
```

---

## Security Hardening

### 🔴 CRITICAL: Password Rotation

**DO NOT DEPLOY WITH DEFAULT PASSWORDS!**

After initial setup, rotate passwords immediately:

```bash
# Generate secure password
python3 -c "import secrets; print(secrets.token_hex(16))"

# Update .env and docker-compose.yml
nano .env
nano docker-compose.yml
```

### Scoped Users (ADR-017)

Deploy dedicated users for each service:

```bash
./scripts/deploy-scoped-users.sh agent_runner_rabbitmq
```

This creates:
- `pi.gemma` → Agent Runner Service
- `hobo.omni` → Intake Gate Service  
- `bio.qwen-bit` → Routing Service
- `bio.qwen-byte` → Consumer Service

Each user has limited permissions to their specific queues and exchanges.

---

## Build Fixes

### Fix 1: Shell Script Syntax

After password fixes, the shell script needs cleanup:

```bash
# Edit deploy-scoped-users.sh
sed -i 's/#!/bin\/bash/#!/bin\/bash\nset -euo pipefail/' scripts/deploy-scoped-users.sh
```

### Fix 2: Import Paths

Rename intake gate file for consistency:

```bash
mv src/services/intake_gate.py src/services/intake_gate_entry.py
# Update all import statements in the codebase
```

### Fix 3: Health Check Purge

Comment out destructive purge temporarily:

```python
# In topology_health_check.py:84
# channel.queue_delete(queue=queue_name)  # TEMPORARY - remove after implementing proper cleanup
```

---

## Configuration Alignment

### Vhost Standardization

Update all references to use consistent vhost:

```bash
# grep -r "/agencyos" --include="*.py" . | head
# Update to use "/" unless multi-tenancy is required
sed -i 's|/agencyos|/|g' docker-compose.yml src/**/*.py
```

### Routing Key Alignment

Ensure routing keys match across all configs:

```bash
# Expected format in all files:
agents.ingestion.test  # Not "ingest.*" or "test.*"

# Fix routing_config.py
sed -i 's|ingest\.|\agents.ingestion.|g' src/utils/routing_config.py
```

---

## Testing

### Import Validation

```bash
python3 -c "
import sys
sys.path.insert(0, '/src')
from src.services.message_bus_client_entry import AgentMessageBusClient
from src.consumers.topology_health_check import TopologyHealthChecker
print('✓ All imports working')
"
```

### Broker Connection Test

```bash
RABBITMQ_HOST=localhost RABBITMQ_PASSWORD=testing123 \
  python src/services/message_bus_client_entry.py
```

**Expected Output:**
```
[MESSAGE_BUS] Connected to RabbitMQ at localhost:5672 (vhost: /)
[MESSAGE_BUS] Published to agents.ingestion.test: correlation_id=...
```

### Shell Script Validation

```bash
bash -n scripts/deploy-scoped-users.sh && echo "✓ Syntax OK"
```

---

## Deployment Commands

### Full Deploy Sequence

```bash
#!/bin/bash
set -e

echo "=========================================="
echo "Deploying AgencyOS Agents Services"
echo "=========================================="

# 1. Stop and clean previous deployment
docker-compose down --remove-orphans

# 2. Rebuild RabbitMQ image with fixes
docker-compose build agent_runner_rabbitmq

# 3. Start RabbitMQ
docker-compose up -d agent_runner_rabbitmq

# Wait for broker to initialize
sleep 10

# 4. Deploy scoped users (security)
./scripts/deploy-scoped-users.sh agent_runner_rabbitmq

# 5. Enable tracing (optional but recommended)
./enable-tracing.sh

# 6. Run broker tests
./scripts/run-broker-tests.sh

# 7. Deploy application services
docker-compose up -d --build \
  agent_runner_agent \
  agent_runner_intake \
  agent_runner_routing \
  agent_runner_consumer

echo "=========================================="
echo "Deployment Complete!"
echo "=========================================="
```

---

## Post-Deployment Validation

### 1. Verify All Services Running

```bash
docker-compose ps
```

Expected output:
```
NAME                      STATUS
agent_runner_rabbitmq     Up
agent_runner_agent        Up
agent_runner_intake       Up
agent_runner_routing      Up
agent_runner_consumer     Up
```

### 2. Check RabbitMQ Queues

```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -v
```

Should show queues:
- `agents.ingestion.test`
- `routing.config.default`
- `consumer.task_queue`
- (any additional configured queues)

### 3. Monitor Logs for Errors

```bash
docker-compose logs -f agent_runner_agent | grep -i "error\|exception"
```

### 4. Test Message Flow

```bash
# Publish test message
RABBITMQ_HOST=localhost RABBITMQ_PASSWORD=testing123 \
  python src/services/message_bus_client_entry.py \
    --publish agents.test "{\"type\": \"test\", \"message\": \"Hello World\"}"
```

---

## Troubleshooting

### Import Errors

**Symptom:** `ModuleNotFoundError: No module named 'src.services.intake_gate_entry'`

**Fix:**
```bash
# Check file exists
ls src/services/intake_gate_entry.py

# If missing, create or rename
mv src/services/intake_gate.py src/services/intake_gate_entry.py
```

### Connection Refused

**Symptom:** `Connection refused (localhost:5672)`

**Fix:**
```bash
# Verify RabbitMQ is running
docker-compose ps | grep rabbitmq

# Check RabbitMQ logs
docker-compose logs agent_runner_rabbitmq | tail -50
```

### Permission Denied on Scripts

**Symptom:** `Permission denied when running ./scripts/...`

**Fix:**
```bash
chmod +x scripts/*.sh enable-*.sh
```

### Destructive Queue Purge

**Symptom:** Messages disappearing after health checks

**Workaround:** Comment out purge() in topology_health_check.py until proper cleanup implemented

---

## Known Issues (Post-Deployment)

1. **Blocking Connection Pattern:** Service uses synchronous pika calls instead of async pattern
   - Impact: Potential timeout under high load
   - Fix: Migrate to aio-pika or asyncio + pika in next sprint

2. **Destructive Queue Purge:** Health checks delete all queued messages
   - Impact: Data loss during maintenance windows
   - Fix: Implement selective message removal based on age/condition

3. **Plaintext Passwords:** Default password is simple "testing123"
   - Impact: Security risk if left in production too long
   - Fix: Rotate immediately after testing, implement credential rotation schedule

4. **Vhost Inconsistency:** Code and config use different vhosts in some places
   - Impact: Occasional connection failures
   - Fix: Standardize on "/" or "/agencyos" consistently

---

## Support & Contact

For issues or questions:
- Check logs: `docker-compose logs -f`
- Review architecture docs: `docs/architecture/`
- Security patches: `scripts/deploy-scoped-users.sh`

---

**END OF DEPLOYMENT GUIDE**
