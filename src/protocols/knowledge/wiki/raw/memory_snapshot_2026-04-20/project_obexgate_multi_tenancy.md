---
name: OBEXGATE multi-tenancy — pluggable authority layers, codebase-vs-deployment distinction
description: OBEXGATE is codebase-multi-tenant (required across all deployment topologies) and deployment-multi-tenant only where topology permits. Authority layers are per-tenant configurable; collective/tribal is one instance of a broader "group authority atop individual data-subject rights" pattern.
type: project
originSessionId: 37bd4f3e-451c-4315-9a5a-3868438742d5
---
**Collective/tribal authority is one instance of a generalized primitive:** group-level authority that layers on top of individual data-subject rights. Different tenants bind different group authorities to that slot. Established 2026-04-20 during Lisa/IDA discovery sequence when Kojie extended the architecture to anticipate 2nd/Nth customers in finance, healthcare, or other domains.

## Generalized authority-layer model

| Tenant domain | Individual layer | Group layer |
|---|---|---|
| IDA (first design partner) | GDPR / LGPD / CCPA data-subject rights | Tribal sovereignty (Mana / Whakaae / Whakapapa / Haepapa) |
| Healthcare | HIPAA individual + GDPR where applicable | Covered-entity authority + BAA scope |
| Finance | GDPR / LGPD / CCPA + customer rights | Fiduciary / institutional / regulatory authority |
| Platform governance | User rights | Platform operator authority + audit regime |

Each tenant configures which authority layers apply, at what scope, with what evidence requirements, under which framework applicability rules. Per-tenant configuration, not code forks.

## Two distinct meanings of "multi-tenant" in OBEXGATE

- **Codebase-multi-tenant** — the code supports multiple tenants via configuration (authority layers, consent schemas, framework mapping, RLS). **Required across ALL deployment topologies.**
- **Deployment-multi-tenant** — a single running instance serves multiple tenants. **Optional, topology-dependent.** IDA on-prem = single-tenant deployment. Healthcare SaaS = multi-tenant deployment. Sovereign cloud = typically single-tenant. Federated aggregator = multi-tenant registry over single-tenant edge nodes.

## Interaction with four-topology model

- **Option 1 on-prem** → single-tenant deployment. Codebase still multi-tenant-capable.
- **Option 2 sovereign cloud** → typically single-tenant per deployment (one customer's sovereign instance).
- **Option 3 partner cloud** → deployment-multi-tenant feasible if per-tenant key separation and Indigenous/authority-controlled access policy are enforceable.
- **Option 4 federated** → edge nodes single-tenant per community; aggregator / registry is multi-tenant.

## Mapping to existing architecture

- `context/governance/agent_definition_schema.md` — client agents already generated per-tenant via `/client` pipeline, domain-adapted per user profile.
- `context/governance/domain_adaptation_contract.md` — transformation (user profile, domain context, archetype base, host capability) → domain-adapted agent. Collective-authority slot is an additional adaptation dimension.
- Amelie's framework applicability rules schema (`niti_framework_applicability_rules`) — extensible: current `(entity_type, jurisdiction, decision_category) → frameworks_triggered` adds an `authority_layers` output.
- Supabase RLS — scopes not just by org_id but by tenant's authority configuration.

## How to apply

- **Never hard-code tribal or collective assumptions into the enforcement layer.** The slot is pluggable. IDA binds to tribal; healthcare binds to covered-entity; finance binds to institutional.
- **Per-tenant authority configuration is a first-class concept** on tenant onboarding surfaces (dashboard Organizations page evolution).
- **Do not confuse codebase- and deployment-multi-tenancy** — the former is required everywhere; the latter depends on topology.
- **Migration path:** today's dashboard has rudimentary multi-tenancy (org_id, superadmin Organizations page). Upgrade path is per-tenant authority-layer configuration, not a rewrite.

## Consequence for WQ-UNI-338 and downstream tickets

The integration contract must explicitly model tenant-configurable authority layers. A design that assumes tribal-collective semantics hardcoded in the enforcement path blocks 2nd customer onboarding in a non-Indigenous domain.

## Important scope correction (2026-04-20)

The multi-tenancy model must be supported in the codebase, BUT the MVP target is **one customer, one deployment**: IDA running OBEXGATE as its own trusted governance appliance. Downstream Indigenous authorities and client organizations are NOT assumed customers — they are possible future adoption patterns, not MVP scope. See `project_lisa_uk_milestones.md` "Trusted governance appliance" section. Codebase readiness for multi-tenancy is load-bearing for the roadmap; deployment-multi-tenancy is deferred until a second concrete customer materialises.
