# ADR-016: Independent Reviews Consolidated - NO-GO for Production

**Status:** Active | **Created:** 2026-12-10 | **Last Updated:** 2026-12-10 13:58 UTC  
**Decision:** System is NOT production-ready; stabilization sprint required  
**Authors:** @sentinel-vanguard (Primary Operator) | Reviewers: GPT-6LUNA, Claude Sonnet 5.5

---

## Context

Two independent model-based audits were performed on **2026-12-10 12:50 PM**:

| Model | File Path | Verdict |
|-------|-----------|---------|
| GPT-6LUNA | `docs/reports/GPT6LUNA_INDEPENDENT_REVIEW_12102026_1250PM.md` | NO-GO |
| Claude Sonnet 5.5 | `docs/reports/CLAUDE_SONNET5pt5_INDEPENDENT_REVIEW_12102026_1250PM.md` | NO-GO |

Both reviews agree: **The system does not support its "production-ready" claims.**

---

## Decision

### Verdict: **NO-GO for Production Deployment** ✅

**Rationale:** While the repository contains meaningful foundations (ADR governance, domain modules, tests), the evidence does not support production deployment due to:

1. **Executable Code Failures** — Python syntax errors, test collection failures
2. **Unsafe Deployment Defaults** — Credentials in `docker-compose.yml` defaults
3. **Missing Transactional Guarantees** — No proven ACID boundary for validation→evidence→state→audit
4. **Fake Health Checks** — Services report success without verifying dependencies
5. **Working Tree Drift** — 2,917 modified paths; untracked service modules differ from commit baseline

---

## Key Findings (Consolidated)

### 🔴 Critical Blockers (Agreed by Both Reviews)

| Finding | Evidence | Risk Level |
|---------|----------|------------|
| **Syntax/Compilation Errors** | `message_bus_client_entry.py` — `await` outside async; `responder_template.py` — malformed placeholder | P1 |
| **Credential Exposure** | `docker-compose.yml` defaults contain literal passwords; root reports also expose secrets | 🔴 Critical |
| **No Transactional Atomicity** | StateService initializes validator as `None`; EvidenceStore uses `log_violation()` not ledger write | 🔴 Critical |
| **Fake Health Checks** | Runner, trace-consumer, intake-gateway healthchecks just print "health OK" | 🟠 High |
| **Topology Drift** | Queue/routing-key naming differs across `setup_rabbitmq.py`, `routing_config.py`, and services | 🟠 High |
| **Vhost Inconsistency** | `.env` uses `agencyos`; `docker-compose.yml` uses `agencyos` | 🟠 High |

### 🟠 High Priority Issues

- Missing CI/CD pipeline or automated release gates
- Untracked service modules as untracked files (not in git baseline)
- Stale documentation (`README.md`, onboarding summary, deployment reports conflict)
- No root CI workflow; dependency declarations unpinned

---

## Recommended Path to Production (Agreed by Both)

### Phase 0 — Freeze and Baseline

1. ✅ **Decide intended working-tree changes** → Identify release commit
2. ✅ **Clean checkout** → Confirm all required service files tracked
3. ✅ **Reconcile docs** → One source of truth; mark old reports as historical
4. 🔴 **Credential rotation** — Revoke exposed creds; remove defaults from compose

### Phase 1 — Restore Build/Test Gates

1. Fix Python syntax/async errors and malformed tests
2. Align test imports with actual service module paths
3. Make integration tests skip/fail gracefully when broker unavailable
4. Add CI for compile/import checks, lint/type checks, unit tests
5. Pin dependencies; verify Docker build from clean checkout

### Phase 2 — Prove Core Transaction Path

1. Define one canonical envelope/payload schema + versioning policy
2. Require validator/evidence store at construction (fail closed)
3. Implement durable evidence storage + real transaction/outbox boundary
4. Define idempotency, retry/backoff, poison-message handling, DLQ routing
5. Confirm trace consumer persists before ack

### Phase 3 — Harden Deployment & Operations

1. Separate dev/staging/prod config; fail startup if required secrets missing
2. Restrict broker/database/management ports; least-privilege service accounts
3. Replace "always-green" checks with real liveness/readiness probes
4. Versioned migrations; test restore and rollback in staging
5. Structured logs, correlation IDs, queue depth/metrics, alerts, runbook

---

## Current Status Summary (as of 2026-12-10 13:58 UTC)

- ✅ **Two independent reviews agree:** NO-GO for production
- ✅ **Critical blockers identified:** Code failures, credential exposure, missing transactional guarantees
- 🔴 **Immediate action required:** Credential rotation, syntax fixes, health check implementation
- 🟠 **Long-term:** CI/CD pipeline, versioned migrations, structured observability

---

## References

- `docs/reports/GPT6LUNA_INDEPENDENT_REVIEW_12102026_1250PM.md` — Full GPT-6LUNA audit
- `docs/reports/CLAUDE_SONNET5pt5_INDEPENDENT_REVIEW_12102026_1250PM.md` — Full Claude audit  
- `AGENTS.md` — Core operational rules
- `using_skills.md` — Agent Skills lifecycle sequence

---

**Next Action:** Stabilization sprint focused on clean release baseline, secure configuration, and proven transaction/message path. **Do not ship to production until Phase 0–3 are complete.**

