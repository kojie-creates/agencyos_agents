---
name: ADR-39
title:  Incident Response Revocation
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-039: IncidentResponseRevocation
Status: Accepted

---

## Problem Statement

AgencyOS needs a defined process for responding to compromised credentials and for revoking authorization tokens during an active incident. ADR-020 already provides the technical revocation capability: a `revoke_token()` method on the Single-Use Token Engine, exposed through the IntakeGatewayService revocation endpoint (`POST /v1/authorization/revoke`). Tokens that are revoked move to `TokenStatus.REVOKED`, and audit events can carry an `EMERGENCY_REVOKED` status.

What is missing is the surrounding process:

- **Compromised credentials:** When an actor is compromised, there is no agreed path to immediately deactivate their authorization tokens and contain further use. ADR-020's revocation endpoint exists, but no incident process governs when and how to invoke it.
- **Emergency revoke path:** There is no defined emergency workflow for rapid revocation under time pressure, nor a clear escalation route when a compromise is detected.
- **Incident escalation:** Detection of a compromised credential or token does not have a consistent escalation procedure, leaving response ad hoc and uneven.
- **Post-incident review:** Revocation events are not systematically captured for review, so lessons from past incidents are not fed back into future response.

Without this process, revocation remains an available tool (ADR-020) but not an orchestrated response, and the system cannot reliably contain compromised credentials or produce a consistent audit trail for revocation actions.

---

## Decision

Adopt an **incident response process** built around credential and token revocation, integrated with ADR-020's existing revocation capability. The chosen approach combines:

1. **Revocation endpoints** — Use ADR-020's revocation mechanism (`revoke_token()` via the IntakeGatewayService `POST /v1/authorization/revoke` endpoint) as the technical means to deactivate compromised tokens and credentials. This is the grounded revocation primitive already specified in ADR-020.
2. **Emergency revoke workflow** — A defined workflow for rapid revocation when an incident is detected, giving operators a predictable path to contain a compromised actor rather than improvising.
3. **Incident escalation** — A consistent escalation route for raising a detected compromise, so response is uniform across incidents.
4. **Post-incident review** — A review step that captures revocation events and lessons, feeding future response. Revocation actions are recorded in the audit trail (audit_events with an `EMERGENCY_REVOKED` status per ADR-020), providing the evidence base for review.

The process is designed to integrate with, not replace, ADR-020's revocation capability — the token engine and revocation endpoint remain the underlying mechanism; the incident process governs when, how, and by whom they are invoked.

---

## Status

**Accepted.** This is an approved decision. No implementation is claimed at this point.

---

## Consequences

### Positive

- **Containment:** A defined revocation and escalation path lets compromised credentials and tokens be deactivated promptly, limiting further use during an incident.
- **Audit trail:** Revocation actions are recorded (audit_events, `EMERGENCY_REVOKED` status per ADR-020), giving a consistent evidence base for what was revoked, when, and why.
- **Uniform response:** A predictable emergency workflow and escalation route make incident response consistent rather than ad hoc.
- **Learning loop:** Post-incident review captures revocation events, feeding lessons back into future response.

### Negative

- **Operational load:** The process adds overhead — operators must follow an escalation and review workflow, and revocation events must be captured and reviewed.
- **False-alarm risk:** Over-revocation or premature revocation during an ambiguous incident could disrupt legitimate operations, so the process needs careful governance to avoid acting on false alarms.
- **Governance burden:** Deciding when to revoke and who may invoke revocation adds a coordination layer on top of ADR-020's existing capability.

---

*Draft: 2026-12-13 | ADR-039 IncidentResponseRevocation*