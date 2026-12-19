---
name: ADR-38
title:  Observability Anomaly Detection
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-038: ObservabilityAnomalyDetection (Pillar 4 — Monitoring & Behavioral Analytics)
Status: Accepted

## Problem Statement

AgencyOS runs distributed agent services over a RabbitMQ topology with a centralized exchange and scoped credentials. The ADR registry lists ADR-038 as the missing pillar for "ObservabilityAnomalyDetection — behavioral analytics, rate-limiting, abuse/DoS-by-token-spam detection".

Today the system has the primitives but not the observability layer that ties them together:

1. **Trace consumer and intake gate are not built** per the open items in AGENTS.md. Without trace ingestion and intake gating, agent messages and transactions have no centralized audit stream to observe, so anomalous routing or message patterns cannot be detected. (Note: AGENTS.md's own "Open Items (Updated)" section records "Trace consumer built with async pattern" as completed in a later session — the two lists conflict, so the current state of these components is unresolved and should be re-checked against the Dec 7–10 summary before this ADR is approved.)
2. **No service health monitoring.** The health module (`src/services/health/`) exposes `/health`, `/ready`, `/liveness`, and a basic `/metrics` endpoint, but there is no defined monitoring service that consumes those signals, aggregates them, or alerts on degradation. The `/metrics` endpoint itself notes that full metrics support requires `prometheus-client`, which is not wired up.
3. **No anomaly detection in agent messages or transactions.** There is no mechanism for flagging unusual patterns in agent messaging (routing anomalies, unbound-key traffic, abnormal message rates) or in transaction behavior, so abuse and DoS-by-token-spam patterns go unnoticed until they cause damage.

Without this layer, the system cannot reliably detect degraded service health, anomalous agent behavior, or token-spam/abuse patterns, and audit visibility into those events is missing.

## Decision

Adopt an **observability layer with anomaly detection** as Pillar 4 of the governance stack. The layer monitors service health, traces, and message routing, and flags anomalous patterns for investigation. Specifically:

1. **Service health monitoring** — consume the health endpoints (`/health`, `/ready`, `/liveness`) and the `/metrics` endpoint across services, and aggregate them into a monitoring view so degraded services are visible rather than discovered by incident.
2. **Trace-based observation** — observe trace events (per the Trace Consumer design in ADR-018) to build a centralized stream of agent activity, and detect anomalies in trace patterns — missing required fields, invalid timestamps, dead-letter traffic, or abnormal trace rates.
3. **Message routing anomaly detection** — observe message routing through the centralized exchange (per the routing topology in ADR-016) to flag anomalous routing patterns, unbound-key traffic, and abnormal message rates per agent or queue.
4. **Behavioral analytics for abuse detection** — apply rate-limiting and abuse/DoS-by-token-spam detection, flagging patterns that suggest token spamming or abusive consumption, for investigation by the compliance and incident-response processes.

The layer is designed to observe and flag, not to enforce or auto-remediate: it complements the existing health module, trace consumer, and compliance validation rather than modifying them. Detection results feed the audit trail and the incident-response process defined in ADR-039.

## Status

**Accepted.** This is an approved decision. No implementation is claimed at this point.

Two caveats must be resolved before approval:

- The trace consumer and intake gate status is conflicting in AGENTS.md (one list says they are not built; the updated list says the trace consumer was built with an async pattern). This ADR's trace-based observation depends on that component, so the conflict should be settled first.
- The `/metrics` endpoint currently reports `metrics_available: false` and notes that full metrics support requires `prometheus-client`. The monitoring layer cannot claim full metrics coverage until that dependency is installed and wired.

## Consequences

### Positive

- **Early detection:** Anomalous routing, message-rate, and token-spam patterns are flagged before they cause damage, rather than after.
- **Service health visibility:** Degraded services are surfaced through aggregated health and metrics signals instead of being discovered during an incident.
- **Audit visibility:** Detection results are recorded in the audit trail, giving a consistent evidence base for what was observed, when, and why — and feeding ADR-039's incident response.
- **Closes the observability gap:** The system gains the monitoring pillar it currently lacks, alongside health monitoring, trace observation, and behavioral analytics.

### Negative

- **Added monitoring infrastructure:** The layer requires health/metrics aggregation, trace observation, routing observation, and behavioral analytics — infrastructure on top of the existing services rather than within them.
- **False-positive risk:** Anomaly detection on message rates and routing patterns will flag legitimate traffic as anomalous unless thresholds are tuned carefully, so detection accuracy needs governance to avoid acting on false alarms.
- **Depends on unresolved components:** Trace-based observation depends on the trace consumer and intake gate, whose current state is conflicting per AGENTS.md; the `/metrics` endpoint depends on `prometheus-client`, which is not yet wired.
- **Detection is not enforcement:** This layer flags for investigation, it does not auto-remediate, so detected anomalies still require human or process response.