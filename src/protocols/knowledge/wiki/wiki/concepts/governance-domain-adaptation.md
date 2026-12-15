---
authority: derived
source: raw/governance--domain_adaptation_contract.md
last_updated: 2026-04-07
---

# Domain Adaptation Contract

## Overview

Canonical governance for client agent domain adaptation at build time. Defines the structural contract for producing domain-adapted agent content from the `/client` build pipeline instead of generic archetype templates.

**Status:** Canonical
**Owner:** Architect
**Canonical source:** `canonical/governance/domain_adaptation_contract.md`

## Purpose

When `/client` runs, it must produce agents adapted to the user's domain — not generic archetype outputs. This contract defines: what adaptation means, what inputs drive adaptation, how the adaptation result is validated, and how the adapted agent is bound to the canonical agent schema.

## Adaptation Inputs

- User profile (from `profile_resolver.py`)
- Domain context (domain-specific vocabulary, goals, constraints)
- Archetype base (from canonical archetype registry)
- Host capability contract (from `canonical/schemas/host_capability_contract.md`)

## Adaptation Output

A domain-adapted agent definition that satisfies the Agent Definition Schema (`governance--agent_definition_schema.md`). All required schema fields must be populated from adaptation inputs — no generic fallback values.

## Validation

Adaptation is validated before the agent definition is written. Validation checks:
- All required schema fields populated
- Archetype references are registered
- Domain-specific fields are non-empty and grounded to profile inputs
- Authority scope does not exceed archetype bounds

Adaptation failure → build failure. No partial agent written.

## Relations

- Base schema: `canonical/governance/agent_definition_schema.md`
- Build pipeline: `runtime/resolution/profile_resolver.py`
- Host adapter layer: `canonical/schemas/host_capability_contract.md`
