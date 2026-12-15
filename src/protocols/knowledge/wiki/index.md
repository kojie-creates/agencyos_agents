# AGENCYOS Knowledge Base Index

**Last Updated:** 2026-12-11  
**Status:** Active

---

## Deployment Status

- ✅ **[deployment_summary_report_1422-12-11-2026.md](../reports/deployment_summary_report_1422-12-11-2026.md)** - Current deployment summary (v4.0.0, 100% operational)
- ✅ **[deployment_topology_2026-12-11.md](../raw/deployment_topology_2026-12-11.md)** - On-prem topology documentation

---

## Handoffs

- ✅ **[deployment_handoff_2026-12-11.md](handoffs/deployment_handoff_2026-12-11.md)** - Operations team handoff packet

---

## Architecture & Governance

- [ADR-002: Decoupling Pattern](../adr/ADR-002.md)
- [ADR-009: StateService RPC Contract](../adr/ADR-009.md)
- [ADR-015: Fail-Closed Security](../adr/ADR-015.md)
- [ADR-016: Intake Pattern](../adr/ADR-016.md)

---

## Deployment Commands Quick Reference

```bash
# Health check all services
docker-compose ps --all

# View logs
docker-compose logs -f runner_service

# Restart service
docker-compose restart <service_name>

# Rebuild and start
docker-compose build && docker-compose up -d
```

---

## Next Steps (Health Check Implementation)

1. Implement HTTP health endpoints on blocking pattern services
2. Set up Prometheus metrics collection (port 9090)
3. Create Grafana dashboards for monitoring
4. Configure alerting rules for critical issues
5. Production harden credentials and enable TLS

---

**Note:** For deployment topology decisions, always reference raw/canonical sources over derived wiki pages.
