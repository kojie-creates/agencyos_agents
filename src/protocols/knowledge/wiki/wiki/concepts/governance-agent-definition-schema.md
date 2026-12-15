---
authority: derived
source: raw/governance--agent_definition_schema.md
last_updated: 2026-04-07
---

# Agent Definition Schema

## Overview

Canonical governance for all InnerLight agent definitions. Defines the required schema for execution team agents and client agents, the canonical archetype registry, signal-to-archetype mapping, and validation rules.

**Status:** Canonical
**Owner:** Architect
**Canonical source:** `canonical/governance/agent_definition_schema.md`

## Agent Types

Two categories:

**Execution team agents** — defined in `innerlight-agents/.claude/agents/`; govern role chain behavior (Product Steward, Architect, Engineering, QA Tester, Runtime Truth Keeper, Distribution Packager).

**Client agents** — generated from archetypes at build time via the `/client` pipeline; domain-adapted per user profile.

## Required Schema Fields

All agent definitions must declare:

- `agent_id` — stable unique identifier
- `agent_type` — `execution_team | client`
- `archetype` — reference to canonical archetype registry entry
- `signal_mappings` — list of signal → archetype activations
- `authority_scope` — which operations this agent may perform
- `declared_at` — ISO8601 timestamp of registration

## Archetype Registry

Canonical registry of approved archetypes. Agent definitions must reference a registered archetype — unregistered archetypes fail validation.

## Validation Rules

- Missing required fields → validation failure
- Unregistered archetype → validation failure
- Authority scope exceeding role boundaries → validation failure
- Signal mappings referencing undefined signals → validation failure

## Relations

- `innerlight-agents/.claude/agents/` — execution team definitions
- `runtime/signal/signal_engine.py` — signal classification and archetype mapping
- `canonical/governance/execution_layer_rules.md` — execution role boundaries
- WQ-governed by domain adaptation: `governance--domain_adaptation_contract.md`
