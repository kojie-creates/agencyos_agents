---
name: ADR-33
title:  Service Identity And Auth
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-033: ServiceIdentityAndAuth (Identity Federation — Pillar 2)

Status: Accepted

Date: 2026-12-13

Scope: Pillar 2 — authentication boundary proving caller identity before token creation

---

## Problem Statement

AgencyOS services currently share a single privileged credential (`isig_admin`) rather than dedicated scoped users (per the open item in AGENTS.md: "Services still use `isig_admin` instead of scoped users"). This creates three gaps that must be closed before authorization can be trusted:

1. **Agent identity is not bound to a service.** Each service (AgentRunnerService, KnowledgeLinker, ComplianceValidator, IntakeGate, TraceConsumer) needs a declared identity so messages and actions can be traced to a specific user rather than a shared admin credential. Per the Credential Migration Strategy (ADR-031, located at `final/adr-031_credential_migration_strategy.md`), 94 Python files use `isig_admin` as the default credential, violating least privilege and preventing user-level audit trails.

2. **Credential binding is missing.** The Single-Use Token Engine (ADR-020, `final/adr-020_Tokenization_Engine_SingleUse_Implementation.md`) binds tokens to an `actor_id` and exact action via SHA256 hash, but that binding is only meaningful if the caller's identity is proven first. Without a verified identity layer, a token's `actor_id` claim can be asserted without evidence.

3. **Scoped users vs isig_admin conflict.** The RabbitMQ user matrix contains scoped users (`pi.gemma`, `hobo.omni`, `bio.qwen-bit`, `bio.qwen-byte`, `guest`) alongside the privileged `isig_admin`. Services must connect as scoped users matched to their agent identity, not as the shared admin user, so credential access stays isolated per service.

The core problem: **there is no authentication boundary that proves caller identity before token creation**. Identity federation must bind agent identity, scoped credentials, and authorization tokens into a consistent chain across all services.

---

## Decision

Adopt **federated identity across services with token-bound authorization**:

1. **Identity declaration per service.** Each service declares its own agent identity (`user_id`) and resolves credentials from the scoped-user registry, following the pattern in ADR-031 (`get_connection_creds(service_name)`), rather than falling back to `isig_admin`.

2. **Authentication boundary before token issuance.** Identity is proven first; only a verified `actor_id` may request a token from the Single-Use Token Engine. Token creation requests carry the proven caller identity into the SHA256 hash binding (`actor_id:action_path:scope`) described in ADR-020.

3. **Token-bound authorization.** Authorization decisions are tied to consumed tokens so that identity claims, action bindings, and audit evidence remain consistent across services. Revocation of a compromised actor's credential propagates to revoke its active tokens (per ADR-020's revocation endpoint).

This decision is additive to the ADR-020 authorization layer (approved 2026-12-13): it does not replace the token engine, it establishes the identity precondition that makes token binding trustworthy.

---

## Status

**Accepted** — approved decision. Related context: ADR-020 (`final/adr-020_Tokenization_Engine_SingleUse_Implementation.md`, APPROVED, 2026-12-13) and ADR-031 (`final/adr-031_credential_migration_strategy.md`).

---

## Consequences

### Positive

- **Least privilege restored.** Services connect as scoped users matched to their identity instead of the shared `isig_admin` credential, isolating compromise per service.
- **Traceable audit trail.** Broker-side audit can capture `user_id` per operation (Option D), enabling per-user message tracing.
- **Trustworthy token binding.** Tokens created by the Single-Use Token Engine bind to a proven caller identity, so SHA256 action-hash binding and single-use properties rest on verified identity rather than asserted claims.
- **Consistent revocation.** Compromised-actor revocation flows from the identity layer into token revocation, closing the credential/target binding gap flagged in ADR-020's gap analysis.

### Negative

- **Migration cost.** Every service must adopt identity declaration and scoped credentials; ADR-031 records services still on `isig_admin` (migration in progress), so this decision requires per-service migration work.
- **Configuration complexity.** Each service needs a scoped credential registry entry and environment-variable password setup, increasing configuration surface.
- **Fail-closed dependency.** Services that cannot prove identity must fail closed rather than fall back to `isig_admin`, which may block some legacy flows during migration.
- **Review pending.** Per AGENTS.md, approvals so far came from one model family and an independent review is pending; this draft is not yet approved.

---

*Generated: 2026-12-13 | ADR-033 ServiceIdentityAndAuth (Identity Federation — Pillar 2)*