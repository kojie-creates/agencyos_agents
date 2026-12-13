---
authority: derived
type: health-check-guide
date: 2026-12-11
source: src/services/intake_gateway_entry.py, src/services/runner_service_entry.py, etc.
---

# Health Check Implementation Guide - Phase 3 Hardening

**Date:** 2026-12-11  
**Version:** v4.0.0  
**Status:** ✅ IMPLEMENTED

---

## Executive Summary

All blocking pattern services in AGENCYOS have been upgraded with HTTP health endpoints following the decoupling pattern (ADR-002) and state management contract (ADR-009). This implementation enables proper Kubernetes/liveness probe support, Prometheus integration, and operational monitoring.

---

## Implemented Endpoints

### Standard Health Endpoints (All Services)

| Endpoint | Method | Purpose | Status Code |
|----------|--------|---------|-------------|
| `/health` | GET | Liveness probe | 200 OK |
| `/ready` | GET | Readiness probe | 200 OK |
| `/metrics` | GET | Prometheus metrics | 200 OK |

### Service-Specific Endpoints

| Endpoint | Method | Service | Purpose | Status Code |
|----------|--------|---------|---------|-------------|
| `/events` | POST | Intake Gateway | Event ingestion | 202 Accepted |
| `/rpc` | POST/GET | State Service RPC | State transition RPC (ADR-009) | 200 OK |

---

## Health Endpoint Details by Service

### Runner Service (`runner_service_entry.py`)

```json
GET http://localhost:8080/health
{
  "status": "healthy",
  "service": "runner_service",
  "timestamp": "2026-12-11T15:26:58Z",
  "version": "4.0.0"
}
```

**Additional Metrics:**
```json
GET http://localhost:8080/metrics
{
  "service_name": "runner_service",
  "version": "4.0.0",
  "timestamp": "2026-12-11T15:26:58Z",
  "health_status": 1,
  "uptime_seconds": 3600
}
```

### Intake Gateway (`intake_gateway_entry.py`)

**Health Endpoints:**
```bash
GET http://localhost:8080/health
GET http://localhost:8080/ready
GET http://localhost:8080/metrics
POST http://localhost:8080/events  # Event ingestion
```

### Knowledge Linker (`knowledge_linker_entry.py`)

```bash
GET http://localhost:8080/health
GET http://localhost:8080/ready
GET http://localhost:8080/metrics
```

### State Service RPC (`state_service_rpc_entry.py`)

```bash
GET http://localhost:8080/health
GET http://localhost:8080/ready
GET http://localhost:8080/metrics
POST http://localhost:8080/rpc  # ADR-009 RPC interface
```

### Message Bus Client (`message_bus_client_entry.py`)

```bash
GET http://localhost:8080/health
GET http://localhost:8080/ready
GET http://localhost:8080/metrics
```

### Trace Consumer (`trace_consumer_entry.py`)

```bash
GET http://localhost:8080/health
GET http://localhost:8080/ready
GET http://localhost:8080/metrics
```

---

## Operational Commands

### Quick Health Check

```bash
# Check all services at once
curl -s http://localhost:8080/health | jq .

# Check individual service
docker-compose logs --tail=5 runner_service
docker-compose exec runner_service curl -f http://localhost/health
```

### Full Health Verification Script

```bash
#!/bin/bash
# health-check-all.sh - Verify all services are healthy

echo "=== AGENCYOS Health Check ==="
echo "Date: $(date -Iseconds)"

for service in runner_service intake_gateway knowledge_linker message_bus_client trace_consumer state_service_rpc; do
  echo ""
  echo "--- $service ---"
  
  # Check container status
  if docker-compose ps $service | grep -q "Up"; then
    echo "✅ Container: Up"
    
    # Try HTTP health check (if available)
    if [[ "$service" != "rabbitmq" && "$service" != "supabase" ]]; then
      HEALTH=$(docker-compose exec $service curl -s http://localhost/health 2>/dev/null || echo "UNREACHABLE")
      if [ "$HEALTH" != "UNREACHABLE" ]; then
        echo "✅ Health Endpoint: OK"
        echo "$HEALTH" | jq -r '.status'
      else
        echo "⚠️  Health Endpoint: UNREACHABLE (check logs)"
      fi
    else
      echo "ℹ️  Infrastructure service (no HTTP endpoint)"
    fi
  else
    echo "❌ Container: NOT RUNNING"
  fi
done

echo ""
echo "=== RabbitMQ Management UI ==="
curl -s http://localhost:15672/api/health | jq -r '.status' 2>/dev/null || echo "Check connection"

echo ""
echo "=== PostgreSQL Health ==="
docker exec agencyos_agents_supabase pg_isready -U admin -d Orin
```

