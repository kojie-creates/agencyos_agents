# Remediation Checklist: Pre-Production Fixes Required

**Date:** 2026-12-08  
**Status:** All items require implementation before deployment  

---

## 🔴 Critical Blockers (Must Fix First)

### [ ] 1. Remove Password Literals

**Files requiring password rotation:**

```
[ ] docker-compose.yml:18-19 (isig_admin password)
[ ] MessageBusClient.py:67 
[ ] message_bus_client_entry.py:38-42
[ ] runner_service.py:main() - hardcoded default
[ ] setup_rabbitmq.py - if any credentials logged
[ ] ADR-017.md - documented password hashes
```

**Action:** Generate new passwords for each user, update all files, commit `.env` only.

---

### [ ] 2. Fix Import Errors

**Standardize pika imports across all files:**

```python
# Replace these problematic patterns:
from pika.adapters.asyncio_connection import AsyncIOConnection  # May not exist
from pika.adapters.asyncio.connection import AsyncIOConnection  # Fallback only

# With this pattern (test which works with your pika version):
try:
    from pika.adapters.asyncio.connection import AsyncIOChannel
except ImportError:
    from pika.channel import Channel as AsyncIOChannel
```

**Files to fix:**
- [ ] MessageBusClient.py
- [ ] intake_gate.py  
- [ ] message_bus_client_entry.py
- [ ] trace_consumer.py
- [ ] Any other file using AsyncIOConnection

---

### [ ] 3. Fix runner_service Connection Pattern

**Current code (line 347):**
```python
connection = pika.BlockingConnection(params)
channel = connection.channel()
```

**Fix option A (async pattern - recommended):**
```python
# Replace BlockingConnection with async pattern
from pika.adapters.asyncio.connection import AsyncIOConnection

self.connection = None  # Store as instance variable

async def connect(self):
    params = pika.ConnectionParameters(...)
    self.connection = AsyncIOConnection(params)
    await self.connection.connect()
```

**Fix option B (document as offline mode only):**
Add `# LEGACY: Blocking connection for offline testing only` comment and deprecation plan.

---

### [ ] 4. Remove Purge from Health Check

**Current code (topology_health_check.py:84):**
```python
result = channel.queue_purge(queue=queue_name)  # DESTROYS ALL MESSAGES!
```

**Fix:**
```python
# Replace with non-destructive inspection
async def check_queue_depth(self, queue_name):
    try:
        connection, channel = await self.connect()
        # Get queue info without purging
        method_frame, header_frame, body = channel.queue_declare(
            queue=queue_name, passive=True  # passive=True checks if exists without creating
        )
        return {"status": "ok", "messages_available": True}
    except Exception as e:
        return {"status": "error", "message": str(e)}
```

---

### [ ] 5. Fix Shell Script Syntax Error

**File:** `scripts/deploy-scoped-users.sh:218`

**Current (broken):**
```bash
log_info "✓ $username password found in .env ($password truncated for security)"
```

**Fix:**
```bash
# Remove nested variable expansion that causes parsing issues
log_info "✓ Password found for $username in .env configuration"
```

Or better - use separate variables:
```bash
log_message="Password found for user: $username"
log_info "$log_message"
```

---

## 🟠 High Priority (Fix Before Deployment)

### [ ] 6. Align Routing Configuration

**Ensure setup_rabbitmq.py bindings match client expectations:**

| Queue Name | Expected Binding Key | Current Setup Status |
|------------|---------------------|---------------------|
| intake_gateway.default | `intake_gateway.default` | ✅ Matches |
| compliance_events | `compliance.audits` | ⚠️ Mismatch (setup uses different key) |

**Fix setup_rabbitmq.py binding_configs to match routing_config.py:**

```python
BINDING_CONFIGS = {
    "compliance_events": {
        "routing_key": "compliance.audits",  # Must match what clients publish
        ...
    },
    ...
}
```

---

### [ ] 7. Standardize Vhost Usage

**Choose one vhost and update all references:**

| Location | Current Value | Decision Required |
|----------|---------------|-------------------|
| ADR-017.md | `agencyos` | 📝 Update documentation to match runtime config |
| setup_rabbitmq.py:38 | `/` | ✅ Keep as default for production |
| docker-compose.yml:29 | `/` (env var) | ✅ Good, use env var consistently |
| MessageBusClient.py:54 | `/` (env default) | ✅ Good, matches docker-compose |

**Recommendation:** Use `/` for all services to avoid permission issues.

---

### [ ] 8. Add Missing DLQ Declarations

**Update setup_rabbitmq.py to declare DLQs:**

```python
def declare_queues(channel):
    # Add these queues:
    QUEUE_CONFIGS = {
        ...
        "compliance_events_dlq": {
            "description": "Dead-letter queue for compliance events",
            "durable": True,
        },
        "intake_gateway_default_dlq": {
            "description": "Dead-letter queue for intake gateway messages",
            "durable": True,
        },
        ...
    }
```

---

### [ ] 9. Document TTL Policy

**Current:** Trace events have 1-hour TTL (3600000ms) but this isn't documented

**Action:** Add to ADR-016 or create new document explaining:
- Trace events use 1-hour TTL for audit retention
- 90-day compliance TTL is handled at database level (Supabase)
- DLQ messages are processed within TTL window

---

