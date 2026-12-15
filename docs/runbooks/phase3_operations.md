# Phase 3 Hardening Runbook
**Per ADR-018: Production Readiness & Operational Excellence**

## Overview

This runbook documents the hardening measures implemented for production readiness:

- ✅ Real liveness/readiness probes (not fake "health OK")
- ✅ Versioned migrations with rollback testing
- ✅ Structured logging + correlation IDs
- 🔄 Alerting configuration (TODO)

---

## Quick Start Guide

### 1. Verify Health Checks Are Working

```bash
# Check runner service health
curl http://localhost:8080/health

# Expected output:
# {"liveness": "true", "readiness": "true"}
```

### 2. Run Migrations

```bash
# Apply all pending migrations
python src/core/migrations.py apply

# Check current migration status
python src/core/migrations.py status

# Test rollback safety (non-destructive)
python src/core/migrations.py test-rollback

# Rollback if needed
python src/core/migrations.py rollback
```

### 3. Verify Logging Configuration

Check that logs include correlation IDs:

```bash
# In container logs
docker logs agent_runner_service --tail 20

# Expected format (JSON structured logging):
# {"timestamp": "...", "level": "INFO", "logger": "runner_service", ...}
```

---

## Health Check Deep Dive

### Liveness vs Readiness

| Probe Type | Purpose | Fails When | Used For |
|-----------|---------|------------|----------|
| **Liveness** | Service is alive and responsive | No dependency connections | Restart service |
| **Readiness** | Service can process requests | Database not ready, queue empty | Route traffic |

### Health Check Endpoints

- `agent_runner_service`: Checks RabbitMQ + Supabase connectivity
- `trace_consumer`: Checks RabbitMQ connectivity only
- `intake_gateway`: Checks RabbitMQ connectivity only  
- `knowledge_linker`: Checks database connectivity only
- `message_bus_client`: Checks RabbitMQ connectivity only

### Health Check Timeout Configuration

```yaml
# docker-compose.yml healthcheck settings:
interval: 30s    # Check every 30 seconds
timeout: 10s     # Give up after 10 seconds of no response
retries: 3       # Mark unhealthy after 3 consecutive failures
start_period: 20s  # Grace period during startup
```

---

## Migration Operations

### Understanding Migrations

Migrations are version-controlled and can be safely rolled back:

```
Migration v1: Create compliance rules table (csmm_rules)
Migration v2: Create governance event items
Migration v3: Create compliance violations logging
```

### Safe Migration Commands

**Apply All Pending:**
```bash
python src/core/migrations.py apply
```

**Check Status:**
```bash
python src/core/migrations.py status
# Output: [MIGRATION] Current migration version: 4
```

**Test Rollback Safety (Recommended Before Production):**
```bash
python src/core/migrations.py test-rollback
# This applies then immediately rolls back to verify safety
```

**Emergency Rollback:**
```bash
python src/core/migrations.py rollback
```

### Migration Table Schema

```sql
CREATE TABLE migrations (
    id UUID PRIMARY KEY,
    version INTEGER NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT NOT NULL,
    applied_at TIMESTAMP WITH TIME ZONE NOT NULL
);
```

---

## Logging Configuration

### Log Levels

Set via environment variable:

```bash
export LOG_LEVEL=INFO  # Production default
# Options: DEBUG, INFO, WARNING, ERROR, CRITICAL
```

### Correlation ID Propagation

Correlation IDs flow through the system:

1. **Ingress**: Extracted from HTTP headers (`x-correlation-id`) or message envelope
2. **Processing**: Added to all log entries automatically
3. **Egress**: Included in outgoing messages/HTTP responses

### Structured Log Format

```json
{
  "timestamp": "2026-12-11T02:04:40Z",
  "level": "INFO",
  "logger": "runner_service",
  "message": "Message processed successfully",
  "correlation_id": "550e8400-e29b-41d4-a716-446655440000",
  "module": "compliance_validator",
  "function": "validate_message",
  "line": 156,
  "span_info": {
    "operation": "process_message",
    "span_id": "abc123def456"
  }
}
```

### Log Rotation (TODO)

Implement log rotation in production:

```bash
# Example logrotate configuration
/var/log/agencyos/*.log {
    daily
    rotate 7
    compress
    delaycompress
    missingok
    notifempty
    create 0640 adm adm
}
```

---

## Alerting Configuration (TODO)

### Alert Rules to Implement

1. **Health Check Failures**: Alert if unhealthy for > 2 minutes
2. **Migration Failures**: Alert immediately on migration errors
3. **High Error Rate**: Alert if error rate > 1% in last 5 minutes
4. **Queue Depth**: Alert if validated queue depth > 1000 messages

### Alerting Channels (TODO)

- [ ] PagerDuty for critical incidents
- [ ] Slack for informational alerts
- [ ] Email digest for daily summaries

---

## Troubleshooting Guide

### Health Check Failing

**Symptom**: Liveness probe failing

**Steps:**
1. Check container logs: `docker logs agent_runner_service --tail 50`
2. Verify RabbitMQ is running: `docker ps | grep rabbitmq`
3. Test connectivity manually:
   ```bash
   docker exec -it agent_runner_service python src/services/runner_service/standalone_health_check.py
   ```

### Migration Failing

**Symptom**: Migration apply returns error

**Steps:**
1. Check database connection: `docker logs agent_runner_rabbitmq`
2. Verify Supabase credentials in `.env`
3. Check migration status: `python src/core/migrations.py status`

### High Log Volume

**Symptom**: Logs growing too fast

**Steps:**
1. Increase log level: `export LOG_LEVEL=WARNING`
2. Implement log rotation (see above)
3. Check for error patterns in logs

---

## Emergency Procedures

### Service Restart

```bash
# Restart single service
docker compose restart agent_runner_service

# Restart all services
docker compose up -d
```

### Database Reset (Last Resort)

```bash
# WARNING: Destroys all data!
docker volume rm agencyos_agents_v3_9_6_supabase_data
docker compose up -d
```

### Rollback to Previous Migration Version

```bash
# Rollback to version N-1
python src/core/migrations.py rollback
python src/core/migrations.py apply  # Reapply earlier migrations
```

---

## Monitoring Checklist

- [ ] All health checks returning healthy
- [ ] No migration failures in logs
- [ ] Correlation IDs present in all logs
- [ ] Error rate < 1%
- [ ] Queue depth stable (< 100 messages)
- [ ] No memory leaks detected

---

## Contact Information

**On-Call Rotation**: [Insert on-call schedule]
**Incident Response**: [Insert incident response procedure]
**Support Contacts**: [Insert support contacts]

---

*Last Updated: 2026-12-11T02:04:40Z*
*Document Owner: AgencyOS Operations Team*
