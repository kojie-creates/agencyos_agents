---
authority: derived
source: raw/governance--surface_registry_enforcement.md, raw/canonical--governance--surface_registry_enforcement.md
last_updated: 2026-04-07
---

# Surface Registry Enforcement (WQ-159)

## Overview

Defines the surface registry: a mandatory declaration layer that enumerates every surface capable of influencing execution. Any surface not present in the registry is undeclared and must be rejected at both build time and runtime.

Without a surface registry, execution paths can exist that are invisible to governance — no audit trail, no authority check, no admissibility gate. The registry closes that gap by making participation explicit and verifiable.

**Governing rule:** No surface may influence execution unless it is declared in the surface registry with all required fields populated and valid.

**Canonical source:** `canonical/governance/surface_registry_enforcement.md`

## Surface Declaration Required Fields

- `surface_id` — stable unique identifier
- `surface_type` — enum: `command`, `adapter`, `hook`, `skill`, `host_shim`, `operator_input`
- `authority_scope` — which state classes this surface may influence
- `execution_permissions` — reference to execution_permissions.md entry
- `declared_at` — ISO8601 timestamp of registration
- `declared_by` — WQ item authorizing the declaration

## Enforcement Points

- **Build time:** undeclared surfaces cause build failure; no artifact produced
- **Runtime:** undeclared surfaces cause `DenialRecord` at `pre_routing` bind point

## Extensions

- Extends: `execution_permissions.md`, WQ-152 (Canonical State Mutation Governance), WQ-123 (Global State Classification Schema)