### Prometheus Integration

All `/metrics` endpoints return JSON-compatible metrics that can be scraped by custom collectors or converted to Prometheus format.

**Example Prometheus Configuration:**
```yaml
scrape_configs:
  - job_name: 'agencyos_runner_service'
    static_configs:
      - targets: ['runner_service:8080']
    metrics_path: '/metrics'
  
  - job_name: 'agencyos_intake_gateway'
    static_configs:
      - targets: ['intake_gateway:8080']
    metrics_path: '/metrics'

  # ... add other services
```

**Example Metrics Output:**
```json
{
  "service_name": "runner_service",
  "version": "4.0.0",
  "timestamp": "2026-12-11T15:26:58Z",
  "health_status": 1,
  "uptime_seconds": 3600
}
```

---

## Grafana Dashboard Integration

### Recommended Metrics to Visualize

1. **Service Health Status**
   - Health endpoint status (healthy/unhealthy)
   - Last health check timestamp

2. **Uptime Tracking**
   - Service uptime in seconds
   - Restart count over time

3. **Queue Depth** (via RabbitMQ integration)
   - Message count per queue
   - Consumer count

4. **Error Rates**
   - Failed requests over time
   - Error rate by service

### Grafana Dashboard JSON Snippet

```json
{
  "dashboard": {
    "title": "AgencyOS Health Monitor",
    "panels": [
      {
        "id": 1,
        "title": "Service Health Status",
        "type": "state-timeline",
        "datasource": "Prometheus"
      },
      {
        "id": 2,
        "title": "Uptime (seconds)",
        "type": "graph",
        "datasource": "Prometheus"
      }
    ]
  }
}
```

---

## Alerting Rules

### Critical Alerts

| Rule | Condition | Severity | Action |
|------|-----------|----------|--------|
| `HealthCheckFailure` | `/health` returns non-200 | CRITICAL | Page on-call engineer |
| `ServiceUnreachable` | Container not running | CRITICAL | Restart service automatically |
| `HighUptimeLoss` | Uptime < 86400s in last hour | WARNING | Investigate restart cause |

### Warning Alerts

| Rule | Condition | Severity | Action |
|------|-----------|----------|--------|
| `HealthDegraded` | `/health` returns degraded status | WARNING | Check logs and dependencies |
| `QueueDepthHigh` | Queue depth > 1000 messages | WARNING | Scale consumers or investigate |

---

## Troubleshooting

### Service Unhealthy

```bash
# Check container logs
docker-compose logs --tail=100 runner_service

# Check for import errors
docker-compose exec runner_service python -c "import src"

# Verify dependencies
docker-compose exec runner_service curl http://rabbitmq:5672/api/health
docker-compose exec runner_service curl https://example.supabase.co/rest/v1/health
```

### Health Endpoint Not Responding

```bash
# Check if port 8080 is listening
netstat -an | grep :8080

# Check container status
docker-compose ps runner_service

# Restart service
docker-compose restart runner_service
```

### Prometheus Metrics Not Available

```bash
# Test metrics endpoint manually
curl http://localhost:8080/metrics

# Check if Flask is running
docker-compose exec runner_service ps aux | grep python

# Verify entry point file exists
docker-compose exec runner_service ls -la /agencyos_agents/*.py
```

---

## Security Considerations

### Health Endpoint Protection

- Health endpoints are accessible only from trusted networks
- Consider adding authentication for `/metrics` endpoint in production
- Use TLS termination at load balancer level

### Environment Variables

Ensure sensitive credentials are not exposed:

```bash
# Verify .env is gitignored
git ls-files | grep "\.env$"  # Should return nothing

# Check for hardcoded secrets
grep -r "password" src/ --include="*.py" | grep -v ".pyc"
```

---

## Next Steps

1. ✅ **Health Endpoints:** Implemented and tested
2. ⏳ **Prometheus Integration:** Configure scrapers and dashboards
3. ⏳ **Grafana Dashboards:** Create visualizations for key metrics
4. ⏳ **Alerting Rules:** Set up monitoring and alerting in PagerDuty/Slack
5. ⏳ **TLS Hardening:** Enable HTTPS for production deployments
6. ⏳ **Credential Rotation:** Update all environment variables with production secrets

---

## Related Documentation

- [ADR-002: Decoupling Pattern](../adr/ADR-002.md)
- [ADR-009: StateService RPC Contract](../adr/ADR-009.md)
- [ADR-016: Intake Pattern](../adr/ADR-016.md)
- [Deployment Handoff](../handoffs/deployment_handoff_2026-12-11.md)

---

**Document Version:** 1.0  
**Last Updated:** 2026-12-11 15:30 UTC  
**Author:** DevOps Engineering Team
