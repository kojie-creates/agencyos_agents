---
name: ADR-40
title:  Disaster Recovery Failover
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-040: DisasterRecoveryFailover
Status: Accepted

---

## Problem Statement

AgencyOS services — the StateService, MessageBusClient, Compliance engine, Trace consumer, and IntakeGatewayService — are exposed to failure paths that currently have no defined recovery plan:

- **Service outages:** When a service or the RabbitMQ message bus goes down, there is no agreed failover path. Services keep processing or stall with no documented route to restore operation, leaving the system dependent on ad hoc recovery.
- **Message bus migration debt:** `BlockingConnection` is deprecated and flagged as an open item in AGENTS.md, and services are being migrated to `AsyncIOConnection`. During and after migration, connection failures and broker outages can strand message routing, so message bus recovery needs a defined approach rather than improvised retry logic.
- **State service transactional failure:** The StateService transactional pattern (ADR-032 final) commits state only on success and rolls back on any exception. Failure during `begin_transaction()`/`commit_transaction()` paths — validation failure, evidence store failure, or database connection loss — leaves the system in a partially recovered state with no orchestrated recovery plan beyond the built-in rollback.
- **Recovery from failure:** Recovery actions are not systematized. Without a plan, outages are handled unevenly: no defined failover for services, no consistent recovery path for the message bus, and no repeatable procedure for restoring the StateService after a transaction failure.

Without this, the system cannot reliably recover from failure, and continuity of service becomes dependent on individual improvisation rather than a defined plan.

---

## Decision

Adopt a **disaster recovery plan with failover** for AgencyOS services, integrated with the existing transactional patterns rather than replacing them. The chosen approach combines:

1. **Service failover** — A defined failover path for services when an outage occurs, giving operators a predictable route to restore service operation rather than improvising.
2. **State service recovery patterns** — Recovery built on the StateService transactional pattern (ADR-032 final): `begin_transaction()`, `commit_transaction()` on success, and automatic `rollback()` on any exception. Recovery plans use these patterns to restore state cleanly after failure, consistent with the fail-closed design.
3. **Message bus recovery** — Recovery for the RabbitMQ message bus, aligned with the AsyncIOConnection migration documented in AGENTS.md (BlockingConnection deprecated; migration tracked, approved 2026-12-07). Recovery relies on the async connection pattern rather than deprecated blocking connections.
4. **Recovery testing** — Recovery paths are exercised through tests, so failover and recovery behavior is verified before an outage, not assumed to work during one.

The plan is designed to integrate with, not replace, the existing transactional and messaging mechanisms — the rollback patterns, AsyncIOConnection migration, and service modules remain the underlying mechanism; the recovery plan governs when, how, and by whom they are invoked during failure.

---

## Status

**Accepted.** This is an approved decision. No implementation is claimed at this point.

---

## Consequences

### Positive

- **Resilience:** A defined failover and recovery path lets services and the message bus be restored after an outage rather than left down, limiting the impact of failure.
- **Continuity:** State service recovery built on the existing transactional patterns (rollback, commit-on-success) preserves data integrity during recovery, consistent with fail-closed design.
- **Consistent response:** A predictable recovery procedure makes disaster response uniform rather than ad hoc, so recovery behavior is the same across incidents.
- **Verified recovery:** Recovery paths exercised through tests give evidence that failover works before an outage occurs, not after.

### Negative

- **Recovery complexity:** The plan adds a recovery layer on top of existing transactional and messaging mechanisms — failover paths, message bus recovery, and state service recovery must each be defined and maintained.
- **Testing overhead:** Recovery paths require dedicated tests, adding test surface and maintenance burden beyond the existing transactional test coverage.
- **Migration coupling:** Recovery depends on the AsyncIOConnection migration remaining complete; any incomplete migration leaves message bus recovery paths untested or inconsistent.

---

*Draft: 2026-12-13 | ADR-040 DisasterRecoveryFailover*