## 🟡 Medium Priority (Before Production)

### [ ] 10. Complete ADR-017 Scoped User Migration

**Add environment variables to docker-compose.yml:**

```yaml
environment:
  RABBITMQ_USER: ${RABBITMQ_USER}
  RABBITMQ_PASSWORD: ${RABBITMQ_PASSWORD}  # Legacy fallback
  
  # NEW: Service-specific scoped users
  AGENT_pi_gemma_PASSWORD: ${AGENT_pi_gemma_PASSWORD}
  AGENT_hobo_omni_PASSWORD: ${AGENT_hobo_omni_PASSWORD}
  AGENT_bio_qwen_bit_PASSWORD: ${AGENT_bio_qwen_bit_PASSWORD}
  AGENT_bio_qwen_byte_PASSWORD: ${AGENT_bio_qwen_byte_PASSWORD}
```

**Update each service to use scoped user:**
- [ ] AgentRunnerService → pi.gemma
- [ ] KnowledgeLinker → bio.qwen-bit or bio.qwen-byte
- [ ] IntakeGate → pi.gemma (or dedicated intake user)

---

### [ ] 11. Implement Transactional ACK Handling

**Current pattern in runner_service.py:**
```python
# Line ~480: ACKs before processing completes!
basic_ack(delivery_tag=tag, multiple=False)
```

**Fix - process then acknowledge:**
```python
try:
    # Process message fully
    result = await self._process_message(message)
    
    if result.get("status") == "success":
        channel.basic_ack(delivery_tag=tag, multiple=False)
    else:
        # NACK or move to DLQ
        channel.basic_nack(delivery_tag=tag, requeue=False)
except Exception as e:
    channel.basic_nack(delivery_tag=tag, requeue=False)
```

---

### [ ] 12. Add Proper ACK/NACK Error Handling

**In trace_consumer.py:**

**Current (line ~140):**
```python
async def callback(ch, method, properties, body):
    try:
        envelope = json.loads(body.decode("utf-8"))
        if not self._verify_message_identity(envelope):
            raise ValueError("Invalid message identity")  # Triggers NACK
        ...
        ch.basic_ack(delivery_tag=method.delivery_tag)  # ACKs immediately
    except Exception as e:
        await ch.basic_nack(...)  # Only called on exception
```

**Fix:** Move ACK after successful processing completes:
```python
async def callback(ch, method, properties, body):
    try:
        envelope = json.loads(body.decode("utf-8"))
        
        if not self._verify_message_identity(envelope):
            await ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
            return
            
        # Process trace event
        result = await self._process_trace_event(envelope, properties)
        
        # Only ACK after successful processing
        ch.basic_ack(delivery_tag=method.delivery_tag)
    except Exception as e:
        await ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
```

---

## ✅ Post-Fix Validation Steps

### Code Level Tests

```bash
# 1. Verify no import errors
python -c "from src.services.MessageBusClient import MessageBusClient"

# 2. Check shell script syntax
bash -n scripts/deploy-scoped-users.sh

# 3. Test routing config loads
python -c "from src.services.routing_config import routing_config; print(routing_config.get_all_configurations())"
```

### Integration Tests (with RabbitMQ running)

```bash
# 4. Deploy topology setup
docker run --rm \
  -v $(pwd)/src:/src:ro \
  -e RABBITMQ_USER=${RABBITMQ_USER} \
  -e RABBITMQ_PASSWORD=${RABBITMQ_PASSWORD} \
  python src/setup_rabbitmq.py

# 5. Publish test message and verify routing
docker run --rm \
  -v $(pwd)/src:/src:ro \
  -e RABBITMQ_USER=${RABBITMQ_USER} \
  python src/services/runner_service_entry.py &

# 6. Run health check (should not purge messages)
docker run --rm \
  -v $(pwd)/src:/src:ro \
  python src/services/agent_messaging/topology_health_check.py
```

---

## 📋 Sign-Off Checklist

- [ ] All import errors resolved
- [ ] No plaintext passwords in source code
- [ ] Blocking connections removed or documented as legacy
- [ ] Health check verified non-destructive
- [ ] Shell script passes syntax check
- [ ] Routing keys aligned between setup and clients
- [ ] Single vhost used consistently
- [ ] DLQs declared for all queues that need them
- [ ] TTL policy documented
- [ ] Live broker test: message publish→consume→ACK works correctly
- [ ] Scoped user migration tested (optional, but recommended)

---

## 📊 Estimated Effort Summary

| Task | Estimated Time | Dependency |
|------|---------------|------------|
| Rotate credentials & remove literals | 30 min | None |
| Fix import errors across all files | 1-2 hours | Can be done parallel |
| Fix runner_service async pattern | 1-2 hours | Needs code refactor |
| Replace purge with non-destructive check | 30 min | Simple swap |
| Fix shell script syntax error | 5 min | Trivial fix |
| Align routing configuration | 1 hour | Review both configs |
| Standardize vhost usage | 30 min | Documentation update |
| Add DLQ declarations | 30 min | Setup file edit |
| Document TTL policy | 30 min | ADR documentation |
| Scoped user migration (optional) | 2-4 hours | High effort, medium priority |
| **Total** | **6-11 hours** | - |

---

*This checklist should be completed before any production deployment. All items are critical for message integrity, security, or architectural compliance.*
